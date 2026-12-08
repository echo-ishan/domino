# Domino Substitution Checker: design document

**Status: draft for team review (8 December 2026).** Nothing here is final. Items marked **Decision** need the
team's answer. Sources for every factual claim are in `sources.md`.

---

## 1. What we are building

A procurement specialist that answers one question with evidence: *the unit we specified is late or unavailable,
so can we buy this other one instead?*

Given the datasheet of the approved unit, the datasheet of a proposed substitute, and the site's limits, it:

1. reads both datasheets and pulls out the numbers that matter, each with its page and table;
2. checks the substitute against the site across trades: capacity, power supply, weight, access, electrical capacity;
3. states what each clash would cost and delay, as labelled assumptions;
4. returns a structured verdict with a source for every number, or hands the question to a person when it cannot
   be sure.

Amber or any other agent can call it over MCP. A person can use it from the command line or a web page.

The model reads. The code decides.

## 2. Where it sits in the hackathon

- **Track 03, Vertical Agents.** Confirmed by the team on 8 December 2026.
- **Specialist:** Product discovery. The brief says a discovery agent "finds alternatives from other manufacturers
  and explains why each one matches or falls short". Ours is the "explains why" half, done with numbers.
- **Judging:** Accuracy 40%, Customer value 30%, Trustworthiness 20%, Build quality 10%. Judges try each agent
  on realistic examples, and an agent that says "not sure, check with a human" scores better than one that is
  confidently wrong.
- **Why the idea holds up:** HKA documents a data centre where a substitute CRAC unit was approved without the
  engineer of record, matched on nominal capacity, differed in airflow and other characteristics, and the project
  finished six months late (`sources.md` 1.1).

## 3. Scope

**In the first version**

- Two documents in, one verdict out, on the command line.
- Five checks: capacity, power supply, weight, access, electrical capacity (section 6).
- Cost and schedule roll-up from labelled assumptions.
- Verdict with sources, confidence and human hand-off.
- MCP server, a small web page, a README with a one-command run.
- An evaluation set and a cost-and-latency table.

**Stretch, in this order**

1. A third and fourth document from another manufacturer.
2. Ranking several candidate substitutes against the same site (the "finds alternatives" half of Product discovery).
3. More checks: service clearance, evaporator flow and pressure drop, refrigerant, lead time against need date.

**Out**

- Drawings, specifications and contracts. We read manufacturer datasheets only.
- Finding products on the web. Candidates come from the user.
- Approving a purchase. The agent quantifies; a person decides.
- Equipment other than chillers in the first version. The schemas are written so that more types can be added.

## 4. How it works

```
datasheet PDF ──► Docling: pages and tables with cell positions
                        │
                        ▼
              locator (model): "which cell holds operating weight for model X?"
                        │   run twice, in two different forms
                        ▼
              lookup (code): read that cell, parse the number and unit, convert to SI
                        │
                        ▼
              SpecRecord: value, unit, raw text, page, table, row, column, status
                        │
   site limits ─────────┤
   assumptions ─────────┤
                        ▼
              rule engine (plain Python): one pure function per check
                        │
                        ▼
              verdict assembly: decision, confidence, reasons
                        │
          ┌─────────────┼──────────────┐
          ▼             ▼              ▼
        CLI            MCP           web page
```

Three properties carry the whole design:

- **The model never writes a number.** It points at a cell; code reads the value.
- **The rule engine is plain Python.** Every comparison can be unit-tested.
- **Nothing is decided on missing data.** A missing value makes the check `UNKNOWN` and the verdict goes to a person.

## 5. Getting numbers out of a datasheet without inventing them

This replaces "pass the tables to the model and have it return the values".

1. **Parse.** Docling converts the PDF. We keep every table with its cells and the page it sits on.
2. **Serialise.** Each table is written out as a grid with explicit row and column numbers, so a cell can be
   named as `(table 3, page 12, row 14, column 1)`.
3. **Locate.** For the requested model code and each wanted field, the model returns the row and column of the
   cell, or `null` if the document does not contain the field. For example: operating weight, row "Operation
   weight", column "225P".
4. **Look up.** Code reads the text of that cell. Code parses the number. Code finds the unit, from the cell or
   from the unit column of the same row. Code converts to SI and keeps the original value and unit beside it.
5. **Guard.** Code checks the value against a sane range for that field and unit. A 58,532 kg chiller or a 12 A
   minimum circuit ampacity for a 225-ton unit is marked `suspect` and not used for a decision.
6. **Agree.** Steps 3 to 5 run a second time with a differently worded prompt and a differently ordered table.
   The two results must name the same cell. If they do not, the field is `disputed` and not used for a decision.
7. **Cross-check when the document helps.** Many tables give a value twice, in lb and in kg. If both are present,
   the converted values must agree within 1%.

Field status is one of:

| Status | Meaning |
| --- | --- |
| `verified` | Found by both passes, parsed, in range, consistent where a second unit exists |
| `suspect` | Found, but out of range or inconsistent |
| `disputed` | The two passes pointed at different cells |
| `missing` | Not in the document, or the document has no readable tables |

Only `verified` values enter a decision.

A document the tool cannot read produces all `missing` fields and an `INCOMPLETE` verdict that says why. That is
the intended behaviour when a judge supplies a datasheet we have never seen.

**Assumption to test on day 0:** that Docling returns these catalogues' tables with usable cell structure. Their
general-data tables have two-level row labels and a model code per column. If it does not, the fallback is a
second PDF library, or passing the page image to a vision model and keeping the same locate-then-look-up rule.

## 6. Checks

Every check is a pure function: substitute values and site limits in, a result out. The result is `PASS`,
`CLASH`, `UNKNOWN` or `NOT_APPLICABLE`, with the margin and the inputs that produced it.

| # | Check | Substitute needs | Site needs | Rule | If it fails |
| --- | --- | --- | --- | --- | --- |
| 1 | Capacity | Nominal capacity, and the conditions it is rated at | Required capacity | Capacity at or above the requirement, less a tolerance. If the two documents state different rating conditions, the result is `UNKNOWN`. | Blocking |
| 2 | Power supply | Voltage, phase, frequency | Site supply | All three equal | Blocking |
| 3 | Weight | Operating weight | Allowable weight on the support | At or below | Remediable |
| 4 | Access | Width, height | Clear width, clear height on the route | Both at or below | Remediable |
| 5 | Electrical capacity | MCA, MOP | Cable ampacity, breaker rating | MCA at or below cable ampacity, and breaker at or below MOP | Remediable |

Notes on the rules:

- **Capacity comes first.** It is the check an engineer makes first, and it is the one the HKA case failed.
- **Power supply is a hard stop.** A 60 Hz catalogue unit does not go on a 50 Hz site.
- **Weight uses operating weight**, not shipping weight. If only shipping weight is given, the result is
  `UNKNOWN` with that reason.
- **The electrical rule has two halves** (`sources.md` 3.1). If the document gives only one of MCA and MOP, the
  other half is `UNKNOWN`.
- **Access covers width and height only.** Corner-turning, lifting and route length are out of scope and listed as
  such in the verdict.

A sixth step is not a check but a roll-up:

| # | Step | Inputs | Output |
| --- | --- | --- | --- |
| 6 | Cost and schedule | Prices if the user has them; remediation assumptions; delay cost per day if given | Rework cost, schedule impact, and the identifier of every assumption used |

Schedule impact takes the longest single remediation, on the assumption that trades work in parallel. That
assumption is printed with the number.

**One consistency check before any of these.** The approved baseline must satisfy the site limits. If it does
not, the limits or the baseline data are suspect, and the tool stops and asks. This would have caught the
blueprint's own sample, whose limits sit below the lightest unit in its baseline catalogue.

**Decision:** are checks 1 to 5 the right five for the first version, and should all five be required?

## 7. Decisions and human hand-off

The blueprint used `APPROVE_SWAP`, `REJECT_SWAP` and `NEEDS_HUMAN_REVIEW`. I recommend four outcomes instead,
because a remediable clash is not a rejection: it is a cost and a decision for an engineer.

| Situation | Decision | Goes to a person |
| --- | --- | --- |
| Every required check passed | `CLEAR` | No |
| A blocking check failed | `BLOCKED` | Yes |
| A remediable check failed, and none blocked | `CLASHES_FOUND` | Yes, with the cost and days for each |
| A required input is missing, suspect or disputed | `INCOMPLETE` | Yes |
| The baseline does not satisfy the site limits | `INCOMPLETE`, reason `SITE_LIMITS_SUSPECT` | Yes |

Order of precedence: site limits suspect, then `BLOCKED`, then `INCOMPLETE`, then `CLASHES_FOUND`, then `CLEAR`.

**Confidence.** One number, defined so that anyone can recompute it:

> confidence = required inputs that are `verified` ÷ required inputs, reported with both counts.

Any decision other than `CLEAR` or `CLASHES_FOUND` therefore carries a confidence below 1. The evaluation set
(section 10) reports how often each field status turned out to be right, so the number is backed by measurement.

**Assumptions are never presented as facts.** Every cost or duration the tool did not read from a document
carries an identifier from the assumptions file, and the verdict lists those identifiers. There are no default
costs. If the user supplies none, the verdict gives the clash and its margin and says that no cost was estimated.

**Decision:** do you accept the four outcomes in place of approve, reject and review?

## 8. Data contracts

Shapes only. The values below are real ones from `sources.md` section 4; the structure is what is proposed.

**SpecRecord** (one per document and model)

```json
{
  "schema_version": "1.0",
  "document": {"file": "RLC-PRC049C-EN.pdf", "sha256": "…", "pages": 52},
  "manufacturer": "Trane",
  "model": "RTAF 115",
  "fields": {
    "operating_weight": {
      "value": 3670, "unit": "kg",
      "raw": "3670", "raw_unit": "kg",
      "source": {"page": 46, "table": "Table 7. Unit weights", "row": "115", "column": "Operating Weight, kg"},
      "status": "verified"
    },
    "mca": {"value": null, "status": "missing", "reason": "not looked up for this example"}
  }
}
```

**SiteConstraints**: each limit carries its basis, which is one of `document` (with the citation), `user` (a
person supplied it) or `assumption` (with an identifier).

**Verdict**

```json
{
  "decision": "CLASHES_FOUND",
  "requires_human_review": true,
  "confidence": {"score": 1.0, "verified_required_inputs": 10, "required_inputs": 10},
  "checks": [
    {
      "id": "WEIGHT", "status": "CLASH",
      "substitute": {"value": 4367, "unit": "kg", "source_ref": "substitute.fields.operating_weight"},
      "site": {"value": 4000, "unit": "kg", "basis": "assumption", "assumption_id": "S1"},
      "margin": {"value": -367, "unit": "kg"},
      "remediation": {"cost_inr": null, "days": null, "assumption_id": null},
      "finding": "Operating weight 4,367 kg exceeds the allowable 4,000 kg by 367 kg."
    }
  ],
  "impact": {"rework_cost_inr": null, "schedule_days": null, "assumption_ids": []},
  "next_actions": ["Confirm the allowable weight with the structural engineer."],
  "run": {"model": "…", "cost_usd": 0.0, "latency_ms": 0}
}
```

**Clash** and **Assumption** are separate types so that a future specialist, such as spec compliance, can reuse
`SpecRecord` unchanged. That is the brief's "shared data formats" requirement.

## 9. Interfaces

**Command line**, the first thing we build:

```
domino check --baseline <pdf> --baseline-model <code> \
             --substitute <pdf> --substitute-model <code> \
             --site <constraints.json> [--assumptions <assumptions.json>] [--prices <prices.json>]
```

**MCP tools** (names are proposals):

| Tool | Purpose |
| --- | --- |
| `list_tables` | What tables the tool found on which page. For transparency and debugging. |
| `extract_spec` | One document and model to a `SpecRecord`. |
| `check_substitution` | Baseline, substitute and site limits to a `Verdict`. |
| `rank_candidates` | One baseline, several candidates and site limits to a ranked list. Stretch. |

The server runs over stdio for a local client and over HTTP for a hosted one. Documents are referenced by path
or by URL.

**Web page**: upload two PDFs, pick the model codes, load the limits, and see the two spec records side by side,
one card per check, and the verdict. Clicking a number shows the page it came from. This page is the demo.

## 10. Evaluation

Two golden sets, stored as data outside the code.

| Set | Contains | Measures |
| --- | --- | --- |
| A: extraction | For each document and model: the expected value, unit, page and table for every field, including fields that are genuinely absent | Value accuracy after conversion. Page accuracy. Correct `missing` on absent fields. |
| B: verdicts | Baseline, substitute and limits, with the expected decision and the expected clashing checks | Decision accuracy. False clears: a real clash judged `CLEAR`. Correct `INCOMPLETE` on missing data. |

Rules for the evaluation:

- Report every figure with its denominator and the list of cases.
- Keep at least one document out of prompt development, and report its numbers separately.
- Re-run the whole set after any change to a prompt, a model or a tolerance, and record the date and model.
- A false clear is the most expensive error. Design the cases to find them: one-unit-off model columns,
  shipping weight where operating weight is wanted, dual-unit rows, footnotes that define a term without giving
  values.

**Decision:** the targets. My proposal is zero false clears on set B, and a value accuracy target for set A that
we set after the first run rather than before it.

## 11. Cost and latency

Every model call is wrapped so that provider, model, tokens in and out, and elapsed time are logged with the run.
Cost is computed from a pricing table in a config file that carries its "as of" date. One script turns the log
into the table the README needs: cost and response time per run, for each stage and in total.

**Decision:** which model provider, and the budget. The design does not depend on the vendor. Choose by a
one-hour bake-off on twenty tasks from set A: three candidate models, compare value accuracy, then cost. The
provider needs reliable structured output and enough context for a few pages of table text.

## 12. Tech stack

Versions checked on 8 December 2026 unless marked "to pin".

| Layer | Choice | Why |
| --- | --- | --- |
| Language | Python 3.12 or newer, exact version pinned | Every library below is Python |
| Environment and lockfile | `uv` | Already on this machine (0.13.9); reproducible installs |
| PDF tables | Docling 2.153.0, MIT | Tables with page positions; runs locally |
| Field location | A hosted language model, chosen in the bake-off | Locates cells; never produces values |
| Schemas | `pydantic` v2, to pin | Every input and output contract |
| Rules | Plain Python; one small tested module for units | Deterministic and testable |
| MCP server | FastMCP 4.2.6, Apache-2.0 | `@mcp.tool` from type hints; stdio and HTTP |
| Tests | `pytest` | Unit tests for rules, units and schemas |
| Web page | Streamlit, to pin | Fastest way to a demo page |
| Lint, format, types | `ruff`, `mypy` | Section 8 of `rules.md` |
| Hosting | To decide | Somewhere the MCP server and the page run behind one URL |

## 13. Repository layout

```
domino/
├── README.md
├── pyproject.toml  uv.lock  .python-version  .env.example
├── docs/
│   ├── design.md  sources.md
│   ├── data-card.md          how the sample data was built (the brief asks for this)
│   └── adr/                  one short file per decision
├── src/domino/
│   ├── extract/              Docling wrapper, table serialisation, locator, lookup, units
│   ├── rules/                one pure module per check
│   ├── verdict/              assembly, confidence, human hand-off
│   ├── schemas/              pydantic models
│   ├── mcp/                  FastMCP server
│   └── cli.py
├── app/                      the web page
├── tests/                    unit tests
├── evals/                    sets A and B, and the runner
├── data/
│   ├── documents/            manufacturer PDFs, or links and hashes
│   ├── constraints/          site limit files
│   └── assumptions/          remediation cost and duration assumptions
└── scripts/                  cost and latency report
```

## 14. Delivery

**README**, written for a judge who has five minutes: what it does, one command to run the example, the example's
output, the accuracy table, the model with cost and response time per run, where the data came from, and what it
cannot do.

**Hosted link** so a judge can try it without installing anything.

**Demo video, five minutes**: the HKA case; what the tool does; a live run where a substitute is heavier and
wider, with the source page shown; a clean swap; a missing-data case handed to a person; Amber calling the tool
over MCP; the accuracy and cost tables; what is next.

**Deck, eight to ten slides**: problem; why now; what it is in one diagram; the live example; how trust works;
accuracy; cost and speed; how Amber uses it and where it sits in the suite; what is next; team.

## 15. Plan and timeline

Day 0 is today, Tuesday 8 December. The new submission deadline is not yet known to me, so this is in working
days; I will convert it to dates once you share it. Two people, part-time on weekdays.

| Day | Goal | Done when |
| --- | --- | --- |
| 0, Tue 8 Dec | Decide and set up | Deadline known. Provider, key and budget chosen. Documents chosen by the data rule. Repository created. Docling has read the chosen documents and we have looked at the tables. |
| 1, Wed 9 Dec | Thin slice | One model from each of two documents extracted with page and cell, five checks run, verdict printed on the command line. Real numbers only. |
| 2, Thu 10 Dec | Trustworthy | Unit tests for rules and units. Sets A and B exist, including missing-data cases and one held-out document. Second-pass agreement works. Cost and latency are logged. |
| 3, Fri 11 Dec | Usable. **Minimum credible submission.** | MCP server on stdio and HTTP. Web page. README with a one-command run. A rough demo video recorded as insurance. |
| 4, Sat 12 Dec | Breadth | A document from a second manufacturer. Whatever the evaluations exposed is fixed. Hosted link up. |
| 5, Sun 13 Dec | Finish and submit | Final evaluation run and README tables. Demo video. Deck. Compliance check against the brief. Submitted early. |

**Split between two people.** One takes data, extraction and evaluations. The other takes the rule engine, MCP,
the web page and the demo. I can scaffold, write code with either of you, write the documentation, and draft the
video and deck.

**Cut line, in the order to drop things:** candidate ranking, extra checks, web page polish, the hosted link. Never
drop: sources for every number, the evaluation set, the hand-off to a person, or the README.

## 16. Risks

| Risk | Early sign | Response |
| --- | --- | --- |
| Docling mangles these tables | Day 0: cells in the wrong rows or columns | Second PDF library, or page images to a vision model, keeping the locate-then-look-up rule |
| Datasheets lack the numbers a check needs | Fields come back `missing` | Report `UNKNOWN` honestly; choose documents by the data rule; add a second manufacturer |
| The locator picks the wrong cell | Set A accuracy below target | Second-pass agreement; cross-checks on dual-unit rows; better table serialisation |
| A judge supplies an unknown datasheet | All fields `missing` | `INCOMPLETE` with a plain reason, never a guess |
| Model access or budget falls through | No key on day 0 | The model sits behind one interface, so the provider can change |
| Manufacturer PDFs may not be redistributed | Licence unclear | Links and hashes in the repository by default |
| Time runs out | Day 3 milestone slips | Apply the cut line |

## 17. What changed from the blueprint, and why

| Blueprint | Here | Why |
| --- | --- | --- |
| The model returns values with page numbers | The model returns cell positions; code reads values | A value that code reads from the page cannot be invented |
| `mca_amps > breaker_amps` fails | MCA against cable ampacity, breaker against MOP | The original compares the wrong pair (`sources.md` 3.1) |
| Four checks: access, weight, electrical, cost | Capacity and power supply added first | Capacity is the first check an engineer makes; frequency is a hard stop |
| Approve, reject, review | Clear, blocked, clashes found, incomplete | A remediable clash is a cost for an engineer to weigh, not a rejection |
| Site limits set just above the baseline | Limits with a stated basis, checked against the baseline | The blueprint's own limits fail its baseline |
| Fixed rework costs in the rule table | Costs in a separate assumptions file with identifiers | No source exists for them; they must be labelled |
| Confidence `0.94` | Verified inputs divided by required inputs | Anyone can recompute it, and the evaluation shows how reliable it is |
| One extraction pass | Two passes that must agree | Wrong-cell errors are the main remaining risk |
| Two documents, ten cases | Several documents, held-out document reported separately | Two documents only test the arithmetic |

## 18. Decisions we need from the team

1. The new submission deadline.
2. The model provider, who creates the key, and the budget.
3. Which documents to start with. Two Trane catalogues with complete data are verified (`sources.md` 4). Both are
   60 Hz editions, so either the sample site sits in a 60 Hz region, or we find 50 Hz editions.
4. Whether to add a second manufacturer now or on day 4.
5. The four outcomes in section 7.
6. The five checks in section 6, and whether all are required.
7. Where the repository lives and its name.
8. Whether `rules.md` stands as written.

## 19. Questions for Kaya mentors

1. For Product discovery, is one deep specialist acceptable, or is a suite of several expected in Round 1?
2. When judges try the agent, do they bring their own datasheets and site limits? In what form?
3. May manufacturer PDFs be committed to a public repository, or should we link to them?
4. What are the IP terms for entries?
5. Is a single-agent entry with clear schemas enough for "shared data formats across your suite"?

## 20. To test on day 0

1. Docling on `RLC-PRC049C-EN` page 46 and `AC-PRC002F-EN` page 28: are the tables returned with usable cells and
   page numbers?
2. The locator on one general-data table: does it name the right cell for a given model code?
3. The provider: does it return well-formed JSON for a two-page table, and at what latency and cost?
