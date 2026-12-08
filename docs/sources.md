# Sources: what we can cite, and what we cannot

**Status: draft for team review (8 December 2026).**

Every source below was opened on 8 December 2026 unless stated otherwise. Quotes marked
*(fetch tool)* were returned by an automated reader that shortens quotes; open the page once before pasting
them into the deck. The rules in `rules.md` section 2 apply: open before citing, quote exactly, do not sharpen a
claim.

---

## 1. The problem is real

### 1.1 HKA: a substitute that matched on paper and failed on site

- **Source:** HKA, "Data center construction in the age of AI: Emerging risks, delays, and disputes". Jorge
  Berrios, Scott Hollingsworth, Daniel Kwon. No publication date shown; © 2026 HKA Global Ltd.
- **URL:** <https://www.hka.com/article/data-center-construction-emerging-risks-delays-disputes>
- **What it says**, in one of its worked scenarios *(fetch tool)*:
  - "Midway through construction, the mechanical contractor proposed an alternative CRAC unit manufactured by a different vendor."
  - The substitute was offered at lower cost and with a shorter lead time, because the specified equipment faced
    manufacturing delays. *(paraphrase)*
  - The general contractor and owner approved it without routing it through the engineer of record. *(paraphrase)*
  - The units "met nominal cooling capacity ratings on a per-ton basis" but "differed materially in airflow delivery per unit, fan static pressure capability, and control response characteristics."
  - The project "was completed 6 months late", with remediation through a reconfiguration of containment.
  - Cost of delay in that contract: "The contract's uncapped $100,000/day LD clause resulted in nearly $20 million in potential penalties against the contractor".
  - General finding: "Design changes and performance issues, particularly where equipment substitutions create unforeseen operational and commercial consequences."
- **What it supports:** a substitute chosen under schedule pressure, approved without the engineer, matching on
  the headline number and failing on another.
- **What it does not support:** any market-wide cost per day. The $100,000 a day is one contract's clause.

### 1.2 OpenSpace: mid-build changes land across trades

- **Source:** OpenSpace blog, "What are the data center construction challenges & how to overcome them".
  Michaela Rhile. Published October 6, 2026; modified November 25, 2026. OpenSpace sells site-capture software,
  so treat it as a vendor source.
- **URL:** <https://www.openspace.ai/blog/data-center-construction-challenges>
- **Quotes** (full text read):
  - "The biggest data center construction challenges are schedules with no float, cooling requirements that change as artificial intelligence pushes rack density up, chip designs that change mid-build and a shortage of electricians."
  - "A clash spotted the day it happens costs a conversation. Found during commissioning, the same clash means rework and significant delays to a date a tenant is waiting on."
  - "Denser racks can push halls planned for air cooling over to liquid cooling, which brings coolant distribution units and new piping into spaces that are already roughed in."
  - "Heavier racks change floor loading, and new rack footprints change the whitespace layout."
  - Table row: "Shifting cooling requirements", starting with "Design changes after rack density or tenant specs move" and found at "Change orders during MEP fit-out".
- **Market figures it cites from CBRE's H1 2026 North American report** (secondary citation; go to CBRE before
  using them): more than 80% of capacity under construction in primary markets was preleased; about six months of
  available supply; Northern Virginia vacancy 0.2%; 7,481 MW under construction.
- **Not on this page:** any per-day cost of delay. The $759,000 a day figure in the earlier research note is not
  here.

### 1.3 FMI figure: 52% of rework (use with exact wording, or skip)

- **Source:** Building Excellence (an Associated Construction Publications title), "Poor Project Data and
  Miscommunication Responsible for 52 Percent of All Rework". Richard Harpham. June 2022.
- **URL:** <https://acppubs.com/BE/article/9DF8527D-poor-project-data-and-miscommunication-responsible-for-52-percent-of-all-rework>
- **Quotes** *(fetch tool)*:
  - "poor project data and miscommunication on projects is responsible for 52 percent of all rework in construction in the U.S."
  - It attributes this to "A recent report from Autodesk/FMI". The year of that report is not stated on the page.
  - "which ultimately leads to a whopping $31.3 billion in rework costs"
- **What it supports:** rework is heavily driven by poor data and miscommunication, in US construction.
- **What it does not support:** anything specific to data centres, or the narrower wording "outdated or
  uncoordinated documents reaching the field".

### 1.4 Research: this kind of checking is hard

- **Source:** arXiv:2607.29058, "Evidence-Grounded Constraint Checking in Construction Documents". Rashid
  Mushkani, Hugo Berard, Shin Koseki. Submitted July 31, 2026. <https://arxiv.org/abs/2607.29058>
- **Quotes from the abstract** *(fetch tool)*:
  - "We present an evidence-grounded pipeline that normalizes extracted facts, executes four-state rules deterministically"
  - "We evaluate its PDF evidence allocator on 160 reference-based tasks from 29 construction projects"
  - "The results identify a resolution-breadth trade-off rather than a universal advantage for region-focused evidence"
- **Also stated in the abstract** *(paraphrase)*: exact finding-set recovery stayed low, false passes were common,
  and repeated-run agreement was poorly calibrated.
- **Why it matters to us:** the pipeline is close to ours. Cite it, and say how ours differs: we work on dense
  manufacturer datasheets, the model points at cells instead of writing numbers, and every value is read back from
  the document by code.
- **Source:** arXiv:2603.29199, "AEC-Bench: A Multimodal Benchmark for Agentic Systems in Architecture,
  Engineering, and Construction". Harsh Mankodiya, Chase Gallik, Theodoros Galanos, Andriy Mulyar. Submitted
  March 31, 2026. <https://arxiv.org/abs/2603.29199>
- **Quote:** "The benchmark covers tasks requiring drawing understanding, cross-sheet reasoning, and construction project-level coordination."
- **Not read:** the baseline results are in the paper body, which we have not opened. Do not quote performance
  numbers from it.

---

## 2. What existing tools say they do (their own pages)

Reviewed on 8 December 2026. This is a reading of public product pages, not a hands-on test.

| Tool | Page | Quotes *(fetch tool)* |
| --- | --- | --- |
| Procore, AI Submittal Review Agent | <https://www.procore.com/ai/agents/submittal-review> | "Cross-check submittals against project specs and the original contracts automatically." "It can instantly surface material deviations or unapproved substitutions". Output goes to "your final human verification". No mention of numeric or cross-trade checks on this page. |
| Trunk Tools, TrunkChange | <https://www.trunktools.com/tools/trunkchange/> | "traces the trades it affects, and drafts the change order." "reports the impact on cost, schedule, and scope, broken out by every trade it touches." Each carries a "rough order of magnitude estimate by affected discipline." |
| BuildSync | <https://buildsync.ai> | "checks every product on a submittal against your plans and specs, characteristic by characteristic." "When something can't be confirmed from the documents, BuildSync flags it as unknown instead of guessing". No mention of weight, dimensions, electrical load, structural capacity or door checks. |
| Helonic (Articulate AI, Inc.); published May 21, 2026 | <https://helonic.com/blog/ai-submittal-review-bottlenecks> | "Mechanical equipment affects structural supports, electrical feeders, access clearances, condensate routing, controls, and commissioning." "Compare electrical, plumbing, and mechanical loads to contract drawings." "Check access, replacement path, and service clearance." The closest to our problem. Described as comparing documents. |
| InspectMind | <https://inspectmind.ai/use-cases/coordination-review> | "AI reviews drawings across disciplines to find conflicts that manual review misses." Lists "Equipment pads vs foundations" and "Equipment clearances". Described as sheet-to-sheet comparison of 2D drawings. |

**What we cannot claim:** "no tool does cross-disciplinary checking". At least two advertise it.

**What we can claim** (proposed wording; approve before use): "Current submittal tools compare documents with
each other: a submittal against the specification, a drawing against another drawing. None of the product pages
we reviewed says it computes whether a proposed unit's weight, dimensions or electrical data satisfy the site's
physical limits, or what the remediation costs. Ours does that, with ordinary arithmetic and a source for every
number."

"Flag unknown instead of guessing" is already marketed by BuildSync. Treat it as table stakes, not a
differentiator.

---

## 3. Technical references

### 3.1 Electrical: MCA and MOP

- **Source:** JADE Learning (Certus), "Maximum Overcurrent Protection: A Guide for Electricians". Staff Writer.
  October 5, 2026. <https://www.jadelearning.com/maximum-overcurrent-protection>
- **Quotes** *(fetch tool)*:
  - MOP "is the largest fuse or circuit breaker allowed for a piece of equipment, such as an HVAC unit."
  - "Conductor ampacity must meet or exceed the MCA rating"
  - "Breaker or fuse must be at or below the MOP rating"
  - "Equipment manufacturers calculate MOP using NEC 440.22."
- **So the checks are:** cable ampacity at or above the new unit's MCA, and existing breaker at or below the new
  unit's MOP. Comparing MCA with the breaker rating, as the blueprint did, is not the test.
- **Not covered on that page, still to confirm before writing rules for US sites:** whether a breaker rated below
  MCA is acceptable, and the replacement-equipment rules in NEC 440.6. An Indian site follows Indian codes; MCA
  and MOP are the manufacturer's nameplate instructions either way.

### 3.2 Libraries

| Library | Version on PyPI | Released | Licence | Python | Checked at |
| --- | --- | --- | --- | --- | --- |
| Docling | 2.153.0 | 25 Nov 2026 | MIT | >=3.10 | <https://pypi.org/project/docling/> |
| FastMCP | 4.2.6 | 25 Nov 2026 | Apache-2.0 | >=3.11 | <https://pypi.org/project/fastmcp/> |

Docling's stated features include "Advanced PDF understanding incl. page layout, reading order, table structure"
and local execution. FastMCP's own example is `from fastmcp import FastMCP`, a function decorated with
`@mcp.tool`, and `mcp.run()`.

---

## 4. Manufacturer documents: what each one actually contains

**Data rule for any document we use.** Per model, it must give: operating weight, dimensions, electrical capacity
(MCA and MOP, or stated equivalent), nominal capacity, and power supply (voltage, phase, frequency), with units.

| Document | What it is | Has | Lacks |
| --- | --- | --- | --- |
| `RTAG-PRC001E-EN.pdf` | Trane product catalog, Air-Cooled Series RTM Chillers, Model RTAG, 225 to 500 nominal tons (60 Hz). May 2022. 29 pages. | Operating weight in lb and dimensions in inches (p. 12 to 13). Electrical table with RLA and locked-rotor amps per compressor (p. 19). | MCA and MOP values. The terms appear only in a footnote on p. 19. Any 50 Hz data. |
| `e-catalog Chiller_feb_2026.pdf` | Schneider Electric, Uniflair Chillers e-Catalog 2026, vers 2.0. 6 Feb 2026. 37 pages. A reading guide. | Series descriptions, capacity ranges in kW, a download link for each series brochure. | Model numbers, weights, dimensions, all electrical data. |
| Uniflair XRAC-XRAF brochure | Schneider Electric, "Cooling Capacity 300-2200 kW". April 2026. 20 pages. Downloaded from <https://download.se.com/files?p_Doc_Ref=XRAC_XRAF_Brochure_EN> | 12 model codes (1812A to 7222H), power supply 400/3/50 and 380/3/60, dimensions in mm and noise (p. 7), cooling capacity and absorbed power in kW (p. 8 to 19). | Operating weight. Ampacity of any kind. |
| `RLC-PRC049C-EN` | Trane product catalog, Sintesis Air-Cooled Chillers, Model RTAF, 115 to 500 nominal tons. September 2015. 52 pages. <https://www.trane.com/content/dam/Trane/Commercial/lar/br/produtos-sistemas/equipamentos/Chillers/Chillers_Parafuso/Condensacao_Ar/Sintesis/RLC-PRC049C-EN_09152015.pdf> | General data in dual units (Table 1, p. 16 to 17). Electrical data with MCA and MOP (Table 4, p. 24 to 25). Unit weights in lb and kg (Table 7, p. 46). | 50 Hz rows in this edition; the rows shown are 380/60/3 and 460/60/3. |
| `AC-PRC002F-EN` | Trane product catalog, Ascend Air-Cooled Chiller, Models ACS and ACX, 140 to 230 nominal tons. December 2022. 40 pages. <https://www.trane.com/content/dam/Trane/Commercial/global/products-systems/equipment/chillers/air-cooled/ascend/AC-PRC002F-EN_12032022.pdf> | General data (p. 16 to 20). Electrical data with MCA and MOP (Table 6, p. 28). Unit weights (Table 8, p. 33). Dimensions and service clearance (p. 33). | 50 Hz rows in this edition; the rows shown are 60 Hz. |

Values we have read directly and may use:

- RTAF 115: shipping weight 7,974 lb (3,617 kg); operating weight 8,091 lb (3,670 kg). Table 7, p. 46.
- RTAF 150: operating weight 9,628 lb (4,367 kg). Table 7, p. 46.
- RTAG 225P: operating weight 12,904 lb; width 88.4 in; height 98.5 in. p. 12.
- XRAC-XRAF 1812A: height 2,532 mm, width 2,200 mm, length 5,405 mm. p. 7.

Consequences for the blueprint's sample data:

- The blueprint's limits (4,800 kg, a 2,200 mm door) are below the lightest RTAG (about 5,853 kg and 2,245 mm),
  so its own baseline fails two checks.
- With the two documents the blueprint chose, weight, width, height and MCA cannot all be extracted for the
  substitute.

**Copyright.** The Schneider brochure ends "© <<2026>> Schneider Electric. All Rights Reserved." (the angle
brackets are in the original). Trane's statement is to be read before committing its PDFs. Default: keep
manufacturer PDFs out of the public repo and store the URL plus a SHA-256 hash, unless the licence clearly allows
redistribution.

---

## 5. Removed, replaced or still unverified

| Claim from the earlier research note | Status | Reason |
| --- | --- | --- |
| $759,000 a day in deferred lease revenue on a 100 MW data centre (OpenSpace / CBRE / JLL, November 2026) | Removed | Not on the OpenSpace page. No joint report found. |
| BuildSync and DataCentre Solutions postmortems; over 1,200 unresolved cross-trade coordination issues on one hyperscale build | Removed | Not found in two searches. |
| HKA and Fenwick Elliott reports naming AI rack density and long-lead MEP swaps as primary triggers | Replaced by 1.1 | The HKA article says something related but not this. No matching Fenwick Elliott report found. |
| Reddit comments: an RTU approved against structural steel; cross-trade silos as a weekly bottleneck | Not used | The threads exist ("Share your biggest submittal review miss" and others). The specific comments could not be checked. |
| "None of Procore, Autodesk, BuildSync, Trunk Tools" does second-order checking | Reworded | See section 2. |
| "AEC-Bench, arXiv:2607.29058" | Corrected | Two different papers. See 1.4. |
| Rework costs in the blueprint: ₹2.5 lakh and 4 days for door widening; ₹8 lakh and 7 days for a dunnage frame; ₹4.5 lakh and 10 days for a breaker and cable upgrade; ₹15 lakh a day of delay | Not a source | No source exists. These are assumptions. Keep them only as labelled, user-supplied inputs. |
