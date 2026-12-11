# Tasks

Progress tracker for the KPI Catalog, derived from the PRD's features (§9) and milestones (§12). Every `§` refers to [docs/PRD.md](PRD.md); read the cited section before starting a task.

## How to use this file
- **Status:** `[ ]` to do, `[x]` done. Add *(in progress)* after the title when you start one.
- **IDs are permanent.** Never renumber. A new task takes the next free number in its prefix. Use the ID in commit messages and prompts.
- **Tick the box in the same commit as the work**, once its "Done when" holds. Change dates and owners in place.
- **Decisions don't go here.** If a task changes scope or a decision, record it in the PRD, CLAUDE.md and README as CLAUDE.md requires. This file only tracks the work.
- **`cut #n`** marks a task that the PRD §12 cut order shrinks if we fall behind.
- **In a prompt:** *"Work on W4 from docs/TASKS.md."* The agent reads the task, checks its "needs" are done, and reads the PRD sections it cites.

## Team
| Person | Works on | Prefixes | PRD role |
|---|---|---|---|
| George | Dataset, vocabulary, ML | D, V, M | A |
| Liam | Web app (back and front), report | W, R | B, W (report) |
| Ioanna | UI wireframes, personas, user journeys | U | W (personas, journeys) |
| Everyone | Decisions, presentation, final checks | P | — |

**Critical path to the mid-term:** M1 (ML stack on 3.14, done) and D3 (`schema.sql`, done) unblock the rest → D4–D5 (reviewed, done) → V1 (vocabulary v0, done) → M2 (first tagging run, done) → M6 (`uv run kpi-catalog build`, done 16 Nov: W2's loader + the ML batch). Liam builds on the generated seed in `data/seed/`; `kpi-catalog build` gives him a tagged database.

---

## Mid-term · 5–19 Nov

### Everyone
- [x] **P1 · Record the team split** · George · 5 Nov · PRD header, §14 Q6
- [x] **P2 · Choose the company name** · all · by 12 Nov · §14 Q1 · *done 11 Nov: Konfusio*
  - Done when: the name replaces "Acme" in the PRD, CLAUDE.md and README, and D5 uses it.

### George
- [x] **M1 · Check the ML stack on Python 3.14** · by 7 Nov · §6 Risk · *done 6 Nov: sentence-transformers 6.2.0 + torch 2.15.0 on 3.14.7; no pin needed*
  - Done when: `sentence-transformers` installs with `uv add` and `all-MiniLM-L6-v2` encodes a sentence. If it doesn't, the project is pinned to 3.13 and the docs say so.
- [x] **D1 · Commit the existing `kpigen` unchanged** · by 6 Nov · §3.4 · *dropped 5 Nov: there was no existing generator; D6 wrote it from scratch*
  - Done when: it is in `kpigen/` on main, so the rework has a baseline to diff against.
- [x] **D2 · Download the pinned sources** · by 8 Nov · §3.2
  - Done when: one command fills `data/raw/` with HF `testcontext_file1.csv` @ `c148c8c` and the three dbt YAMLs @ `c54c8fb`, git tracks nothing in `data/raw/`, and the retrieval date is noted for the report.
- [x] **D3 · Write `schema.sql`** · by 9 Nov · F0, §4
  - Done when: every table, foreign key, `CHECK` and `UNIQUE` from §4 is in it, it runs in `sqlite3` without errors, and Liam has reviewed it (W2 builds on it).
- [x] **P3 · Decide the *quality* theme** · by 10 Nov · §14 Q2 · *done 6 Nov: added Food Safety Incident Rate (KPI-0061, DEF-0308)*
  - Add one hand-written quality KPI, or leave the theme empty. Done when: the decision is in the PRD and D4 follows it.
- [x] **D4 · Write the curation files** · by 12 Nov · §3.3–3.4 · needs D2, P3
  - `domain_to_division.csv`, `kpis.csv`, `row_to_kpi.csv`, `exclusions.csv`, `relationships.csv`. Done when: every HF row and dbt metric appears exactly once in `row_to_kpi.csv` or `exclusions.csv`, the exclusion counts match §3.3 (or §3.3 is updated), and a second team member has reviewed the files. *Done 11 Nov: reviewed by George, and by Ioanna on 24 Nov.*
- [x] **D5 · Write `scenarios.yaml`** · by 13 Nov · §3.4 · needs D4, P2, U2
  - Done when: every fixture listed in §3.4 is present with a fixed ID, and every step of the user journeys (U2) has the seed data it needs. *Done 11 Nov: reviewed by George, and by Ioanna offline; hf:24 → hf:40 supersession confirmed; Konfusio set by P2; further cases for the journeys go in D10.*
- [x] **D10 · Add seed cases for the user journeys** · by 17 Nov · §3.4, §8 · needs U2 · *done 1 Dec for UC1–UC8, reviewed by George and Ioanna: Turnover sources, DEF-0208 pinned; UC9 (Save) waits for §14 Q9*
  - Done when: every step in `docs/user-journeys.md` has the seed data it needs (new fixtures in `scenarios.yaml` with fixed IDs), and `uv run kpigen` still passes.
- [x] **V1 · Vocabulary v0** · by 14 Nov · §5 · *done 11 Nov: reviewed by George; `tests/test_vocabulary.py` checks it; NAICS codes stay drafts for V2*
  - Hand-authored `vocab/kpi-vocabulary.ttl` with the Category (Balanced Scorecard + themes), Business line, Measure Type and Metric Type schemes. Every concept has a `skos:definition`, because the ML encodes it. Done when: rdflib parses the file without errors.
- [x] **D6 · Write `kpigen`** · by 15 Nov · F0, §3.4 · needs D3, D4, D5
  - Seed 42, reference date 2026-10-01, no network or LLM calls. Random fill: ~50 users, owners, statuses, review history, ~35 dashboards, ~40 community tags. `uv run kpigen` entry point. Done when: it writes `data/seed/*.csv` and `excluded.csv` with ~105 definitions, and two runs give byte-identical files.
- [x] **D7 · Validate the seed** · by 15 Nov · §3.6 · needs D6
  - Load into SQLite with `schema.sql`, plus the business rules of §3.6 in `tests/test_seed_rules.py`. Done when: `uv run kpigen` fails on a deliberately broken seed and passes on the real one.
- [x] **D8 · Start `data/quality_log.md`** · by 17 Nov · §3.7 · needs D4 · *done 12 Nov: reviewed by George*
  - Done when: findings S1–S6, every exclusion reason, the seeded *Operating Expenses* error and the lessons from the sample catalog are logged. Feeds R1 and R3.
- [x] **M10 · Decide whether ML tags superseded definitions** · by 17 Nov · §4.5, §6, §14 Q8 · *done 11 Nov: the ML batch skips deprecated definitions*
  - The seed moves dashboards, lineage and community tags off a superseded definition (DEF-0025); M2 would still tag it. Done when: the decision is in PRD §6 and §14 Q8, and M2 follows it.
- [x] **M2 · First tagging run (T1 theme, T2 business line)** · by 18 Nov · F9, §6 · needs M1, V1, D7, W2, M10 · *done 15 Nov: ran on a database built from the seed (`--from-seed`) because W2 isn't there yet; 107 definitions tagged; T1 34/40, T2 at the majority baseline; spot check in `reports/m2_spot_check.md`*
  - `ml/tagger.py`; embeddings saved as `.npy`. Done when: every definition except the deprecated ones (M10) has theme and business-line rows in `definition_tags` (`source = ml`, `status = auto`), and a short spot check is written up for the mid-term status.

### Liam
- [x] **W1 · Flask skeleton** · by 12 Nov · §10–11 · *done 11 Nov: placeholders for all 13 site-map routes, simple.css vendored, `tests/test_web.py`*
  - App factory in `src/kpi_catalog/web/`, base layout with navbar, small classless CSS, a placeholder for every page in the site map. Done when: `uv run flask --app kpi_catalog.web run --debug` serves every route.
- [x] **W2 · Database loader (`db.py`)** · by 15 Nov · §4, §11 · needs D3 · *done 11 Nov: `flask init-db`, FTS5 table `definitions_fts`, `tests/test_db.py`*
  - Creates `instance/catalog.sqlite` from `schema.sql`, loads `data/seed/*.csv`, builds the FTS5 index. Use the generated seed in `data/seed/`. Done when: it loads the real seed with foreign keys enforced.
- [x] **W3 · "Log in as" and permission checks** · by 19 Nov · F1, §4.1, §4.5, §10 · needs W2 · *done 15 Nov: three personas (Anna added 1 Dec for UC6, Dimitris (Reviewer) 3 Dec), role-based menus, `tests/test_auth_editor.py` covers all 40 cells*
  - Switcher with the three personas (Emma, Katerina, Noah); one check function (user, permission, division); the visibility rule for unpublished definitions. Done when: pytest covers every cell of the §10.1 role matrix.
- [x] **R1 · Mid-term description** · draft by 16 Nov, submit 19 Nov · §13 mid-term checklist
  - Inputs from George (dataset, vocabulary, ML status) and Ioanna (personas, site map). Done when: all six checklist questions are answered and the whole team has read it.

### Ioanna
- [x] **U1 · Personas** · by 10 Nov · §7
  - Emma, Katerina and Noah in report-ready form (they/them). Done when: §7 reflects any changes and R1 can use them.
- [x] **U4 · Wireframes: reading pages** · by 19 Nov · F1–F8, §10
  - Navbar with the log-in-as switcher; home; browse and search (facets, community-tag filter, A–Z, tag cloud); KPI page (definitions by division, official vs community tag chips, the "auto" marker, divergence, lineage and used-in panels); vocabulary and concept pages. Exported to `docs/wireframes/`. Done when: Liam has reviewed them before starting W4.

---

## Core catalog · 20 Nov–3 Dec

### Everyone
- [x] **P4 · Choose who makes the slides and leads the demo** · all · by 3 Dec · §13 · *marked ready 5 Dec (George)*
  - The presentation has no owner yet. Done when: the owner is named in the Team table and on R10.

### George
- [x] **V3 · Official tags and measure type** · by 22 Nov · §4.2–4.3, §5 · needs V1, W2 · *done 16 Nov: `db.build()` calls `ensure_official_tags`, so every built database has the 25 official tags; Measure Type through `measure_types()`*
  - `vocab/skos.py`: create official tags from the Category and Business line concepts, and look up `unit` → Measure Type (not stored). Done when: the loader calls `ensure_official_tags` and the facets can query both (Measure Type through `measure_types()`).
- [x] **M3 · Gold labels** · George · by 26 Nov · §6 · needs D7 · *done 15 Nov: 40 definitions labelled by George (one annotator), 5 with a second theme; T1 and T2 gold sets in `data/gold/`*
  - Done when: 40 definitions have hand-made T1 theme labels, `finalize` passes, and the T1 and T2 gold sets are in `data/gold/`.
- [x] **V2 · Check the NAICS 2022 codes** · by 26 Nov · §5, §14 Q4 · *done 12 Nov: all v0 codes confirmed against the Census NAICS 2022 code list, concordance and manual; none changed*
  - Done when: every Business line's `skos:closeMatch` and `skos:notation` has been checked against NAICS 2022, with the source cited.
- [x] **V4 · Vocabulary v1** · by 27 Nov · §5 · needs V3 · *done 16 Nov: `vocab/glossary.py`; 8 divisions, 59 glossary concepts (3 KPIs have only drafts); altLabels from every non-draft definition; `label_index()` for W5; export to a file is V6*
  - Generate the Division and KPI Glossary schemes from the database (altLabels from `display_name`, `dct:subject`, lineage properties), plus an altLabel lookup for search expansion (W5). Done when: rdflib parses the combined vocabulary and "Stock Turnover Rate" resolves to Inventory Turnover.
- [x] **M4 · Unit check (T3)** · by 1 Dec · F9, §6 · needs M2, V3 · *done 15 Nov: neighbour vote (5 nearest definitions, ≥ 80%); Operating Expenses flagged at 100%; the 3 other flags reviewed and logged as C10. Dropped 3 Dec (George): code, flags and the seeded error removed (PRD §6)*
  - Done when: *Operating Expenses* gets a `unit_mismatch` flag, and every other mismatch has been reviewed and logged in the quality log.
- [x] **V5 · Validate the vocabulary** · by 3 Dec · §5 · needs V4 · *done 1 Dec: Skosify: no errors, one explained warning (`reports/vocab_validation.md`, `tests/test_skosify.py`); SKOS Play trees of KPI Category and KPI Glossary in `reports/figures/`*
  - Done when: Skosify or SKOS Play reports no errors (any remaining warnings are explained), and its visualizations are saved as report figures.
- [x] **M5 · ML evaluation** · by 3 Dec · §6 · needs M2, M3 · *done 15 Nov: T1 85.0% / macro-F1 0.707 (keyword 57.5%, majority 37.5%); T2 48.1% / 0.506 (majority 46.9% / 0.071); `τ_min` tuned to 0.54; T2 fallback measured, not adopted*
  - `ml/evaluate.py`: accuracy and macro-F1 per task (T1 at theme and perspective level) against majority-class and keyword baselines; tune `τ_min`. Done when: the script generates `reports/ml_eval.md`.
- [x] **M6 · One build command** · by 3 Dec · §11 · needs W2, M2, M4 · *done 16 Nov: `cli.py`; load → T1/T2 → T3 → search index rebuilt (it missed the ML tags before); `--from-seed` removed; `tests/test_build.py` checks loader → tagger → index → web; M7 adds its flags here*
  - Done when: `uv run kpi-catalog build` goes from `data/seed/` to a tagged and flagged database, and the README lists the command.

### Liam
- [x] **R2 · Report skeleton** · by 26 Nov · §13 · *marked ready 5 Dec (George)*
  - Done when: the ACM two-column Overleaf project has every section the assignment requires, with a page budget per section (5–6 pages in total).
- [x] **W4 · Browse with facets** · by 27 Nov · F2 · needs W3, V3, M2, U4 · *done 2 Dec: `/kpis` with every facet, counts, A–Z and the community-tag filter; UC1's browse steps tried by Liam on the built site*
  - Division, Category (two levels), Business line, Measure Type, Metric Type, Grain, Status; a separate community-tag filter; A–Z index. Done when: UC1's browse steps work as described in U2.
- [x] **W5 · Search** · by 1 Dec · F3 · needs W4, V4 · *done 22 Nov: FTS5 + expansion through the vocabulary's labels; "stock turnover" finds Inventory Turnover via a synonym (`tests/test_browse.py`); 3 Dec: rejected tags, renamed concepts, short words and the match reasons fixed*
  - FTS5 over KPI names, labels, definition text and both kinds of tag, with altLabel expansion; each result says why it matched. Done when: "stock turnover" finds Inventory Turnover and the result says it matched an altLabel.
- [x] **W6 · KPI page** · by 1 Dec · F4 · needs W3, V3, M2, U4 · *done 4 Dec: concept page tabs, official-tag chips by facet with "auto" and confidence on hover, community tags with counts; every field of a definition is on its own page, one click from the Definitions table (Liam's call)*
  - Done when: definitions are grouped by division with every field, official tags show as chips grouped by facet (ML ones marked "auto", with the confidence on hover), and community tags sit in their own row with counts.
- [x] **W7 · Lineage, used-in, versions, review history** · by 3 Dec · F6, F7 · needs W6 · versions and history are cut #5 · *done 15 Nov: Dependencies, Usage and History tabs; ATOPU and the Flash Report checked in `tests/test_kpis.py`; 22 Nov: Dependencies tab draws the lineage as a diagram*
  - Done when: ATOPU shows that Finance's version divides Finance turnover by Product active users, and the Finance Weekly Flash Report appears under "used in".
- [x] **W8 · Divergence panel** · by 3 Dec · F5 · needs W6 · *done 4 Dec: the KPI page notes "Divisions define this KPI differently" whenever the visitor sees more than one current definition (Turnover shows it); "similar KPIs" are the editor's warning (M8) and the governance Duplicates tab*
  - Use a few hand-inserted `similarity_flags` rows until M7 lands. Done when: Turnover shows a "definitions diverge" warning.
- [x] **W9 · Vocabulary browser** · by 3 Dec · F8 · needs V4 · *done 22 Nov: `/vocabulary` tree, concept pages, search; all six schemes, the KPI Glossary from V4; 3 Dec: Measure Type, Metric Type and Division concept pages list their definitions by field value*
  - Done when: `/vocabulary` lists the schemes, and each concept page shows its definition, broader, narrower and related concepts, and the definitions tagged with it.
- [x] **W10 · Home page** · by 3 Dec · §10 · needs W4, W5 · *done 4 Dec: search box and category tiles lead to `/kpis`, "KPIs of <home division>" for a logged-in user, Recently Viewed*
  - Done when: it shows search, "KPIs of <your divisions>" for the logged-in user, and facet entry points.
- [x] **R3 · Dataset and data-quality section** · Liam + George · by 3 Dec · §3, §13 · needs D8 · *(in progress): draft in `docs/report/r3-dataset.md`, judgement points approved by George (1 Dec); Liam to move it into Overleaf; marked ready 5 Dec (George)*
- [x] **R4 · Six-question case study** · by 3 Dec · §13 · *marked ready 5 Dec (George)*
  - Done when: it is written from the §13 sketch and the question wording is checked against the course template.

### Ioanna
- [ ] **U5 · Wireframes: workflow pages** · by 1 Dec · F10–F16, §10
  - Definition editor with ML suggestions, My definitions, review queue, tag validation queue, community-tag promotion, governance flags. Exported to `docs/wireframes/`. Done when: Liam has reviewed them before starting W11.

---

## Workflows · 4–12 Dec

### George
- [x] **M7 · Similarity flags** · by 7 Dec · F9, §6, §14 Q3 · needs M2 · *done 1 Dec: 11 synonym and 11 divergence flags, every expected hit, false friend not flagged (0.573); `τ_high` = `τ_low` = 0.74; divergence also by differing formulas; `tests/test_similarity.py`*
  - `ml/similarity.py`: `possible_synonym` (above `τ_high`) and `definitions_diverge` (below `τ_low`). Done when: the expected hits listed in §6 are flagged, the false friend (*Inventory Amount* vs *Investment Amount*) is not, and the thresholds are recorded.
- [x] **M8 · Suggestions for new submissions** · by 8 Dec · F10, §6 · needs M2, M7 · *done 1 Dec: tags, measure type and the 5 closest definitions, "Check suggestions" button, rendered in the editor; Katerina's draft lists five Inventory Turnover definitions (0.60–0.54); `tests/test_suggest.py`*
  - One function the editor calls, `ml/suggest.py: suggest_for_definition(form)` (interface fixed 16 Nov, stub until now): theme and business-line suggestions, the measure type from the unit, and "a similar KPI already exists". It encodes only the new text, built like the batch's input (`tagger.definition_input`). Done when: W11 can call it and Katerina's scenario draft gets the near-duplicate warning (UC4).
- [x] **V6 · TTL export** · by 10 Dec · F15, §5 · needs V4 · *done 1 Dec: `kpi-catalog export`, `vocab/export.py`; merged and related synonym flags change the glossary; promoted labels tested with the `vocab_label_edits` rows W16 will write; `tests/test_export.py`*
  - Done when: it writes `vocab/kpi-vocabulary.export.ttl` from the database, including promoted and merged labels, and rdflib parses the result.
- [x] **P5 · OWL go/no-go** · 12 Dec · §5 (stretch S1), §14 Q5 · *done 1 Dec: no-go*
  - Done when: the decision is in the PRD; if it is "go", S1 gets broken into tasks here.

### Liam
- [x] **W12 · My definitions** · by 8 Dec · F11 · needs W3 · *done 15 Nov: tabs by status with counts, latest review comment, Edit link on drafts; 22 Nov: restyled from the wireframe (Pending Review, Create New KPI)*
  - Done when: a user's own drafts, in-review and rejected definitions are listed with their review comments.
- [x] **W13 · Review queue** · by 8 Dec · F12, §4.5 · needs W3 · *done 22 Nov: `/review` with side panel and bulk approve; Noah and the Reviewer role covered in `tests/test_workflows.py`; 22 Nov: Review Definition Detail `/review/<id>` replaces the side panel*
  - Done when: a Reviewer can approve, reject or request changes with a comment, only in their own divisions and never on their own definitions, and the decision appears in the review history (as Noah; Dimitris's division-scoped case in pytest).
- [x] **W14 · Community tags** · by 8 Dec · F14 · needs W6 · *done 4 Dec: "+ Add Tag" on the definition and KPI pages for logged-in users (refused otherwise), existing labels reused, tag cloud on `/kpis` (removed 5 Dec: curators have the Community Tags page) (`tests/test_community_tags.py`)*
  - Done when: any user can add a tag to a definition, and browse shows a tag cloud.
- [x] **W11 · Definition editor and submit** · by 10 Dec · F10 · needs M8, U5 · *done 2 Dec: create and edit drafts (tags, Change Summary), M8's ML suggestions and similar-KPI warning in the editor, Save Draft / Submit for Review; Admin in-place edits of published definitions with an audit trail; tried by Liam on the built site*
  - Build the form first; plug in M8 when it is ready. Done when: a Contributor or Curator can create and edit a draft, sees the ML suggestions and the similar-KPI warning, and submits it (draft → in_review).
- [x] **R5 · Personas and use cases section** · Liam + Ioanna · by 10 Dec · §7–8 · needs U1, U2 · *marked ready 5 Dec (George)*
- [x] **W15 · ML tag validation queue** · by 12 Dec · F13 · needs W6, M2 · cut #3 · *done 22 Nov: `/curate/tags`, lowest confidence first, official tags only*
  - Done when: a Curator (own division) or the Admin (all divisions) can accept, change or reject "auto" tags, lowest confidence first, and rejected tags are hidden.
- [x] **W16 · Community-tag promotion and TTL export button** · by 12 Dec · F15 · needs W14, V6 · cut #4 · *done 4 Dec: merge and promote from the KPI page ("Manage #tag"): `northstar` and `North Star` merged into `north-star`, promoted to a synonym of a concept, in the export; promote to a KPI synonym or a new concept too; the panel links the TTL download (`tests/test_community_tags.py`)*
  - Done when: Noah can merge `northstar` and `North Star` into `north-star` and promote it, and the export contains the new label. Write the altLabel as a `vocab_label_edits` row on the concept (`kpi:` or `kv:`); the button serves `vocab/export.turtle(con)`.
- [x] **W17 · Governance flags page** · by 12 Dec · F16 · needs M7 · cut #2 · *done 2 Dec: every resolve option tried by Liam on the real M7 flags (keep both, related, merged as synonym, not a duplicate); the unit inconsistencies tab went with T3 (3 Dec)*
  - Done when: Noah can merge, relate or dismiss each flag.
- [x] **W20 · Supersede a definition in the app** · Liam · by 12 Dec · F7, §4.5, §14 Q7 · needs W11, W13 · cut #5 · *closed 5 Dec without code: §14 Q7 decided by George, versioning stays seed-only (the version chain is shown, never changed)*
  - The PRD shows `approved → deprecated (superseded_by_id)`, but no task builds it. First settle §14 Q7. Done when: either a Curator can submit a new version of an approved definition, and approving it deprecates the old one and moves its dashboard links, lineage and community tags to the new one (the same rule as `test_nothing_links_to_a_superseded_definition`); or Q7 decides versioning stays seed-only and this task is dropped.
- [x] **W21 · Vocabulary management** · Liam · by 12 Dec · F19, §5, §10 · needs W9 · *done 22 Nov: `/vocabulary/manage` (Categories, Relationships, Synonyms, Details), app edits in `vocab_concepts` / `vocab_label_edits`, `skos.effective_vocab` used by every reader*
  - Done when: Katerina can add a synonym and a new theme that then appear in the vocabulary browser and the tag picker, seed and tagged concepts can't be deleted, broader-term cycles are refused, and the TTL file is never changed.
- [x] **W22 · SPARQL query page** · Liam · by 12 Dec · F20, §10 · needs V6 · *done 4 Dec: `/sparql`, linked from `/kpis`; read-only, SERVICE refused, example queries (`tests/test_sparql.py`)*
  - New request (4 Dec). Done when: anyone can run a SPARQL query over the vocabulary from a page linked between the search bar and the filters, and see the results as a table; updates and federated queries are refused.
- [x] **R6 · Vocabulary section** · Liam + George · by 12 Dec · §5 · needs V5 · *marked ready 5 Dec (George)*
  - Includes "What SKOS can't express" with the ATOPU example and why OWL was dropped (P5; reasons in §5).
- [x] **R7 · ML section** · Liam + George · draft by 12 Dec, final numbers by 17 Dec · §6 · needs M5, M9 · *marked ready 5 Dec (George)*
  - Method, results against the baselines, and how ML improves the organization.

### Ioanna
- [ ] **U2 · User journeys UC1–UC9** · by 12 Nov · §8 · *(in progress): Ioanna's nine journeys are in since 1 Dec and replace the old UC1–UC4; seed data filled in (D10); the issues in §14 Q9 are open*
  - In `docs/user-journeys.md`. Done when: each step names the page, the action, what the user sees and the seed data it needs (George adds any missing data in D10).
- [ ] **U3 · Site-map figure** · by 15 Nov · §10
  - Done when: an image of the §10 site map (pages and who can open them) is ready for R1 and the report.
- [ ] **U6 · Walk through UC1–UC3 and UC5 on the built site** · by 5 Dec · §8 · needs W4–W10
  - Done when: every journey step has been tried as Emma, and the gaps are listed for Liam (as new W tasks or under W19).

---

## Polish · 13–17 Dec

### George
- [x] **M9 · Final ML metrics** · by 15 Dec · §6 · needs M5, M7 · *done 1 Dec: similarity section, string baselines and settings in the report; thresholds kept; 16 flags judged by George (synonyms: 3 of 11 same, 10 of 11 at least related; divergence: 3 of 5 conflicts)*
  - Done when: `reports/ml_eval.md` has the final numbers and the chosen thresholds are recorded in PRD §14 Q3.
- [x] **D9 · Annotated dataset and downloads page** · by 17 Dec · F17, §4.5 · needs M6, V6 · *done 1 Dec: `kpi-catalog annotate`, `annotated.py`, `data/annotated/README.md`; `/downloads` serves the 85 public definitions and the TTL; clean build, no curator decisions*
  - Done when: `data/annotated/` has the seed's CSV layout after ML and curation plus `definitions_annotated.csv`, and `/downloads` serves it along with the TTL.

### Liam
- [x] **W18 · About page** · Liam + Ioanna · by 15 Dec · F18 · *done 5 Dec (George): `/about` with the problem, the five demo users and their roles, UC1–UC8 with a start link each, the method and the site map with who may open each page; counts from the database, site map from `web.PAGES` (`tests/test_about.py`); Ioanna to check the persona and use-case wording*
  - Done when: it covers the problem, personas, use cases, method and site map.
- [x] **R8 · Site-map section** · by 15 Dec · §10 · needs U3 · *marked ready 5 Dec (George)*
- [ ] **W19 · Polish and fix walkthrough issues** · by 17 Dec · §8 · needs U6, U7 · *5 Dec, Liam's own walkthrough of UC3, UC4, UC7, UC10: Community Tags page built, compare-page warning, exact-name search first, review confirmations and Review History heading; still waiting for U6 and U7*
  - Done when: UC1–UC8 run end to end with the scenario data and every issue from U6 and U7 is closed or consciously dropped.
- [x] **R9 · Challenges and class concepts** · by 17 Dec · §13 · *marked ready 5 Dec (George)*
  - Curation decisions, the limits of SKOS, ML against baselines, official vs community tags, permissions vs transparency.

### Ioanna
- [ ] **U7 · Walk through UC4 and UC6–UC8 and write the demo script** · by 15 Dec · §8 · needs W11–W17
  - Done when: the gaps are listed for Liam, and `docs/demo-script.md` has a click path and talking points for each persona.

---

## Ship · 18–21 Dec
- [x] **U8 · Report screenshots** · Ioanna · by 18 Dec · §8 success criteria · needs W19 · *marked ready 5 Dec (George)*
  - Done when: every use-case step has a screenshot for the report and the slides.
- [x] **P6 · Fresh-clone check** · George + Liam · by 19 Dec · §11 · *done 11 Dec (George): a fresh clone set up from the README passes `kpigen --strict` (seed byte-identical) and 433 tests, builds and serves the site; TTL export identical, annotated dataset re-made from a clean build (timestamps only); scratch files removed*
  - Done when: following the README on a fresh clone builds the database, runs the site, and produces the TTL and the annotated dataset; `vocab/kpi-vocabulary.export.ttl` and `data/annotated/` are re-exported from that build and the committed files are up to date (timestamps aside).
- [x] **R10 · Presentation slides** · owner from P4 · by 19 Dec · §13 · *marked ready 5 Dec (George)*
  - Done when: the slides cover the problem, the organization approaches and how they fit together, and the ML results, and lead into the live demo (U7).
- [x] **R11 · Demo rehearsal** · all · by 20 Dec · needs R10, U7 · *marked ready 5 Dec (George)*
- [x] **R12 · Contribution statement** · all · by 20 Dec · §13 · *marked ready 5 Dec (George)*
- [x] **R13 · Submit the final report and deliverables** · Liam · 21 Dec · needs R3–R9, R12 · *marked ready 5 Dec (George)*
  - Done when: the report is 5–6 pages in ACM format, the team has proofread it, and it is submitted with the website, annotated dataset, vocabulary and slides.

---

## Stretch · only once the current milestone's tasks are done (§9)
- [x] **S1 · Small OWL schema** · *dropped 1 Dec: P5 is no-go* · §5
- [ ] **S2 · Semantic search with the stored embeddings** · George · F3, §9
- [ ] **S3 · Comments on definitions** · Liam · §9
- [ ] **S4 · Dashboard page listing its definitions** · Liam · §9
- [x] **S5 · Cohen's κ on the gold set** · *dropped 15 Nov: the gold set has one annotator (M3)*
