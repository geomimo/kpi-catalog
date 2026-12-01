# User journeys (UC1–UC9)

Task **U2** in [TASKS.md](TASKS.md) · owner: Ioanna · source: [PRD §7–8](PRD.md#8-use-cases), site map [§10](PRD.md#10-site-map-and-permissions)

Each journey follows one persona through the site, step by step. Liam builds the pages from it (W4–W17), George adds any missing seed data from it (D10), and the demo script (U7) and report screenshots (U8) follow it.

## How to fill this in
- **One row per step**: one page and one thing the user does there.
- **Page**: a route from the §10 site map (e.g. `/kpis/turnover`). If a step needs a page that isn't in the site map, mark it **NEW** and tell Liam.
- **Action**: what the user clicks, types or chooses.
- **What the user sees**: the content that makes the step work (a warning, a list, a tag chip, a count). Be concrete, because Liam builds this and the screenshot shows it.
- **Seed data**: the IDs the step depends on (`DEF-…`, `KPI-…`, `USR-…`, `AST-…`, tag labels). The IDs filled in below are already in the seed (`kpigen/scenarios.yaml`). Write **MISSING: …** for anything that isn't there yet. George adds it in D10.
- **Gaps**: anything the step needs that no page or seed provides yet.
- Persona prose uses they/them.

---

## UC1 · Explore KPI Concepts

| | |
|---|---|
| **Persona** | Emma Papadopoulos (USR-005), Observer in Finance |
| **Goal** | Understand Turnover and its departmental definitions. |
| **Starting point** | Emma is new to Finance and encounters the unfamiliar KPI Turnover in a report. |
| **Ends when** | Emma understands the Turnover concept and identifies its departmental definitions. |

| # | Page | Action | What the user sees | Seed data |
|---|---|---|---|---|
| 1 | Homepage | Logs in as Emma (account icon → switcher) | Homepage with search, categories, and recently viewed KPIs. | USR-005, FIN |
| 2 | Homepage | Selects Finance Category | Finance-related KPIs. | Approved Finance definitions |
| 3 | Finance KPIs Page | Browses for Turnover KPI | Matching KPI results. | KPI-0058 |
| 4 | KPI Concept Page | Selects Turnover | Finance KPI Concept Results | KPI-0058 |
| 5 | KPI Concept Page | Views KPI Concept Overview | KPI Concept  | DEF-0301, DEF-0302, DEF-0303 |

**Gaps:** The wireframes do not explicitly show the full Browse KPIs filtering process.

---

## UC2 · View KPI Definition Details

| | |
|---|---|
| **Persona** | Emma Papadopoulos (USR-005), Observer in Finance|
| **Goal** | Understand how Turnover is defined and calculated in Finance. |
| **Starting point** | Emma has opened the Turnover KPI Concept page and wants more detailed information about Finance's definition. |
| **Ends when** | Emma understands the Finance definition, its formula, metadata, and available dependencies. |

| # | Page | Action | What the user sees | Seed data |
|---|---|---|---|---|
| 1 | KPI Concept Definitions Page | Selects the Finance definition of Turnover. | Finance-specific KPI definition. | KPI-0058, DEF-0301 |
| 2 | Division KPI Page | Views Overview tab | Short description and key metadata. | DEF-0301 |
| 3 | Division KPI Page | Clicks Definition Tab | Definition and key metadata | DEF-0301 |
| 4 | Division KPI Page | Clicks Dependencies tab | Dependencies | DEF-0301 |

**Gaps:** Overview And Definition Pages data need to be defined so they do not overlap.

---

## UC3 · Compare KPI Definitions

| | |
|---|---|
| **Persona** | Emma Papadopoulos (USR-005), Observer in Finance |
| **Goal** | Identify differences between Turnover definitions across divisions. |
| **Starting point** | Emma notices that Finance, Commercial, and Product report different Turnover values.|
| **Ends when** | Emma understands the differences in how Turnover is calculated and reported across divisions. |

| # | Page | Action | What the user sees | Seed data |
|---|---|---|---|---|
| 1 | Homepage | Searches for Turnover | Matching KPI search results. | KPI-0058 |
| 2 | KPI Concept Page | Clicks Turnover KPI | Turnover KPI Concept Overview | KPI-0058 |
| 3 | KPI Concept Page | Clicks Compare Definitions. | Comparison interface with selected definitions. | KPI-0058 |
| 4 | Compare Definitions Page | Compares departmental definitions. | Side-by-side definitions, formulas, units, grain, and sources. | DEF-0301, DEF-0302, DEF-0303 |
| 5 | Compare Definitions |Identifies differences. | Finance (EUR), Commercial (USD), and Product (EUR), with different calculations. | DEF-0301, DEF-0302, DEF-0303 |

**Gaps:** The wireframe's example values should also be aligned with the seed data.

---

## UC4 · Create and Submit KPI Definition

| | |
|---|---|
| **Persona** | Katerina Okafor (USR-007), Commercial Analytics Lead, Curator in Commercial |
| **Goal** | Complete and submit Commercial's Stock Turn Ratio definition for approval. |
| **Starting point** | Katerina wants to create a new KPI definition|
| **Ends when** | Katerina submits the definition and its status changes to In Review. |

| # | Page | Action | What the user sees | Seed data |
|---|---|---|---|---|
| 1 | Homepage | Logs in as a Contributor | Navigation options available to their role. | USR-007 |
| 2 | Create New KPI Page | Hovers Catalog button and selects Create New KPI  | Form containing KPI concept, division, definition, formula, unit, and metadata. | DEF-0310, KPI-0018 |
| 3 | Create New KPI Page | Fills in KPI Definition Form Data | Form containing KPI concept, division, definition, formula, unit, and metadata. | DEF-0310, KPI-0018 |
| 4 | Create New KPI Page | Reviews suggested tags and similar definitions. | ML-generated tag suggestions and a possible similarity warning. | DEF-0310; DEF-0087 |
| 5 | Create New KPI Page | Clicks Submit for Review | Confirmation of submission and In Review status. | DEF-0310 |

**Gaps:** -

## UC5 · Search for a KPI

| | |
|---|---|
| **Persona** | Emma Papadopoulos (USR-005), Observer in Finance |
| **Goal** | Quickly find a relevant KPI using search. |
| **Starting point** | Emma encounters an unfamiliar KPI name in a Finance report. |
| **Ends when** | Emma finds the correct KPI and accesses its information. |

| # | Page | Action | What the user sees | Seed data |
|---|---|---|---|---|
| 1 | Homepage | Enters "ATOPU" in the search bar. | Searchbar with the entered query. | KPI-0060 |
| 2 | Browse KPIs Page | Submits the search. | Matching KPI results. | ATOPU definitions DEF-0306, DEF-0307 |
| 3 | KPI Concept Page | Clicks ATOPU KPI | View KPI Concept Overview | KPI-0060 |
| 4 | KPI Concept Page | View ATOPU KPI Overview | ATOPU Short Description and metadata | KPI-0060 |

**Gaps:** -

## UC6 · View My Definitions

| | |
|---|---|
| **Persona** | Anna Okafor (USR-009), Contributor in Commercial |
| **Goal** | Track and manage their submitted KPI definitions. |
| **Starting point** | Anna has previously submitted KPI definitions. |
| **Ends when** | Anna finds a definition, checks its status, and identifies any required changes. |

| # | Page | Action | What the user sees | Seed data |
|---|---|---|---|---|
| 1 | My Definitions Page | Hovers Catalog button and clicks My Definitions | Users Submitted KPI Definitions And Status | USR-009 |
| 2 | My Definitions Page | Views Submitted Definitions  | Submitted KPI names, division, last updates, status | DEF-0087, DEF-0090 (in review), DEF-0208 (draft, changes requested), DEF-0213 (approved) |

**Gaps:** -

## UC7 · Review & Curation

| | |
|---|---|
| **Persona** | Danier Vermeer (USR-007), Curator in Commercial |
| **Goal** | Ensure accurate KPI definitions and validate ML-generated tags within Commercial. |
| **Starting point** | KPI definitions and automatically generated tags require review. |
| **Ends when** | Daniel has reviewed the relevant tags and definitions. |

| # | Page | Action | What the user sees | Seed data |
|---|---|---|---|---|
| 1 | Homepage | Logs in as a Curator | Navigation options available to their role. | USR-007 |
| 2 | Tag Curation Page | Hovers Catalog button and selects KPI Curation  | Submitted definitions and their review status. | DEF-0087, DEF-0090, DEF-0210 (in review) |
| 3 | Tag Curation Page | Reviews a KPI Definition, metadata and Tag. | KPI description, tags, and metadata. | DEF-0087; ML tags from `kpi-catalog build` |
| 4 | Tag Curation Page | Accepts, edits, or rejects a definition. | Updated definition validation status. | DEF-0087, DEF-0090 (owner USR-009) |

**Gaps:**
(Putted definition curation and tag curation together)

## UC8 · Govern KPI Catalogue (Administrator)

| | |
|---|---|
| **Persona** | Noah Garcia (USR-053), Administrator |
| **Goal** | Oversee KPI governance, access permissions, and data consistency. |
| **Starting point** | Noah identifies unresolved issues in the KPI Catalogue. |
| **Ends when** | The identified inconsistencies are resolved and catalogue consistency is maintained. |

| # | Page | Action | What the user sees | Seed data |
|---|---|---|---|---|
| 1 | Homepage | Logs in as an Administrator | Navigation options available to their role. | USR-053 |
| 2 | Governance Dashboard | Clicks Governance. | Conflicts, Duplicates, Inconsistencies, and Tags tabs. | USR-053 |
| 3 | Governance Dashboard | Reviews KPI conflicts. | List of conflicting KPI definitions. | KPI-0058 (Turnover) |
| 4 | Resolve Conflict | Selects Turnover. | Finance and Commercial definitions with their differences. | DEF-0301, DEF-0302 |
| 5 | Resolve Conflict | Chooses a resolution. | Options to keep both definitions or merge them. | Turnover conflict |
| 6 | Resolve Conflict | Adds a comment and confirms. | Resolution details and updated conflict status. | Governance decision |

**Gaps:** Access permissions management is part of the Administrator's responsibilities but is not illustrated in the Governance Dashboard wireframe.

---

## UC9 · Save KPIs and Comparisons

| | |
|---|---|
| **Persona** | Emma Papadopoulos (USR-005), Observer in Finance |
| **Goal** | Save KPI concepts, definitions and comparisons for future reference. |
| **Starting point** | Emma wants to revisit Turnover information without searching again. |
| **Ends when** | Emma can access saved KPIs and comparisons from the homepage. |

| # | Page | Action | What the user sees | Seed data |
|---|---|---|---|---|
| 1 | KPI Concept Page | Views Turnover Overview | KPI Concept Overview with a Save button. | KPI-0058 |
| 2 | KPI Concept Page | Clicks Save. | Turnover is marked as saved. | KPI-0058; NEW: saved-items storage |

**Gaps:** Save functionality is included in the wireframes but not yet in the PRD. (new feature suggested by alex, discuss if we are going to implement it)
