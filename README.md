# KPI Catalog

A website that helps employees of a (fictional) multi-unit company find, understand and compare the KPIs their organization uses, and helps unit managers and data stewards keep those definitions consistent.

Group project for the course *Information Organization*.

## Why
- **New employees** don't know which KPIs matter to their unit or how each one is defined, so someone has to explain it every time.
- **Units miscommunicate:** the same KPI name means different things in different units, and different names often mean the same thing.

## What the site does
- **Browse and search** KPIs with facets: Division, KPI Category (Balanced Scorecard, two levels), Business line, Measure Type, Metric Type, Grain and Status, a separate community-tag filter, and an A–Z index.
- **Compare definitions** of the same KPI across units, with warnings where they diverge.
- **Controlled vocabulary** in SKOS (Turtle), downloadable.
- **ML auto-tagging** with sentence embeddings, plus detection of synonyms and conflicts.
- **Lineage and usage**: what each KPI is computed from, and which dashboards use it.
- **Roles** (log in as Emma, Anna, Katerina, Dimitris or Noah): Observers explore; Contributors and Curators write definitions with tag suggestions; Reviewers approve them; Curators and Admins validate ML tags and promote user tags into the vocabulary.

The full scope, personas, use cases and plan are in **[docs/PRD.md](docs/PRD.md)**.

## Status
*As of 11 Dec 2026.* The seed generator `kpigen` and `schema.sql` (reviewed) are written and the seed validates (108 definitions). The ML stack (`sentence-transformers` with `all-MiniLM-L6-v2`) runs on Python 3.14. The curation files and our own texts (drafted with GenAI) have been reviewed. Vocabulary v0 (`vocab/kpi-vocabulary.ttl`, SKOS) is written and reviewed, and its NAICS codes are checked against NAICS 2022; the Division and KPI Glossary schemes (KPI names and their synonyms) are generated from the database. The whole vocabulary passes a Skosify check (`reports/vocab_validation.md`). Data-quality findings and decisions are logged in `data/quality_log.md`. The first ML tagging run (theme and business line) and the similarity flags (possible synonyms, diverging definitions) are done; the evaluation against hand-made gold labels and baselines is in `reports/ml_eval.md`. `uv run kpi-catalog build` builds the app database (SQLite with a full-text search index) from the seed and auto-tags it. The web app has the homepage, the KPI, definition and compare pages, "log in as" with permission checks, the definition editor, My Definitions, the review queue with a review page per definition, ML tag validation, the governance dashboard, the vocabulary browser and Vocabulary Management, and editing definitions (Admins also published ones, with an audit trail); browse with facets and search (with synonyms from the vocabulary) work too; the Downloads page offers the vocabulary and the annotated definitions; community tags can be added, merged and promoted into the vocabulary, and the vocabulary can be queried with SPARQL (`/sparql`); the About page explains the project and lists the demo users, use cases and site map; a Community Tags page lists the tags by use for every logged-in user, and points out spelling variants to curators. Superseding definitions happens only in the seed data. ATOPU's Related KPIs tab links it to the revenue and order KPIs, and the community-tag merge list is alphabetical (9 Dec). The definition editor suggests tags and lists similar definitions (the first check loads the ML model, about 3 seconds). `uv run kpi-catalog export` writes the vocabulary to one Turtle file. The annotated dataset is in `data/annotated/` (see its README). The final ML metrics, including the hand-judged similarity flags, are in `reports/ml_eval.md`. A fresh clone, set up by following this README, builds the database, passes all tests and reproduces the committed seed, vocabulary export and annotated dataset (P6, 11 Dec). Still open: the use-case walkthroughs and demo script (U6, U7), their fixes (W19), the user journeys, site-map figure and workflow wireframes (U2, U3, U5); the report and slides are in Overleaf. Final delivery: 21 Dec 2026. Tasks and progress are tracked in [docs/TASKS.md](docs/TASKS.md).

## Setup
Requires [uv](https://docs.astral.sh/uv/) and Python 3.14.

```bash
uv sync
uv run kpigen download                 # fetch the pinned sources into data/raw/ (git-ignored)
uv run kpigen                          # generate data/seed/*.csv and validate it against schema.sql + business rules
uv run pytest                          # generator, seed, vocabulary (with Skosify), gold-set, tagger, evaluation, database, build and web tests
uv run python -m kpi_catalog.ml.gold prepare   # gold-set sample and annotator sheet (see data/gold/README.md)
uv run kpi-catalog build                         # build instance/catalog.sqlite from the seed and auto-tag it
uv run kpi-catalog annotate                      # write the annotated dataset to data/annotated/
uv run kpi-catalog export                        # write the whole vocabulary to vocab/kpi-vocabulary.export.ttl
uv run python -m kpi_catalog.ml.evaluate            # score the ML against the gold sets, write reports/ml_eval.md
uv run flask --app kpi_catalog.web run --debug   # web app at http://127.0.0.1:5000
```

`uv run kpigen --strict` also fails if any `TODO(george)` placeholder is left in the curation files. The first ML run downloads the `all-MiniLM-L6-v2` model (about 90 MB) into the Hugging Face cache; after that it runs offline. `uv run python -m kpi_catalog.ml.tagger` re-runs the auto-tagging on an existing database (e.g. after adding definitions in the app); `uv run flask --app kpi_catalog.web init-db` builds the database quickly without auto-tags.

**Note:** `kpi-catalog build` (and `init-db`) rebuild the database from the seed, so definitions created or edited in the app, and changes made in Vocabulary Management, are lost (`kpi-catalog export` saves the vocabulary to a file first, but a rebuild doesn't read it back). That is fine for the demo; rebuild before a demo run to start clean.

## Data
The seed catalog (108 KPI definitions of 62 KPIs for Konfusio, a fictional retail group with 8 divisions) is generated by a deterministic script, `kpigen` (code in `src/kpigen/`, hand-edited inputs in `kpigen/curation/` and `kpigen/scenarios.yaml`, output in `data/seed/`, never edited by hand). The KPI text is real:
- [`kavish218/multi_domain_dataset`](https://huggingface.co/datasets/kavish218/multi_domain_dataset) on Hugging Face (rows that fit the company);
- dbt Labs [`jaffle-sl-template`](https://github.com/dbt-labs/jaffle-sl-template) (Semantic Layer metrics with formulas and lineage);
- a few conflict cases and one quality KPI we designed (texts drafted with GenAI and labelled as such, PRD §3.5).

Neither external source declares a licence, so they are downloaded at pinned versions and not committed. Users, roles, reviews and dashboards are synthetic. See PRD §3.

## Contributing
When you add, change or remove a feature, record it in the same piece of work: the decision and its reason in [docs/PRD.md](docs/PRD.md) (including a row in its change log, §15), working conventions in [CLAUDE.md](CLAUDE.md), and setup or usage changes here. CLAUDE.md lists what goes where.

## Team
- Ioanna: UI wireframes, personas, user journeys
- Liam: web app (back and front) and report
- George: dataset, ontology, ML
