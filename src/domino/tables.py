"""Read the tables out of a PDF with Docling, and keep where each one sits.

A table is a grid of cell text plus its page number and caption. Nothing here interprets the numbers.
"""

from __future__ import annotations

import hashlib
import json
import logging
import time
from dataclasses import dataclass
from pathlib import Path

from domino.units import normalise_unit, parse_number

log = logging.getLogger("domino.tables")

SPEC_WORDS = (
    "weight", "dimension", "electrical", "general data", "mca", "mop", "capacity", "power supply",
    "voltage", "length", "width", "height", "physic",
)
MAX_CHARS = 90000


@dataclass
class TableGrid:
    index: int
    page: int
    caption: str | None
    grid: list[list[str]]

    @property
    def n_rows(self) -> int:
        return len(self.grid)

    @property
    def n_cols(self) -> int:
        return max((len(row) for row in self.grid), default=0)

    def text(self, row: int, column: int) -> str:
        if 0 <= row < len(self.grid) and 0 <= column < len(self.grid[row]):
            return self.grid[row][column].strip()
        return ""

    def _is_unit(self, text: str) -> bool:
        return normalise_unit(text) is not None

    def row_label(self, row: int, column: int) -> str | None:
        """The words to the left of a cell in its row, without units: 'Dimension > Length' or '280 > 380/60/3'."""
        parts: list[str] = []
        for col in range(column - 1, -1, -1):
            text = self.text(row, col)
            if not text or self._is_unit(text):
                continue
            if col == 0 or parse_number(text) is None:
                parts.insert(0, text)
            if len(parts) == 3:
                break
        return " > ".join(parts) or None

    def column_label(self, row: int, column: int) -> str | None:
        """The header text above a cell: the model code for model-per-column tables, the quantity otherwise."""
        parts: list[str] = []
        for r in range(min(row, 3) - 1, -1, -1):
            text = self.text(r, column)
            if text and not self._is_unit(text):
                parts.insert(0, text)
        return " > ".join(parts) or None

    def serialise(self) -> str:
        lines = [
            f"TABLE {self.index} | page {self.page} | {self.n_rows} rows x {self.n_cols} columns"
            + (f" | caption: {self.caption}" if self.caption else "")
        ]
        for r, row in enumerate(self.grid):
            cells = [f'C{c}="{cell.strip()}"' for c, cell in enumerate(row) if cell.strip()]
            if cells:
                lines.append(f"R{r}: " + " | ".join(cells))
        return "\n".join(lines)

    def mentions_specs(self) -> bool:
        head = " ".join(" ".join(row) for row in self.grid[:3]).lower()
        caption = (self.caption or "").lower()
        return any(word in head or word in caption for word in SPEC_WORDS)

    def to_json(self) -> dict:
        return {"index": self.index, "page": self.page, "caption": self.caption, "grid": self.grid}

    @classmethod
    def from_json(cls, data: dict) -> TableGrid:
        return cls(index=data["index"], page=data["page"], caption=data["caption"], grid=data["grid"])


def sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def choose_tables(tables: list[TableGrid], max_chars: int = MAX_CHARS) -> list[TableGrid]:
    """Send the tables that look like specification tables first, then others, within a size budget."""
    ranked = sorted(tables, key=lambda t: (not t.mentions_specs(), -t.n_rows * t.n_cols))
    chosen: list[TableGrid] = []
    used = 0
    for table in ranked:
        size = len(table.serialise())
        if chosen and used + size > max_chars:
            continue
        chosen.append(table)
        used += size
    return sorted(chosen, key=lambda t: (t.page, t.index))


def _convert(pdf_path: Path, pages: list[int] | None, fast: bool) -> tuple[list[TableGrid], int]:
    from docling.datamodel.base_models import InputFormat
    from docling.datamodel.pipeline_options import PdfPipelineOptions, TableFormerMode
    from docling.document_converter import DocumentConverter, PdfFormatOption

    options = PdfPipelineOptions()
    options.do_ocr = False
    if fast:
        options.table_structure_options.mode = TableFormerMode.FAST
    converter = DocumentConverter(
        format_options={InputFormat.PDF: PdfFormatOption(pipeline_options=options)}
    )

    ranges: list[tuple[int, int] | None] = [None]
    if pages:
        ranges = []
        start = prev = pages[0]
        for page in pages[1:]:
            if page == prev + 1:
                prev = page
                continue
            ranges.append((start, prev))
            start = prev = page
        ranges.append((start, prev))

    found: list[TableGrid] = []
    total_pages = 0
    for page_range in ranges:
        result = converter.convert(str(pdf_path), page_range=page_range)
        doc = result.document
        total_pages = max(total_pages, len(doc.pages))
        for table in doc.tables:
            page_no = table.prov[0].page_no if table.prov else (page_range[0] if page_range else 1)
            caption = None
            try:
                caption = table.caption_text(doc) or None
            except Exception:  # noqa: BLE001
                caption = None
            grid = [[cell.text for cell in row] for row in table.data.grid]
            found.append(TableGrid(index=len(found), page=page_no, caption=caption, grid=grid))
    found.sort(key=lambda t: (t.page, t.index))
    for index, table in enumerate(found):
        table.index = index
    return found, total_pages


def load_tables(
    pdf_path: Path,
    pages: list[int] | None = None,
    cache_dir: Path | None = None,
    fast: bool = True,
) -> tuple[list[TableGrid], dict]:
    """All tables of a PDF (or of the given 1-based pages), cached on disk by file hash."""
    pdf_path = Path(pdf_path)
    digest = sha256_of(pdf_path)
    key = f"{digest[:16]}-{'all' if not pages else '-'.join(map(str, pages))}-{'fast' if fast else 'full'}"
    info = {"file": pdf_path.name, "sha256": digest}
    cache_file = None
    if cache_dir is not None:
        cache_dir.mkdir(parents=True, exist_ok=True)
        cache_file = cache_dir / f"{key}.json"
        if cache_file.exists():
            data = json.loads(cache_file.read_text(encoding="utf-8"))
            log.info("tables from cache: %s", cache_file.name)
            return [TableGrid.from_json(item) for item in data["tables"]], data["info"]

    started = time.time()
    tables, total_pages = _convert(pdf_path, pages, fast)
    info = {**info, "pages": total_pages, "read_pages": pages or "all", "seconds": round(time.time() - started, 1)}
    log.info("read %d tables from %s in %ss", len(tables), pdf_path.name, info["seconds"])
    if cache_file is not None:
        cache_file.write_text(
            json.dumps({"tables": [t.to_json() for t in tables], "info": info}, ensure_ascii=False),
            encoding="utf-8",
        )
    return tables, info
