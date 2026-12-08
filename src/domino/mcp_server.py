"""MCP server: the specialist as a tool that Amber or any other agent can call."""

from __future__ import annotations

from typing import Any

from fastmcp import FastMCP

from domino.extract import extract_spec as _extract_spec
from domino.locator import Locator
from domino.pipeline import CACHE_DIR, pages_for, run_check
from domino.schemas import Assumptions, Prices, SiteConstraints, Verdict, to_jsonable
from domino.tables import choose_tables, load_tables

mcp = FastMCP(
    "Domino Substitution Checker",
    instructions=(
        "Checks whether a proposed substitute chiller can replace an approved unit on a given site. "
        "Reads manufacturer datasheets (PDF), compares the substitute with the site limits, and returns a "
        "verdict with a page and cell for every number. Use extract_spec to read one model's specification, "
        "check_substitution to compare a substitute with the approved unit, and list_tables to see what tables "
        "a document contains."
    ),
)


def _validated(site: dict[str, Any], assumptions: dict[str, Any] | None, prices: dict[str, Any] | None):
    return (
        SiteConstraints.model_validate(site),
        Assumptions.model_validate(assumptions) if assumptions else None,
        Prices.model_validate(prices) if prices else None,
    )


@mcp.tool
def check_substitution(
    baseline_pdf: str,
    baseline_model: str,
    substitute_pdf: str,
    substitute_model: str,
    site: dict[str, Any],
    assumptions: dict[str, Any] | None = None,
    prices: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Check a proposed substitute against the approved unit and the site's limits.

    Args:
        baseline_pdf: Path to the datasheet of the approved unit.
        baseline_model: Model code in that datasheet, for example "150" or "225P".
        substitute_pdf: Path to the datasheet of the proposed substitute.
        substitute_model: Model code in that datasheet.
        site: Site limits in the SiteConstraints JSON format (see the tool's README).
        assumptions: Optional remediation costs and durations in the Assumptions format.
        prices: Optional prices in the Prices format.

    Returns:
        A Verdict object. "decision" is CLEAR, BLOCKED, CLASHES_FOUND or INCOMPLETE. Only "verified" field
        values took part in the decision. Every value names its page, table and cell.
    """
    site_model, assumptions_model, prices_model = _validated(site, assumptions, prices)
    verdict = run_check(
        baseline_pdf, baseline_model, substitute_pdf, substitute_model, site_model, assumptions_model, prices_model
    )
    return to_jsonable(verdict)


@mcp.tool
def extract_spec(pdf: str, model: str, supply: str | None = None) -> dict[str, Any]:
    """Read one model's specification out of a manufacturer datasheet.

    Args:
        pdf: Path to the datasheet.
        model: Model code as printed in the datasheet.
        supply: Optional supply to prefer for electrical data, written like "380/60/3".

    Returns:
        A SpecRecord object: each field with its value in SI units, its status
        (verified, suspect, disputed or missing) and the page, table and cell it came from.
    """
    record = _extract_spec(
        pdf, model, Locator(), pages=pages_for(_path(pdf)), cache_dir=CACHE_DIR, supply_hint=supply
    )
    return to_jsonable(record)


@mcp.tool
def list_tables(pdf: str, pages: list[int] | None = None) -> list[dict[str, Any]]:
    """List the tables found in a datasheet, with page numbers, so their content can be inspected.

    Args:
        pdf: Path to the datasheet.
        pages: Optional 1-based page numbers to read. Defaults to every page.

    Returns:
        One entry per table: page, caption, size and the cell grid.
    """
    tables, _info = load_tables(_path(pdf), pages or pages_for(_path(pdf)), CACHE_DIR)
    return [table.to_json() for table in choose_tables(tables)]


@mcp.tool
def verdict_schema() -> dict[str, Any]:
    """The JSON schema of the Verdict object, so a calling agent can parse it."""
    return Verdict.model_json_schema()


def _path(pdf: str):
    from pathlib import Path

    path = Path(pdf).expanduser()
    if not path.exists():
        raise FileNotFoundError(f"Document not found: {path}")
    return path
