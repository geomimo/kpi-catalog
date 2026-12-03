# KPI Catalog

University group project for *Information Organization*: a website that organizes KPI definitions of a fictional retail group (Konfusio) with 8 divisions. It combines SKOS controlled vocabularies, faceted browsing, a folksonomy, ML auto-tagging, and a contributor → reviewer workflow with division-scoped roles.

- Requirements: [docs/PRD.md](docs/PRD.md) (read it before planning any feature)
- Assignment text: [group_project_description.md](group_project_description.md)
- Tasks and progress: [docs/TASKS.md](docs/TASKS.md). Prompts refer to tasks by ID (e.g. "work on W4"): check the task's "needs" are done, read the PRD sections it cites, and tick it when its "Done when" holds.

## Deadlines and capacity
- Mid-term description: **19 Nov 2026**. Final delivery (website, annotated dataset, vocabulary, presentation, ACM report): **21 Dec 2026**.
- Team of 3, part-time: George (dataset, vocabulary, ML), Liam (web app, report), Ioanna (UI wireframes, personas, user journeys). **Prefer the smallest change that satisfies a course requirement.** Don't add features outside PRD §9 without asking; use the cut order in PRD §12 when scope must shrink.

## Key decisions (details in the PRD)
| Topic | Decision |
|---|---|
| Dataset | Not fixed yet; the earlier sample catalog was inspiration only. A deterministic `kpigen`, written from scratch (fixed seed, no LLM or network calls at generation time), generates `data/seed/*.csv` (108 definitions). KPI text is **real** (HF `kavish218/multi_domain_dataset` @ `c148c8c`, dbt `jaffle-sl-template` @ `c54c8fb`, downloaded into git-ignored `data/raw/`) plus a few conflict cases and one quality KPI (PRD §14 Q2) we designed; the organization around it is synthetic. Our own seed text (KPI descriptions, conflict-case texts, community tags) was drafted with GenAI and is labelled so (PRD §3.5). Rows that don't fit the retail-group profile are excluded with a reason. See PRD §3. |
| Schema | `schema.sql` is the single source of truth (PRD §4): the seed is validated against it and the app is built from it. IDs are fixed in the curation files and never renumbered. |
| Stack | Flask + Jinja + SQLite (FTS5), Python 3.14 via uv. Local demo only, no hosting. |
| Roles | 5 division-scoped roles (Observer, Contributor, Curator, Reviewer, Admin). "Log in as" one of four users only (personas Emma, Katerina, Noah, plus Anna for UC6: `auth.PERSONA_USER_IDS`; no real auth); permissions are checked for real; tests cover all five roles by setting the session user. No admin management UI (PRD §7, §10). |
| Visibility | Approved and deprecated definitions are readable by everyone; drafts, in-review and rejected definitions only within the division (plus owner and Admin). |
| Versions | When a definition is superseded, its dashboard links, lineage and community tags move to the successor; the old version keeps only its review history and version chain (PRD §4.5). |
| Vocabulary | SKOS in Turtle (`vocab/kpi-vocabulary.ttl`), namespace `https://example.org/kpi-catalog/vocab/`. Schemes: Category (Balanced Scorecard + themes), Business line (NAICS), Division, Measure Type (looked up from `unit` with `vocab/skos.measure_types()`, never stored; PRD §4.2), Metric Type (dbt Semantic Layer), KPI Glossary. Division and KPI Glossary are generated from the database (`vocab/glossary.combined(con)`); glossary concepts are `kpi:<slug>` and take altLabels, subjects and lineage from every **non-draft** definition (PRD §5). Concept local names are stable IDs; units, metric types and NAICS codes are typed `skos:notation`s (PRD §5). OWL: no-go (P5, 1 Dec; PRD §5). Runtime changes (Vocabulary Management, W21) live in SQLite (`vocab_concepts`, `vocab_label_edits`) and `skos.effective_vocab(con)` applies them on top of the TTL: every reader uses it, never the TTL directly (only `ml/gold.py` and `ml/evaluate.py` read the TTL, their labels are fixed to it); the app never writes the TTL (PRD §5). Glossary changes are applied in `glossary.combined(con)`: promoted altLabels, and merged synonym flags (both KPIs kept, each other's name as altLabel, `skos:closeMatch`, never `exactMatch`: it is transitive); export: `vocab/export.py` (V6). |
| ML | Embedding similarity with `sentence-transformers/all-MiniLM-L6-v2`: tags Theme + Business line (the seed has none), flags synonyms and diverging definitions (`ml/similarity.py`: approved definitions only; divergence = low similarity or differing formulas; `τ_high` = `τ_low` = 0.74), suggests tags on submit. ML tags show as official with an "auto" marker until a curator accepts or rejects them. The batch skips deprecated definitions (PRD §6, §14 Q8). Every definition keeps its best theme and business line; `τ_min` only gates a second theme. Official tags are `TAG-<concept local name>`. Evaluated against gold labels in `data/gold/` and baselines (`reports/ml_eval.md`, M5); `τ_min` = 0.54. |
| Tags | Official tags (`tags.kind = official`, SKOS concepts) and community tags (`kind = community`, folksonomy) attach to definitions and are always displayed as separate groups. Facets use official tags only; community tags get their own filter. Curators and Admin can promote community tags into SKOS. |
| Personas | Seed users: Emma Papadopoulos (USR-005, Observer), Katerina Okafor (USR-007, Curator), Noah Garcia (USR-053, Admin). Anna Okafor (USR-009, Contributor) is in the switcher for UC6 but has no persona write-up. |

## Commands
- `uv sync`: install dependencies
- `uv add <pkg>`: add a dependency (use uv, never pip)
- `uv run kpigen download`: fetch the pinned sources into `data/raw/` (the only network step)
- `uv run kpigen`: generate `data/seed/` and validate it (`schema.sql` + `tests/test_seed_rules.py`); `--strict` also fails on any `TODO(george)` placeholder
- `uv run pytest`: generator, seed, vocabulary (with Skosify), gold-set, tagger, similarity, suggestion, evaluation, database, build and web tests (the tagger and build tests use a fake encoder, not the model)
- `uv run kpi-catalog build`: build the demo database `instance/catalog.sqlite` from the seed (schema, seed, official tags), run T1/T2 tagging (M2) and the similarity flags (M7), then rebuild the search index (M6; deletes definitions made in the app)
- `uv run kpi-catalog export`: write the database's whole vocabulary to `vocab/kpi-vocabulary.export.ttl` (V6; `--db`, `--out`; the file is committed: re-export from a clean build and commit it whenever the seed, the TTL or the tags change, and in P6)
- `uv run kpi-catalog annotate`: write the annotated dataset to `data/annotated/` (D9; committed: re-run from a clean build together with `export`; its README is hand-written)
- `uv run python -m kpi_catalog.ml.tagger`: re-run the ML batch (tags, similarity flags, search index) on an existing database, e.g. after definitions were added in the app
- `uv run python -m kpi_catalog.ml.evaluate`: score the tagger against the gold sets and baselines, write `reports/ml_eval.md` (M5, M9: also the similarity flags, string baselines and settings; never edit that file by hand)
- `uv run python -m kpi_catalog.ml.gold flags`: blank sheet for judging the similarity flags (M9; never overwrites `data/gold/flags_annotator_a.csv`, which a person fills in)
- `uv run python -m kpi_catalog.ml.gold prepare|finalize`: gold-set sample, blank annotator sheet and T2 gold / check the sheet and write `t1_gold.csv` (M3; one annotator, George; see `data/gold/README.md`)
- `uv run flask --app kpi_catalog.web init-db`: the same database without ML tags (quick; deletes the old file, a failed build leaves none)
- `uv run flask --app kpi_catalog.web run --debug`: run the web app (community-tag curation and About are still placeholders)

## Layout (planned, see PRD §11)
- `schema.sql`: the one schema definition.
- `src/kpigen/`: seed generator code. `kpigen/curation/*.csv` (domain_to_division, kpis, row_to_kpi, exclusions, relationships) and `kpigen/scenarios.yaml` hold every data decision (GenAI-drafted, reviewed by George and Ioanna; never call them "hand-assigned", PRD §3.4). To fix one definition's owner, status and reviews without reshuffling the random fill, use `pinned_definitions` (a new `definition_fixtures` entry changes everything generated after it). `data/seed/` is its output and is never edited by hand; change the curation files or the generator instead.
- `tests/test_seed_rules.py`: the PRD §3.6 business rules every seed must pass; `tests/test_kpigen.py`: generator tests.
- `data/raw/`: pinned source downloads (git-ignored; never commit them).
- `data/gold|annotated/`: gold labels and the exported annotated dataset. Gold labels are made by people only, never by an LLM or the tagger. Every data-quality decision is logged in `data/quality_log.md` (it feeds the report), under a permanent ID (S, E, Q, C, L; never renumber).
- `vocab/`: hand-authored SKOS seed `kpi-vocabulary.ttl` (checked by `tests/test_vocabulary.py`) + generated exports.
- `src/kpi_catalog/{data,vocab,ml,web}/` + `db.py`. `web/` exists: app factory and the site-map table `PAGES` in `__init__.py` (pages with a real view are listed in `VIEWS`, the rest are placeholders), `home.py` (homepage queries, "Recently Viewed" in the session), `catalog.py` (`/kpis` browse with facets and search: FTS5 + vocabulary expansion), `kpis.py` (KPI concept, definition and compare pages; tabs are `?tab=` links), `account.py` (log in as, role-based menus, 403 page), `editor.py` (definition editor, My Definitions), `review.py` (review queue and `/review/<id>`; `apply_decision()` is the one place a review is written), `vocabulary.py` (vocabulary browser), `vocab_manage.py` (Vocabulary Management), `curation.py` (ML tag validation), `governance.py` (flags dashboard; tables with a `?id=`/`?flag=` side panel and POST actions), Jinja templates (`base.html` has the shared top bar; icons are Tabler SVGs in the `_icons.html` macro, MIT; `_kpi_macros.html` has status chips, tabs and tag groups), `static/app.css` (the one stylesheet: colours and radii as CSS variables; reuse them, no CDN, no JS build). `tests/conftest.py` builds a temp database for the web tests; `tests/test_web.py` requests every route. `db.py` exists: `build()` (plain function: schema, seed, official tags, search index; reused by `kpi-catalog build`), `build_search_index()` (FTS5 table `definitions_fts`; re-run after tags change), `get_db()` per request. `cli.py`: the `kpi-catalog` command; `build` = `db.build()` + `tagger.run()` (tags, similarity flags, search index), `export` = `vocab/export.py` (`turtle(con)` is what `/downloads` and W16's button serve; `tests/test_export.py`), `annotate` = `annotated.py` (all definitions; `/downloads`, `web/downloads.py`, serves `flat_csv` for `auth.PUBLIC_STATUSES` only; `tests/test_annotated.py`); `tests/test_build.py` checks the whole chain with a fake encoder. The CSV loading is shared with kpigen (`kpigen.validate.fill_from_seed`), never duplicated. ML so far: `vocab/skos.py` (concepts, official tags, measure-type lookup), `vocab/browse.py` (schemes, tree, concept, search for the browser; reads the graph, lists nothing), `vocab/glossary.py` (generated schemes, `label_index()` for search expansion), `ml/gold.py`, `ml/tagger.py`, `ml/similarity.py` (M7 flags), `ml/evaluate.py`.
- `src/kpi_catalog/auth.py`: `has_permission(user, code, division)` is the one permission check, `can_edit_definition(user, d)` the one edit rule (drafts: owner/proposers/Admin; in_review and approved: Admin only, audited in `definition_edits`), and `visible()` the one PRD §4.5 visibility rule (every query that lists, counts or opens definitions uses it); `require(code)` guards routes. `fields.py`: allowed unit/grain/metric type/status values (tested against `schema.sql`). `ml/suggest.py`: `suggest_for_definition(form)`, the editor's one call for suggestions; returns `{tags, measure_type, similar, unavailable}` for the current user (only definitions they may see; `TAU_SIMILAR` = 0.50); `get_encoder()` loads the model on first use and `tests/conftest.py` replaces it in every test (PRD §6).
- `docs/report/`: Markdown drafts of report sections (R3) until Liam moves them into Overleaf; GenAI-drafted, every number must match the seed.
- `instance/`: the built app database and embeddings (git-ignored). `reports/`: ML spot check and evaluation, vocabulary validation (`vocab_validation.md`, V5; a new Skosify warning must be fixed or explained there and in `tests/test_skosify.py`), report figures (`figures/`).
- `docs/TASKS.md`: task tracker. `docs/user-journeys.md`, `docs/wireframes/`, `docs/demo-script.md`: Ioanna's UX inputs for the web pages and the demo.
- `exploration.ipynb`: scratch notebook.

## Conventions
- Never use an LLM to write or alter source KPI text (HF/dbt names, definitions). Seed text we supply ourselves may be GenAI-drafted (waived by George, 5 Nov) but must be listed as such in PRD §3.5 and kept out of the ML evaluation's scored text.
- The SKOS vocabulary is the single source of concept URIs: tags, facets and search expansion all reference it, so never hard-code category lists.
- Keep ML offline/batch for seed data; only new submissions are encoded at runtime.
- Persona prose in docs uses they/them pronouns.

## Keeping the docs in sync (mandatory)
Every new, changed or removed feature or decision must be recorded **in the same piece of work**, in each file where that information belongs. Update the existing text; don't append a contradicting note.

| File | Record here | Don't put here |
|---|---|---|
| `docs/PRD.md` | The decision and its reason: scope, features (§9), schema (§4), vocabulary (§5), ML (§6), personas and use cases (§7–8), site map and permissions (§10), milestones (§12), open questions (§14). Update "At a glance" if the big picture changes, the Status line in the header, and add a row to the **Change log (§15)**. | Setup steps |
| `CLAUDE.md` | Anything a future session needs to work correctly: key decisions table, commands, layout, conventions. One line per decision, pointing to the PRD section. | Feature details already in the PRD |
| `README.md` | What a newcomer needs: what the site does, current status, setup and run commands, data sources. | Design rationale |
| `docs/TASKS.md` | Task status (tick when done), new tasks with the next free ID, changed owners or dates | Decisions and their reasons |

Before finishing a task, check all three files against the change (renamed concepts, commands, paths, counts) and tick the task in `docs/TASKS.md`.
