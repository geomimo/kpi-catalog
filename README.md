# KPI Catalog

A website that organizes the KPI definitions of **Konfusio**, a fictional retail group with 8 divisions. Employees can find a KPI, see how each division defines it, and spot where the definitions disagree. Contributors, reviewers and curators keep the catalog consistent.

Group project for the course *Information Organization* (final delivery 21 Dec 2026), by George, Liam and Ioanna.

**The problem.** In a company with many departments, the same KPI name means different things: *Turnover* is counted one way in Finance, another in Commercial and a third in Product. Different names also mean the same thing (*Inventory Turnover* and *Stock Turnover Rate*). New employees can't tell which KPIs matter to them or what they mean.

**The approach.** The site combines several ways of organizing the same collection:
- a formal **SKOS controlled vocabulary**, which drives the facets, the official tags and synonym-aware search;
- an informal **folksonomy** of community tags, kept visibly separate from the official tags; curators can promote good tags into the vocabulary;
- **ML auto-tagging** with sentence embeddings, which also detects synonyms and diverging definitions;
- a **contributor → reviewer workflow** with division-scoped roles.

## Deliverables in this repository

| Deliverable | Where |
|---|---|
| Website | `src/kpi_catalog/web/` (Flask). Run it with the [quick start](#run-the-website) below |
| Annotated dataset | [`data/annotated/`](data/annotated/): start with `definitions_annotated.csv`. Its [README](data/annotated/README.md) explains how it was made, its columns and the tables behind it. Also downloadable from the site's Downloads page |
| Controlled vocabulary (standard format) | SKOS in Turtle: [`vocab/kpi-vocabulary.ttl`](vocab/kpi-vocabulary.ttl) is the hand-written seed, and [`vocab/kpi-vocabulary.export.ttl`](vocab/kpi-vocabulary.export.ttl) is the complete vocabulary with all six schemes, as served on the Downloads page |
| ML evaluation | [`reports/ml_eval.md`](reports/ml_eval.md) (generated) and gold labels in [`data/gold/`](data/gold/) |
| Data-quality log | [`data/quality_log.md`](data/quality_log.md): every finding and decision, with a permanent ID |
| Vocabulary validation | [`reports/vocab_validation.md`](reports/vocab_validation.md) (Skosify), and concept trees in [`reports/figures/`](reports/figures/) |
| Report and presentation | Submitted separately (ACM two-column report from Overleaf, and slides) |

## Run the website

Requires [uv](https://docs.astral.sh/uv/); uv installs Python 3.14 itself if it's missing.

```bash
uv sync                                          # install dependencies
uv run kpi-catalog build                         # build the database from the committed seed and run the ML tagging
uv run flask --app kpi_catalog.web run           # open http://127.0.0.1:5000
```

The first build downloads the ML model `all-MiniLM-L6-v2` (about 90 MB) from Hugging Face; after that everything runs offline. The build takes under a minute. Rebuild it to reset the demo: it discards anything created in the app.

## Try it: demo users and use cases

There is no password. Open the **account icon (top right) → "Log in as"** and pick a user. The permissions are real: menus, pages and actions change with the user's role. Without logging in, you see the site as an anonymous reader.

| User | Role | Division | Persona |
|---|---|---|---|
| Emma Papadopoulos | Observer (reads only) | Finance | P1: a new business analyst learning the KPIs |
| Anna Williams | Contributor (writes own drafts) | Commercial | supporting user for UC6 |
| Katerina Okafor | Curator (edits the division's drafts, validates ML tags, manages the vocabulary) | Commercial | P2: Commercial Analytics Lead |
| Dimitris Jansen | Reviewer (approves or rejects submissions) | Commercial | supporting user, for reviewing |
| Noah Garcia | Admin (all divisions, governance) | Data & Analytics (role held group-wide) | P3: Data Governance Lead |

The **About** page (`/about`) lists the use cases, each with a link to its starting page, and the full site map with who may open each page.

| Use case | Log in as | Start at | What to look for |
|---|---|---|---|
| UC1 Explore KPI concepts | Emma | `/kpis/turnover` | One KPI with each division's definition and the note "Divisions define this KPI differently" |
| UC2 View a definition's details | Emma | `/kpis/turnover?tab=definitions` | Formula, unit, lineage diagram, dashboards that use it, review history |
| UC3 Compare definitions | Emma | `/kpis/turnover/compare` | The definitions side by side |
| UC4 Create and submit a definition | Katerina | `/definitions/new` | ML tag suggestions and a "similar KPI already exists" warning while writing; submit for review |
| UC5 Search for a KPI | Emma | `/kpis?q=ATOPU` | Faceted results; also try `stock turnover`, which finds *Inventory Turnover* through a vocabulary synonym, with the reason it matched |
| UC6 Track my definitions | Anna | `/my-definitions` | Own drafts, in-review and sent-back definitions with the reviewer's comments |
| UC7 Review and curate | Katerina, then Dimitris | `/curate/tags`, `/review` | Accept, change or reject the ML's "auto" tags; approve or reject submitted definitions |
| UC8 Govern the catalog | Noah | `/governance/flags` | Resolve the ML's possible-synonym and divergence flags; then, under Community Tags (`/curate/community-tags`), merge spelling variants (`northstar`, `North Star` → `north-star`) and promote a tag into the vocabulary |

Also worth a look: the vocabulary browser (`/vocabulary`), the read-only SPARQL endpoint over the vocabulary (`/sparql`, with example queries), and the Downloads page (`/downloads`).

## How the course requirements are met

| Requirement | In the project |
|---|---|
| A collection of content | 108 KPI definitions of 62 KPIs from 8 divisions, plus lineage, 35 dashboards and review history ([dataset](#the-dataset)) |
| Formal organization | SKOS vocabulary of six schemes; facets on Division, Category (two levels), Business line, Measure Type, Metric Type, Grain and Status; KPI lineage; synonym control in search |
| Informal organization | Community tags (40 seeded, anyone logged in can add more), shown apart from official tags, with their own filter; A–Z index; curators merge spelling variants and promote tags into the vocabulary |
| Simple ML to auto-tag with the vocabulary | Every definition gets a Category theme and a Business line as official tags pointing to SKOS concept URIs, marked "auto" until a curator checks them; plus synonym and divergence detection, and suggestions in the editor ([ML](#ml)) |
| ≥ 3 use cases and personas | 3 personas and 8 use cases, all demonstrable on the site (table above); the full journeys are in [`docs/user-journeys.md`](docs/user-journeys.md) |
| Site map | `/about` on the site, from the same page table the app uses (`src/kpi_catalog/web/__init__.py`) |

## The dataset

- **Real KPI text.** The KPI names, definitions and formulas come from two public sources, downloaded at pinned versions on 5 Nov 2026:
  - 82 rows of the Hugging Face dataset [`kavish218/multi_domain_dataset`](https://huggingface.co/datasets/kavish218/multi_domain_dataset) (`c148c8c`);
  - 15 Semantic Layer metrics, with formulas and lineage, from dbt Labs' [`jaffle-sl-template`](https://github.com/dbt-labs/jaffle-sl-template) (`c54c8fb`).

  We never altered this text.
- **Our own additions.** 11 definitions we wrote: the conflict cases (*Turnover* in three divisions; *ATOPU*, *Active Users* and *Gross Margin %* in two each), Katerina's draft for UC4, and one quality KPI. These texts were drafted with GenAI, reviewed by us, labelled as such in the data, and left out of the scored ML evaluation.
- **Synthetic organization.** Divisions, 53 users, roles, owners, statuses, review history, dashboards and community tags.
- **How it's generated.** `kpigen` (`src/kpigen/`) generates everything with a fixed seed and no network or LLM calls. Every data decision is in reviewable files under `kpigen/curation/` and `kpigen/scenarios.yaml`. The output is `data/seed/`, which is never edited by hand.
- **Quality control.**
  - The seed is validated against `schema.sql` (foreign keys, CHECKs, UNIQUEs) and against business rules (`tests/test_seed_rules.py`).
  - 27 source rows that don't fit a retail group were excluded, each with a reason.
  - Findings in the sources, exclusions, cases seeded on purpose and our own decisions are logged in [`data/quality_log.md`](data/quality_log.md).
- **Source files are not committed.** Neither source declares a licence, so the original files are not in the repository. The text of the selected rows is in the seed.

## Controlled vocabulary

SKOS in Turtle, namespace `https://example.org/kpi-catalog/vocab/`, six concept schemes:

| Scheme | Concepts | Based on |
|---|---|---|
| KPI Category | 15 | Balanced Scorecard perspectives with themes beneath them (two levels) |
| Business line | 10 | NAICS 2022 (codes as `skos:notation`, `closeMatch`/`broadMatch` to NAICS) |
| Measure Type | 5 | Units of measure (looked up from each definition's unit) |
| Metric Type | 5 | dbt Semantic Layer metric types |
| Division | 8 | Generated from the database |
| KPI Glossary | 59 | Generated from the database: one concept per KPI, with each division's name for it as `altLabel` and lineage between KPIs |

The vocabulary passes a Skosify check with one explained warning ([`reports/vocab_validation.md`](reports/vocab_validation.md)). Curators can extend it in the app (Vocabulary Management), and the Downloads page always serves the current version. We decided against an OWL ontology; the reasons are in the report.

## ML

Embedding similarity with `sentence-transformers/all-MiniLM-L6-v2`: each definition's text is compared with the vocabulary concepts' definitions.

**Theme (T1).** Scored against 40 hand-labelled definitions. One annotator (George), so there is no agreement figure.

| Method | Accuracy | Macro-F1 |
|---|---|---|
| Majority class | 37.5% | 0.078 |
| Keyword rules (vocabulary labels) | 57.5% | 0.278 |
| **Embedding similarity** | **85.0%** | **0.707** |

**Business line (T2).** Scored against 81 labels taken from the source's domain:

| Method | Accuracy | Macro-F1 |
|---|---|---|
| Majority class | 46.9% | 0.071 |
| Keyword rules | 56.8% | 0.380 |
| Embedding similarity | 48.1% | 0.506 |

This is a weak result. The tagger spreads its answers over more business lines (higher macro-F1) but is less often right than keyword rules. On the site these tags stay "auto" until a curator checks them.

**Synonyms and diverging definitions.** The tagger raises 11 possible-synonym and 11 divergence flags. It flags all the cases seeded for this purpose and leaves the seeded false friend (*Inventory Amount* vs *Investment Amount*) unflagged. Judged by hand, 10 of the 11 synonym flags are at least related KPIs, and 3 of the 5 scored divergence flags are real conflicts.

Full results, baselines and threshold tuning are in [`reports/ml_eval.md`](reports/ml_eval.md).

## Reproduce everything from scratch

```bash
uv run kpigen download                    # fetch the pinned sources into data/raw/ (the only network step; git-ignored)
uv run kpigen --strict                    # regenerate data/seed/ (byte-identical) and validate it
uv run pytest                             # 433 tests (without the download, the 8 that need the sources are skipped)
uv run kpi-catalog build                  # database + ML tags + similarity flags + search index
uv run kpi-catalog export                 # write vocab/kpi-vocabulary.export.ttl
uv run kpi-catalog annotate               # write data/annotated/
uv run python -m kpi_catalog.ml.evaluate  # score the ML, write reports/ml_eval.md
```

## Repository layout

```
schema.sql              the one database schema; the seed is validated against it and the app is built from it
kpigen/                 curation files and scenarios: every data decision
src/kpigen/             the seed generator
src/kpi_catalog/        the app: db.py (loader, search index), auth.py (roles, permissions, visibility),
  vocab/                SKOS loading, generated schemes, export
  ml/                   tagger, similarity flags, editor suggestions, gold sets, evaluation
  web/                  Flask views, Jinja templates, one stylesheet
data/seed/              generated seed (CSV)
data/annotated/         the annotated dataset
data/gold/              hand-made gold labels
vocab/                  the SKOS vocabulary (Turtle)
reports/                ML evaluation, vocabulary validation, figures
tests/                  pytest: generator, seed rules, vocabulary, ML, database, every web page and role
docs/                   PRD (requirements and decisions), task tracker, user journeys, report drafts
```

## Limitations

- **Local demo only.** "Log in as" stands in for real authentication.
- **Versions are seed-only.** The site shows a definition's version chain and review history but cannot make a new version.
- **Small gold sets.** Both gold sets are small, and the theme labels come from one annotator.
- **Thresholds.** The ML thresholds were tuned on the same small or seeded samples they are reported on.
- **Saving KPIs and comparisons (UC9)** was designed but not built.

## Use of generative AI

We used generative AI throughout the project, mainly Claude (Anthropic) through Claude Code. The team made the design decisions and reviewed, tested and is responsible for everything in this repository.

**Where AI was used:**
- **Code.** Almost every commit was written with Claude and carries a `Co-Authored-By: Claude` line. This covers the generator, the web app, the ML pipeline and the tests.
- **Documentation.** The requirements document (`docs/PRD.md`), the task tracker, the data-quality log, the report drafts in `docs/report/` and this README were drafted with Claude and reviewed by us.
- **Text we added to the dataset**, all reviewed by us and listed in [`docs/PRD.md`](docs/PRD.md) §3.5:
  - the curation decisions in `kpigen/curation/` (grouping, units, divisions, exclusions), reviewed by George and Ioanna;
  - the KPI descriptions;
  - the texts and formulas of the 11 definitions we wrote (the conflict cases, Katerina's draft and the quality KPI), marked `handwritten` in the data's `origin` column;
  - the community-tag labels;
  - a review comment;
  - three related-KPI links for ATOPU;
  - the labels, definitions and scope notes of the hand-written vocabulary (`vocab/kpi-vocabulary.ttl`).

**Where AI was not used, and safeguards:**
- **Source text.** The KPI names, definitions and formulas from Hugging Face and dbt were never written or changed by an AI.
- **ML evaluation.** The 11 definitions we wrote are left out of the scored evaluation, so the embedding model is not scored on text that another language model wrote.
- **Gold labels.** The theme labels and the judgements of the similarity flags in `data/gold/` were made by a person (George), not by an LLM or by our tagger.
- **The app.** The website calls no generative model. Its only ML is the sentence-embedding model `all-MiniLM-L6-v2`, run locally.

## Team

- **George:** dataset and generator, vocabulary, ML.
- **Liam:** web app, report.
- **Ioanna:** personas, user journeys, UI wireframes.

The contribution statement is in the report.

Design decisions and their reasons are in [`docs/PRD.md`](docs/PRD.md), and the task history in [`docs/TASKS.md`](docs/TASKS.md).
