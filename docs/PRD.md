# KPI Catalog: Product Requirements Document

| | |
|---|---|
| **Course** | Information Organization, group project |
| **Status** | Draft v5, 1 Dec 2026. `kpigen` and `schema.sql` written; the seed validates in strict mode (108 definitions); the ML stack runs on Python 3.14; curation files and the GenAI-drafted texts reviewed; company named Konfusio; the ML batch skips deprecated definitions (§14 Q8); vocabulary v0 written and reviewed (four hand-written SKOS schemes); data-quality log started (`data/quality_log.md`); NAICS codes checked (§14 Q4); gold-set sample and T2 gold ready, gold set labelled by one annotator, M3 done (§6); first ML tagging run done, M2; unit check done, M4; ML evaluation done and `τ_min` tuned, M5 (§6); Flask skeleton with placeholder pages for the whole site map; the database loader builds `instance/catalog.sqlite` with an FTS5 index (§11); homepage layout from the wireframe, with category tiles and "Recently Viewed" (§10, W10 in progress); KPI concept, definition and compare pages with lineage, usage, review history and the divergence banner (§10, W6–W8); "log in as" with four users, permission checks, the definition editor and My Definitions (§7, §8, §10, W3, W11, W12); the loader makes the official tags, V3; one build command `kpi-catalog build` (load → ML tags, unit check and similarity flags → search index), M6 (§11); vocabulary v1: Division and KPI Glossary schemes generated from the database, altLabels from every non-draft definition, V4 (§5); vocabulary checked with Skosify, V5 (§5); use cases are Ioanna's UC1–UC9, U2 (§8). Review queue (W13), ML tag validation (W15) and the governance dashboard (W17) built from Ioanna's wireframes, with a dependencies diagram on the definition page (§4.4, §8, §10). Vocabulary browser (W9), Review Definition Detail (W13) and the My Definitions restyle (W12) from Ioanna's wireframes (§5, §8, §10). Edit KPI Definition restyled with tags and Admin in-place edits (audit trail `definition_edits`), and Vocabulary Management (W21: app edits in SQLite on top of the TTL) (§4.6, §5, §9 F19, §10). Browse with facets and search with vocabulary expansion on `/kpis` (W4, W5; §10). Similarity flags (synonyms and diverging definitions), M7, and editor suggestions, M8 (§6). History in [§15](#15-change-log) |
| **Deadlines** | Mid-term description **19 Nov 2026** · Final delivery **21 Dec 2026** |
| **Team** | **A** = George (dataset, vocabulary, ML) · **B** = Liam (web app) · **W** = Liam (report) and Ioanna (personas, user journeys, UI wireframes). Slides owner still open ([§14](#14-open-questions)) |
| **Tasks and progress** | [`docs/TASKS.md`](TASKS.md) |
| **Source of truth for requirements** | [`group_project_description.md`](../group_project_description.md) |

Guiding rule: **build the smallest thing that satisfies every course requirement**, and make the organizing approaches visibly work together (the rubric rewards integration).

---

## At a glance (5-minute read)

**Status (11 Nov 2026):** planning is done (this PRD). The seed generator `kpigen` (written from scratch; there was no earlier generator to rework) and `schema.sql` (reviewed by Liam, 5 Nov) exist, and the generated seed passes validation. The curation files and the GenAI-drafted texts (see [§3.5](#35-real-vs-synthetic-state-this-in-the-report)) have been reviewed (George, 11 Nov); more demo cases may be added once the user journeys are written ([§3](#3-collection-and-generation-plan)). Vocabulary v0 (the four hand-written SKOS schemes, `vocab/kpi-vocabulary.ttl`) is written and reviewed (George, 11 Nov). The first ML tagging run (theme and business line) and the unit check are done (15 Nov, [§6](#6-ml-approach)); the website is not started.

**The problem.** In a company with many departments, the same KPI name means different things: *Turnover* is counted one way in Finance, another in Commercial and a third in Product. Different names also mean the same thing (*Inventory Turnover* = *Stock Turnover Rate*). New employees can't tell which KPIs matter to them or what they mean, and departments argue about numbers that were never comparable.

**The solution.** A KPI catalog website for a fictional retail group, **Konfusio**, with 8 divisions. Anyone can look up a KPI and see every division's definition side by side, what it is calculated from, and which dashboards use it. Divisions publish definitions through a review step, so the catalog stays trustworthy.

**How it works**

| Part | What it does | Why (course requirement) |
|---|---|---|
| **Seed data** (`kpigen`) | A deterministic script builds 108 **real** KPI definitions (from Hugging Face, dbt and a few hand-written conflict cases), plus a **synthetic** organization around them (users, roles, reviews, dashboards) | The collection we organize: real content, with a realistic organization around it ([§3](#3-collection-and-generation-plan)) |
| **SKOS vocabulary** | Controlled lists: Category (Balanced Scorecard), Business line (NAICS), Division, Measure Type, Metric Type, and a KPI Glossary with synonyms | Formal organization in a standard format ([§5](#5-controlled-vocabulary-skos)) |
| **Community tags** | Anyone can add free tags. They are shown apart from official tags, and curators promote good ones into the vocabulary | Informal organization, connected to the formal one |
| **ML** (sentence embeddings) | Tags every definition with a theme and a business line, flags wrong units, finds synonyms and diverging definitions, and suggests tags while someone writes a definition | "Simple ML to auto-tag", and it keeps the catalog organized as it grows ([§6](#6-ml-approach)) |
| **Roles and workflow** | "Log in as" one of four seed users. Observers read; Contributors and Curators write; Reviewers approve; the Admin governs | Different users get different interactions ([§7](#7-personas)–[§8](#8-use-cases)) |
| **Website** (Flask + SQLite) | Browse with facets, search that understands synonyms, a KPI page (definitions, lineage, dashboards), an editor, and review and curation queues | Shows the use cases working ([§9](#9-features)–[§10](#10-site-map-and-permissions)) |

**Who uses it**
- **Emma** (new analyst, Observer) learns the Finance KPIs and finds out why ATOPU differs between departments.
- **Katerina** (Commercial Analytics Lead, Curator) publishes Commercial's definitions; a reviewer approves them.
- **Noah** (Data Governance Lead, Admin) checks ML tags, resolves conflicts and tidies the community tags.

**Key choices and why**
- **Real definitions, synthetic organization.** Public KPI datasets have no departments, owners or approval history, so we generate those. The source KPI text is never generated; LLM-written source text would leave nothing to reflect on in the data-quality section and would make the ML evaluation circular. **Exception (5 Nov):** the few texts we had to write ourselves (KPI descriptions, conflict cases, community tags) were drafted with GenAI and are labelled as such ([§3.5](#35-real-vs-synthetic-state-this-in-the-report)).
- **One coherent company.** Source rows that don't fit a retail group (hospitals, municipalities, households) are excluded, with a recorded reason.
- **SKOS rather than OWL.** It is simpler and made for controlled vocabularies. What SKOS can't express (who owns a definition, what it is built from) lives in the database; OWL is a stretch goal ([§5](#what-skos-cant-express-report-material--stretch-goal)).
- **Pretrained embeddings rather than training a classifier.** With about 108 short definitions there is too little data to train on.
- **Approved definitions are visible to everyone.** The point is transparency across departments; only drafts are restricted to the division.
- **"Log in as" rather than real login.** Authentication isn't graded, but permission checks are still real.

**Deliverables:** website (local demo), annotated dataset, SKOS file, presentation and a 5–6 page ACM report by **21 Dec**; mid-term description by **19 Nov**.

---

## 1. Overview and problem

**Konfusio** is a fictional large retail group. It runs **stores**, an **online shop and app**, **food-to-go** counters and a paid **membership**, and also has a **bank and insurance arm**, a **mobile network**, a **property arm** (tenants in its shopping centres) and **own-brand production**. Some large supermarket groups really are set up this way. Konfusio has **8 group-wide divisions**: Finance, Commercial, Marketing, Product, Operations, People, Risk & Compliance, Data & Analytics. Every division reports KPIs, but:

1. **Onboarding load.** New employees don't know which KPIs matter to their division, what each one measures, which table it comes from, or which dashboards use it. Someone has to explain it, every time.
2. **Cross-division miscommunication.** For example:
   - **Turnover** is booked revenue in Finance, product revenue excluding tax in Commercial, and gross completed purchases before refunds in Product.
   - **Active Users** means *transacting in the last 30 days* in Product but *any session in the last 30 days* in Marketing.
   - **ATOPU** in the Finance board pack divides *Finance* turnover by *Product's* active users, so it never matches the Product dashboard.
   - Different names often mean the same thing: *Inventory Turnover*, *Stock Turnover Rate* and *Inventory Stock Turnover* are one measure.

**The KPI Catalog** is a website that organizes these KPI definitions so people can find, understand and compare them, and so divisions can maintain them through a governed workflow. It combines:
- **Formal organization:** SKOS controlled vocabularies, faceted classification, hierarchy, synonym control and typed relationships (lineage).
- **Informal organization:** community tags (a folksonomy), shown apart from official tags, and an A–Z listing.
- **Computational organization:** ML auto-tagging (theme, business line), unit checks, and detection of synonyms and diverging definitions.
- **Social organization:** contributor → reviewer approval workflow, curator validation of ML tags, and promotion of community tags into the vocabulary.

## 2. Goals and non-goals

### Goals (mapped to the grading criteria)
| Goal | Rubric criterion |
|---|---|
| Every course deliverable and report section is covered (see [§13](#13-requirements-traceability)) | Comprehensiveness |
| Every design choice has a written rationale (sources, curation, vocabulary, ML, site structure) | Rationale |
| Formal, informal, computational and social organization all appear in the site | Various organization approaches |
| SKOS + Dublin Core, reusing the Balanced Scorecard, NAICS and the dbt Semantic Layer metric types | Application of standards |
| Approaches feed each other: ML tags point to SKOS concepts, curators validate ML tags, community tags get promoted into SKOS, search expands queries through altLabels, measure type comes from units via the vocabulary | Integration |

### Non-goals (explicitly out of scope)
- **LLM-written KPI content** from the sources. GenAI may help write code; the only GenAI-drafted seed text is the small set listed in [§3.5](#35-real-vs-synthetic-state-this-in-the-report).
- Real authentication. A **"log in as" switcher over the seed users** replaces it, and permissions are still checked for real.
- Admin management UI (users, roles, divisions). The Admin role exists and has full visibility; the management pages are only described in the report.
- *Editing* KPI relationships and dashboard links. Both are **shown read-only** from the seed data.
- Diffs between definition versions. Only the `superseded_by` chain is shown.
- Comments (stretch). Public hosting (the demo runs locally).

## 3. Collection and generation plan

### 3.1 Principles
1. **Real content, synthetic organization.** Every KPI name, definition text and formula comes from a real public source, or from a **small hand-written set of conflict cases** (plus one quality KPI, [§14](#14-open-questions) Q2) that we design and label as ours. Divisions, users, roles, owners, statuses, versions, reviews and dashboards are synthetic.
2. **One coherent company.** A source row is kept only if it plausibly belongs to Konfusio's profile ([§1](#1-overview-and-problem)). Every excluded row is recorded with a reason.
3. **Reproducible.** The generator is deterministic: fixed random seed, fixed reference date, **no LLM or API calls when it runs**. Running it twice gives byte-identical CSVs.
4. **Every curation decision is visible.** Groupings, units, divisions and exclusions live in hand-edited files that two team members review. These files are the evidence for the report's data-quality section.

### 3.2 Sources
| Source | Pinned version | What we take | Licence |
|---|---|---|---|
| Hugging Face [`kavish218/multi_domain_dataset`](https://huggingface.co/datasets/kavish218/multi_domain_dataset), `testcontext_file1.csv` | revision `c148c8c2945589fec92d91380e2f5b314ad18a91` | Term, description, domain, table, column, context columns (107 rows) | None declared |
| dbt Labs [`jaffle-sl-template`](https://github.com/dbt-labs/jaffle-sl-template): `orders.yml`, `order_items.yml`, `customers.yml` | commit `c54c8fb8bea86c0c4d3d5c588d55f8de9de57ade` | Semantic Layer metrics: names, descriptions, formulas, lineage (17 metrics); they fit Konfusio's food-to-go business | None declared |
| Hand-written conflict cases (in `scenarios.yaml`) | in repo | Turnover, Active Users, ATOPU, Gross Margin % per division (9 definitions) | Ours |

Because neither external source declares a licence, the generator **downloads them at the pinned versions** into the git-ignored folder `data/raw/` and **never commits copies**. The report cites both with their version and retrieval date (first retrieved 5 Nov 2026; `kpigen download` checks each file against a pinned SHA-256, so a later retrieval gives the same bytes).

### 3.3 What gets excluded (expected)
| Reason | Rows |
|---|---|
| Not a quantitative measure: education identifiers (*Student Identifier*, *College ID*, …) | 10 |
| Not a quantitative measure: *Accounts Payable Due Date* (a date) | 2 |
| Doesn't fit the company profile: hospital (patients, medical supplies, healthcare facility) | 6 |
| Doesn't fit the company profile: household tax (personal finance) | 2 |
| Doesn't fit the company profile: municipality infrastructure spending | 2 |
| Doesn't fit the company profile: car, electronics and pharmaceutical defect rates | 3 |
| dbt template examples, not business KPIs (*Twice Orders*, *Orders (Fill nulls with 0)*) | 2 |

**Result:** 82 HF + 15 dbt + 11 hand-written (9 conflict cases + Katerina's UC4 draft + 1 quality KPI) = **108 definitions** of 62 KPIs. (The earlier estimate counted 1 municipality row; the pinned file has 2, rows 25 and 41.) Removing the defect rates left the Category theme *quality* with no example, so we added one hand-written quality KPI, *Food Safety Incident Rate* (Operations), to fill it ([§14](#14-open-questions) Q2).

### 3.4 The generator: `kpigen`
There was no earlier generator to rework, so `kpigen` was written from scratch with GenAI help (code in `src/kpigen/`). `uv run kpigen download` fetches the pinned sources and checks their SHA-256; `uv run kpigen` generates and validates without any network or LLM call.

```
data/raw/ (downloaded, pinned)     kpigen/curation/*.csv    kpigen/scenarios.yaml
              └────────────────────────────┬──────────────────────────┘
                                        kpigen  (seed 42, reference date 2026-10-01)
                                           ▼
                         data/seed/<table>.csv  +  data/seed/excluded.csv
                                           ▼
                validate: load into SQLite with schema.sql (foreign keys + CHECKs)
                          + pytest business rules (§3.6) → seed accepted only if both pass
```

**Hand-edited inputs** (`kpigen/curation/`):

| File | One row per | Decides |
|---|---|---|
| `domain_to_division.csv` | HF domain | Division and business line (also the gold labels for ML task T2) |
| `kpis.csv` | KPI | Fixed `kpi_id`, slug, name, and a division-neutral description |
| `row_to_kpi.csv` | Source row (HF row number / dbt metric) | Fixed `definition_id`, the KPI it belongs to (every merge or split happens here), the label the division uses, **unit**, **grain** |
| `exclusions.csv` | Excluded source row | Reason (from [§3.3](#33-what-gets-excluded-expected)); copied to `data/seed/excluded.csv` |
| `relationships.csv` | Hand-curated link between two definitions | `related_to` / `subset_of` links for findings S3 (shared column names) and gross vs net product revenue. dbt lineage is derived from the YAML (ratio → numerator/denominator, derived → inputs, cumulative → `cumulative_of`, filtered simple metric → `subset_of`); ATOPU lineage is in `scenarios.yaml` |

**Who writes what.** GenAI drafted the *decisions* in these files (grouping, division, unit, grain, exclusions); George reviewed them on 11 Nov. At George's request (5 Nov) it also drafted the free text we had to supply ourselves: the 61 division-neutral KPI descriptions, the conflict-case definitions and formulas, Katerina's draft, and 35 of the 40 community-tag labels. Text still to be written can be marked `TODO(george)`: `uv run kpigen` warns about it and `uv run kpigen --strict` fails.

**`kpigen/scenarios.yaml`** (fixtures copied exactly, with fixed IDs):
- **People:**
  - Emma Papadopoulos (Observer, Finance; account created Oct 2026)
  - Katerina Okafor (Curator, Commercial)
  - Noah Garcia (Admin)
  - Dimitris Jansen (Reviewer, Commercial)
  - Anna Okafor (Contributor, Commercial)
- **Finance (UC1–UC2):** at least 5 approved Finance definitions, some with lineage, linked to a "Finance Weekly Flash Report".
- **Conflict cases (UC1–UC3, UC5; hand-written definitions):**
  - Turnover: Finance booked revenue (EUR), Commercial revenue excluding tax (USD), Product gross before refunds. Each has an invented source table and column that match its formula (UC2, UC3).
  - Active Users: Product transacting vs Marketing any session, **both approved**.
  - ATOPU: Finance and Product versions, with lineage.
  - Gross Margin %: Finance full-cost margin after supplier rebates (monthly, general ledger) vs Commercial front margin before rebates, freight and shrinkage (weekly, owned by Katerina); DEF-0309, DEF-0311.
  - Gross vs net product revenue.
- **Contributing and reviewing (UC4, UC6, UC7):**
  - A draft by Katerina under an existing KPI with a near-duplicate label.
  - 2–3 in-review items for Dimitris, one with a "changes requested" history.
  - A definition of Anna's sent back with a comment that says what to change (*Revenue*, DEF-0208), set in `pinned_definitions`: applied after the random fill, so it changes nothing else in the seed.
- **Governance (UC8):**
  - *Operating Expenses* with unit `score` (a **deliberately seeded error**, documented in the quality log).
  - One real synonym pair under two different KPIs.
  - One false friend (*Inventory Amount* vs *Investment Amount*).
  - Community-tag variants: `north-star`, `northstar`, `North Star`, `board-pack`, `profitability` (fixture labels keep exactly their fixture uses, so the promotion story of F15 stays stable).
  - One definition correctly superseded by a newer version (Finance *Capital Expenditure*, `hf:24` → `hf:40`, the same text reworded and the source table renamed). Its dashboards and community tags point at the new version ([§4.5](#45-definition-lifecycle-and-visibility)).
- **Category theme *quality*:** one approved hand-written definition, *Food Safety Incident Rate* (Operations, `%`, DEF-0308), so the theme has a member.

**Random fill (seeded)** around the fixtures:
- About 50 users with 1–2 division-scoped roles each.
- Owners and statuses for the remaining definitions.
- A review history for every definition that isn't a draft, with generic comments per decision type, not text that pretends to know the content.
- About 35 dashboards and reports, linked only to definitions of their own division.
- About 40 community tags.

**The seed contains no theme or business-line tags.** Those come only from the ML run ([§6](#6-ml-approach)).

### 3.5 Real vs synthetic (state this in the report)
| Real | Ours (designed by us) | Drafted with GenAI, reviewed by us | Synthetic (generated) |
|---|---|---|---|
| HF and dbt KPI names, texts, formulas, dbt lineage | Conflict-case design and lineage (which divisions disagree, and how); gold labels | Curation decisions (grouping, units, divisions, exclusions); KPI descriptions (`kpis.csv`); conflict-case, Katerina's draft and the quality KPI's texts and formulas; the source columns of the three Turnover definitions; the review comment on DEF-0208; community-tag labels except the five from §3.4; SKOS labels, altLabels, definitions and scope notes in `vocab/kpi-vocabulary.ttl` (the scheme structure follows §5) | Users, roles, owners, statuses, versions, reviews, dashboards, community taggings |

**For the ML evaluation:** the T1 and T2 gold labels stay hand-made, and the 11 GenAI-drafted definitions are reported separately (or left out) so the embedding model isn't scored on text written by another language model. The GenAI-drafted concept definitions are on the other side of the comparison (what each definition is matched against), not scored text; the report states that the T1 and T2 results depend on them.

### 3.6 Validation (runs after every generation)
- **`schema.sql`**: foreign keys, `CHECK` constraints on every enum, `UNIQUE` constraints.
- **pytest business rules:**
  - A definition is superseded only by one in the same division and the same KPI.
  - Nothing links to a superseded definition: dashboard links, lineage and community tags point at its successor.
  - Every owner holds a role in that definition's division.
  - Every reviewer holds the Reviewer role in that division and isn't the owner.
  - Every approved, rejected or deprecated definition has a matching review.
  - Every fixture from `scenarios.yaml` is present with its fixed ID.
  - Dashboard names are unique.
  - No theme or business-line tags exist in the seed.

### 3.7 Data quality: findings and lessons (report material)
**Findings in the real sources** (each handled by a curation file). The details, with row references, exclusions (E1–E7), seeded cases (Q1–Q5) and our own data decisions (C1–C8), are in [`data/quality_log.md`](../data/quality_log.md):

| # | Finding | Handled by |
|---|---|---|
| S1 | HF `domain` mixes **industries** (retail, telecom) with **business functions** (finance, HR, marketing), and includes sectors no single company spans (hospitals, municipalities, households) | Split into Division + Business line (`domain_to_division.csv`); company-profile rule (`exclusions.csv`) |
| S2 | Synonym label variants (up to 6 labels for inventory turnover; 3 for the quick ratio) | One KPI; each label kept as the division's label and as a SKOS altLabel (`row_to_kpi.csv`) |
| S3 | A shared column name doesn't mean the same measure (`cust_fb` = CSAT / NPS / CX rating; `op_eff`; `emp_sat`) | Separate KPIs, linked as related |
| S4 | Homonymous abbreviation `inv_amt` (inventory / investment / invoice amount) | Separate KPIs |
| S5 | No units in the HF data; column typos (`ales_rev`); short descriptions (40–115 chars) | Units and grain assigned by hand; typos fixed in the mapping; short texts are why we use pretrained embeddings |
| S6 | dbt typos ("Distict", "amonunt", "colaescing") and template-only metrics | Typos fixed in the mapping; template metrics excluded |

**Lessons from the sample catalog** (why the rules above exist):
- The sample's generator *guessed* groupings, units and divisions → those are now hand-edited mapping files.
- Its tags were generator output that would have quietly become "truth" → no theme or business-line tags in the seed; gold labels are kept separate.
- It produced supersession across different meanings (Portfolio Equity → Total Equity), review comments that didn't fit, dashboards linked across divisions and duplicate dashboard names → the pytest rules above.
- Its tag categories were muddled (functions filed as industries, duplicate `supply-chain`, `north-star` as a theme) → official tags come only from SKOS; `north-star` becomes a community tag.
- Its KPI descriptions were copied from one division's definition → `kpis.csv` holds division-neutral descriptions.

## 4. Information model

The schema is derived from the features in [§9](#9-features) and lives in **one executable file, `schema.sql`** (SQLite). The generator's output is validated against it, the app creates its database from it, and this section documents it. Only tables used by MVP features are included; stretch tables are added only if built. IDs are readable strings (`DIV-001`, `KPI-0001`, `DEF-0001`, …) that are **fixed in the hand-edited files**, so regenerating never renumbers anything.

```
divisions ─┬─< user_roles >── users            roles ─< role_permissions >─ permissions
           │                     │ owner / reviewer / tagger
           └─< definitions >─────┘
kpis ─────────< definitions ─< definition_tags >─ tags (official → SKOS concept | community)
                definitions ─< kpi_relationships >─ definitions    (lineage, typed)
                definitions ─< reviews                              (workflow history)
                definitions ─< asset_definitions >─ assets          ("used in")
                definitions ─< similarity_flags                     (ML output)
```

### 4.1 Organization and access
| Table | Columns (constraints) | In seed |
|---|---|---|
| `divisions` | `division_id` PK · `code` UNIQUE (FIN, COM, MKT, PRD, OPS, PPL, RSK, DAT) · `name` · `description` | ✅ |
| `users` | `user_id` PK · `full_name` · `email` UNIQUE · `home_division_id` FK · `job_title` · `created_at` | ✅ |
| `roles` | `role_id` PK · `code` UNIQUE ∈ {observer, contributor, curator, reviewer, admin} · `name` · `description` | ✅ |
| `permissions` | `permission_id` PK · `code` UNIQUE · `description` | ✅ |
| `role_permissions` | `role_id` FK · `permission_id` FK · PK (both) | ✅ |
| `user_roles` | `user_id` FK · `role_id` FK · `division_id` FK, NULL only for admin · UNIQUE (user, role, division) | ✅ |

**Permissions** (only those the app checks):

| Code | Scope | Observer | Contributor | Curator | Reviewer | Admin |
|---|---|:-:|:-:|:-:|:-:|:-:|
| `tag.add_community` | everywhere | ✅ | ✅ | ✅ | ✅ | ✅ |
| `definition.view_unpublished` | division | | ✅ | ✅ | ✅ | |
| `definition.view_unpublished_all` | all | | | | | ✅ |
| `definition.propose` | division | | ✅ | ✅ | | ✅ |
| `definition.edit` / `definition.deprecate` | division | | | ✅ | | ✅ |
| `definition.approve` | division | | | | ✅ | ✅ |
| `tag.manage` (validate ML tags, promote community tags) | division | | | ✅ | | ✅ |
| `governance.manage` (flags page, TTL export) | all | | | | | ✅ |

The app has one check function: *does user U hold a role with permission P in division D?* An Admin has every permission everywhere.

### 4.2 Catalog
| Table | Columns (constraints) | In seed |
|---|---|---|
| `kpis` | `kpi_id` PK · `slug` UNIQUE · `name` · `description` (division-neutral) · `created_at` | ✅ |
| `definitions` (several per KPI and division allowed, told apart by `source_table`) | `definition_id` PK · `kpi_id` FK · `division_id` FK · `display_name` (the label this division uses) · `definition_text` · `metric_type` ∈ {base, simple, ratio, derived, cumulative} · `formula` NULL · `unit` ∈ {EUR, USD, %, ratio, times, count, score} · `grain` ∈ {daily, weekly, monthly, quarterly} · `source_table` NULL · `source_column` NULL · `related_columns` NULL · `owner_user_id` FK · `status` ∈ {draft, in_review, approved, rejected, deprecated} · `version` ≥ 1 · `superseded_by_id` FK NULL · `created_at` · `updated_at` · `origin` ∈ {huggingface, dbt, handwritten, app} · `origin_ref` | ✅ |
| `kpi_relationships` | `relationship_id` PK · `from_definition_id` FK · `to_definition_id` FK · `relationship_type` ∈ {composed_of, subset_of, cumulative_of, related_to} · `role` ∈ {numerator, denominator, input} NULL · `alias` NULL · `offset_window` NULL · `origin` | ✅ |
| `reviews` | `review_id` PK · `definition_id` FK · `reviewer_user_id` FK · `decision` ∈ {approved, rejected, changes_requested} · `comment` · `reviewed_at` | ✅ |
| `assets` | `asset_id` PK · `asset_type` ∈ {dashboard, report} · `name` UNIQUE · `description` · `tool` · `url` · `division_id` FK · `owner_user_id` FK · `created_at` | ✅ |
| `asset_definitions` | `asset_id` FK · `definition_id` FK · PK (both) | ✅ |

**Looked up, not stored:** each definition's **measure type** comes from its `unit` through the SKOS Measure Type notations ([§5](#5-controlled-vocabulary-skos)). `vocab/skos.measure_types()` reads the mapping from the vocabulary, and the Measure Type facet, the unit check (T3) and the editor look the unit up in it. There is no measure-type column or table (decided 15 Nov, V3): it is the smallest change, and the vocabulary stays the only place that mapping is written down. The cost is that the facet maps units in Python instead of joining in SQL.

### 4.3 Tags (official and community)
| Table | Columns (constraints) | In seed |
|---|---|---|
| `tags` | `tag_id` PK · `kind` ∈ {official, community} · `label` · `facet` ∈ {category, business_line}, required for official, NULL for community · `concept_uri`, required for official, NULL for community · `created_by` FK NULL · `created_at` · UNIQUE (kind, label) | Community tags only; official tags are generated from the SKOS file at load: one per Category concept (perspectives and themes) and Business line concept, with the stable ID `TAG-<concept local name>` (e.g. `TAG-Revenue`) |
| `definition_tags` | `definition_id` FK · `tag_id` FK · `source` ∈ {ml, curator, user} · `confidence` (ML only) · `status` ∈ {auto, accepted, rejected}, NULL for community tags · `tagged_by` FK NULL (NULL for ML) · `tagged_at` · PK (definition, tag) | Community taggings only |

- **Official tags** are SKOS concepts. They come from ML (`status = auto` until checked) or from curators (`accepted`). A curator accepting or rejecting a tag changes its status; rejected tags are hidden.
- **Community tags** are free text added by any user. Promoting one makes it an altLabel of an existing concept, or a new concept: the community tagging is repointed to the official tag and the SKOS export gains the label.

### 4.4 ML output
| Table | Columns (constraints) | In seed |
|---|---|---|
| `similarity_flags` | `flag_id` PK · `type` ∈ {possible_synonym, definitions_diverge, unit_mismatch} · `a_definition_id` FK · `b_definition_id` FK NULL (NULL for unit checks) · `score` · `status` ∈ {open, merged, related, dismissed, fixed} · `resolved_by` FK NULL · `resolved_at` NULL · `resolution_comment` NULL (the Admin's optional note when resolving, W17) | — (produced by ML) |

Embeddings are stored in a `.npy` file next to the database, not in a table.

### 4.5 Definition lifecycle and visibility
```
draft ──submit──► in_review ──approve──► approved ──supersede──► deprecated (superseded_by_id)
  ▲                  │ └──reject──► rejected
  └─changes_requested┘
```
- **Who does what:** Contributors and Curators create and submit drafts; Reviewers decide; Curators edit approved definitions and deprecate them. A Reviewer cannot edit (separation of duties).
- **When a definition is superseded:** every link to it moves to the new version: dashboard links (`asset_definitions`), lineage (`kpi_relationships`, both ends) and community tags. The old version keeps its review history and `superseded_by_id`, so the version chain still shows it, and the ML batch doesn't tag or flag it ([§6](#6-ml-approach)). Reason: a deprecated definition must not keep feeding dashboards or other definitions. In the seed, `kpigen` moves generated links automatically, and hand-made links in the curation files and `scenarios.yaml` must already name the newest version (the input check rejects them otherwise).
- **Who sees what:** `approved` and `deprecated` definitions are readable by **everyone**. `draft`, `in_review` and `rejected` ones are readable by their owner, by users with `definition.view_unpublished` in that division, and by Admins.

### 4.6 Changes made in the app
| Table | Columns (constraints) | In seed |
|---|---|---|
| `definition_edits` | `edit_id` PK · `definition_id` FK · `edited_by` FK users · `edited_at` · `changed_fields` (JSON list of {field, old, new}) | — (written when an Admin edits a published definition in place, W11) |
| `vocab_concepts` | `concept_uri` PK · `scheme_uri` · `broader_uri` NULL · `pref_label` · `definition` · `created_by` FK users · `created_at` | — (concepts added in Vocabulary Management, W21) |
| `vocab_label_edits` | `edit_id` PK · `concept_uri` · `kind` ∈ {pref_label, alt_label, definition, broader, related} · `action` ∈ {set, add, remove} (set for pref_label/definition/broader, add/remove for alt_label/related) · `value` · `edited_by` FK users · `edited_at` | — (every change to any concept, W21) |

**Annotated dataset deliverable:** `data/annotated/` has the same CSV layout as `data/seed/`, after ML tagging and curation (official tags with source, confidence and status; similarity flags). It also contains a flat `definitions_annotated.csv` (one row per definition with KPI, division, measure type, theme and business line, each with label, URI, confidence and source). Deprecated definitions have empty theme and business-line fields, because ML skips them ([§6](#6-ml-approach)).

## 5. Controlled vocabulary (SKOS)

**Format:** SKOS in Turtle, `vocab/kpi-vocabulary.ttl`, namespace `https://example.org/kpi-catalog/vocab/` (prefix `kv:`).
**Reused standards and vocabularies:**
- SKOS (W3C)
- Dublin Core Terms (`dct:source`, `dct:subject`, `dct:created`, `dct:modified`, `dct:creator`)
- Balanced Scorecard perspectives (Kaplan & Norton, 1992)
- NAICS 2022 (business lines)
- dbt Semantic Layer metric types (`simple`, `ratio`, `derived`, `cumulative`)
- QUDT, optional, for units

Related work to cite: KPIOnto (Diamantini, Potena & Storti).

| Scheme | Origin | Contents (draft v0) | Used for |
|---|---|---|---|
| **Category** | Hand-authored; top level = Balanced Scorecard, narrower concepts = themes; each theme has exactly one perspective | **Financial** → Revenue · Cost · Balance Sheet · Tax · Risk<br>**Customer** → Customer Relationship · Engagement<br>**Internal Process** → Supply Chain · Quality · Efficiency<br>**Learning & Growth** → Workforce<br>Profit and order counts are filed under Revenue until the community tag `profitability` is promoted (F15). The theme *customer* is labelled *Customer Relationship* so it doesn't share a label with its perspective. | ML target (T1); official tags; facet |
| **Business line** | Hand-authored from Konfusio's profile | Stores · Online · Food-to-go · Membership · Banking · Insurance · Mobile · Property · Own-brand production · **Group-wide**. Each links to NAICS 2022 with `skos:closeMatch` and a typed `skos:notation` (`kv:NAICS2022`). Codes checked against the Census Bureau's NAICS 2022 code list, concordance and manual (V2, 12 Nov): Stores 445110, Food-to-go 722513, Banking 522110, Insurance 524126 (Konfusio underwrites), Mobile 517121 (MVNO), Property 531120, Own-brand production 311, Group-wide 551114. Online only has a `skos:broadMatch` to 445110 (NAICS 2022 classifies retailers by merchandise line, not by selling online) and Membership has no match | ML target (T2); official tags; facet |
| **Division** | Generated from `divisions` (`vocab/glossary.py`, V4) | The 8 divisions, `kv:<Name>Division` (e.g. `kv:RiskComplianceDivision`), `skos:definition` = the division's description, typed `skos:notation` = division code (`kv:DivisionCode`) | Facet |
| **Measure Type** | Hand-authored | Monetary Amount (`EUR`, `USD`) · Percentage / Rate (`%`) · Ratio (`ratio`, `times`) · Count (`count`) · Score / Index (`score`); units listed as typed `skos:notation`s (`kv:UnitCode`), one concept per unit | Derived facet; ML unit check (T3) |
| **Metric Type** | Reused from the dbt Semantic Layer | simple · ratio · derived · cumulative, + *base* (no formula recorded); the `metric_type` values as typed `skos:notation`s (`kv:MetricTypeCode`) | Facet; explains formulas |
| **KPI Glossary** | Generated from the database (`vocab/glossary.py`, V4) | One `skos:Concept` per KPI, `kpi:<slug>`: `prefLabel` = KPI name, `altLabel` = every other `display_name` (+ promoted community tags, W16), `skos:definition` = the division-neutral KPI description, `dct:subject` → the Category / Business line concepts of its official tags (rejected ones left out). Lineage between KPIs as `kv:composedOf`, `kv:subsetOf`, `kv:cumulativeOf`, each declared `rdfs:subPropertyOf skos:related` in the seed TTL; `related_to` → `skos:related`, written both ways. **Only non-draft definitions count** (approved, deprecated, in review, rejected): a label is a name in use, not the definition's content, so in-review and rejected names are synonyms too, while drafts stay private until submitted (16 Nov). A KPI with only drafts has no concept yet (3 of 62) | Search expansion (`label_index()`), vocabulary browser, export |

```turtle
@prefix skos: <http://www.w3.org/2004/02/skos/core#> .
@prefix dct:  <http://purl.org/dc/terms/> .
@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .
@prefix kv:   <https://example.org/kpi-catalog/vocab/> .
@prefix kpi:  <https://example.org/kpi-catalog/kpi/> .

kv:composedOf rdfs:subPropertyOf skos:related ;
    rdfs:label "composed of"@en .

kv:FinancialPerspective a skos:Concept ;
    skos:inScheme kv:CategoryScheme ; skos:topConceptOf kv:CategoryScheme ;
    skos:prefLabel "Financial"@en ;
    dct:source "Kaplan & Norton (1992), The Balanced Scorecard" ;
    skos:narrower kv:Revenue .

kv:Revenue a skos:Concept ;
    skos:inScheme kv:CategoryScheme ;
    skos:prefLabel "Revenue"@en ;
    skos:altLabel "Turnover"@en, "Sales"@en ;
    skos:definition "Measures of income earned from selling goods or services."@en ;
    skos:broader kv:FinancialPerspective .

kpi:inventory-turnover a skos:Concept ;
    skos:inScheme kv:KpiGlossary ;
    skos:prefLabel "Inventory Turnover"@en ;
    skos:altLabel "Inventory Turnover Ratio"@en, "Inventory Turnover Rate"@en,
                  "Inventory Stock Turnover"@en, "Stock Turnover Rate"@en, "Product Turnover Ratio"@en ;
    dct:subject kv:SupplyChain .

kpi:atopu a skos:Concept ;
    skos:inScheme kv:KpiGlossary ;
    skos:prefLabel "Average Turnover per Active User"@en ;
    skos:altLabel "ATOPU"@en ;
    kv:composedOf kpi:turnover, kpi:active-users .
```

**Lifecycle:** the hand-authored schemes are a seed TTL (`vocab/kpi-vocabulary.ttl`, checked by `tests/test_vocabulary.py`: every concept has one prefLabel, one definition and one scheme, hierarchies are written in both directions, no undeclared `kv:` terms, and every `unit`, `metric_type` and curated business line maps to a concept); the Division and KPI Glossary schemes are generated from the database (`vocab/glossary.py`: `combined(con)` is the whole vocabulary, `label_index(g)` maps every pref- and altLabel to its concepts for search expansion; checked by `tests/test_glossary.py`). Official tags are created from the Category and Business line concepts when the database is loaded. Runtime changes are written to SQLite, never to the TTL: concepts added in Vocabulary Management go to `vocab_concepts`, and every change to a label, synonym, definition, broader term or related link to `vocab_label_edits` (§4.6); promotions and merges (W16) will do the same. `skos.effective_vocab(con)` is the vocabulary everyone uses (browser, tag pickers, search expansion, official tags, ML batch): the TTL, parsed once, plus the app concepts, plus the edits applied in order. Only the gold set and the ML evaluation read the TTL itself, because their labels are fixed to it. A new Category or Business line concept gets an official tag at once, and a renamed one's tag label follows. An **Export** action (V6) regenerates `vocab/kpi-vocabulary.export.ttl` with rdflib; until then a rebuilt database (`kpi-catalog build`) starts from the TTL again. Validation: rdflib parses the file without errors, and Skosify 2.3.0 finds no problem in the whole vocabulary, hand-authored and generated schemes together (V5, 1 Dec: no errors, one explained warning, nothing repaired; `reports/vocab_validation.md`). `tests/test_skosify.py` repeats the check and treats every unexplained warning as a failure, because Skosify reports SKOS violations only as warnings. Every scheme carries its title as `dct:title` and as `rdfs:label`, which is the one Skosify reads. SKOS Play visualizations of KPI Category and KPI Glossary for the report are in `reports/figures/`.

### What SKOS can't express (report material + stretch goal)

**In short:** SKOS can say "Turnover is a KPI, also called Revenue, in the Financial category". It can't say "*this* definition of Turnover belongs to Finance" or "Finance's ATOPU is built from Finance's turnover". Those details live in the database instead.

**Why.** SKOS works with *concepts* (ideas such as "Turnover") and their names. Our catalog has a layer below that: each KPI has several *definitions*, one per division, each with its own text, formula and owner. SKOS has no place for that layer, which causes two problems:

1. **It can't tie a definition to a division.** We could put all three Turnover texts on the Turnover concept, but nothing would say which one is Finance's, Commercial's or Product's.
2. **It can't show what a specific definition is built from.** Take ATOPU (average turnover per active user):

   | | Divides … | … by |
   |---|---|---|
   | ATOPU, Product version | Product's turnover | Product's active users |
   | ATOPU, Finance version | **Finance's** turnover | **Product's** active users |

   In SKOS we can only write "ATOPU is made of Turnover and Active Users". That is true of both versions, so it hides the reason the Finance board pack and the Product dashboard never match. Even that link loses its direction for a plain SKOS reader: `kv:composedOf` is a kind of `skos:related`, which is symmetric (seen in the Skosify run, V5).

**What we do.** Each tool does what it's good at:
- The **database** holds the details: which division owns each definition, and which definitions feed which (including numerator and denominator). The KPI page and its lineage panel read from it.
- **SKOS** holds the vocabulary: names, synonyms, categories, business lines and links between KPIs. It drives the facets, search and the vocabulary browser.

**Stretch S1 (OWL).** OWL is a richer W3C standard that can treat each definition as an item in its own right, with properties such as "owned by Finance" or "numerator: Finance turnover". A small schema (`KPI`, `Definition`, `Division`, `hasDefinition`, `ownedBy`, `hasNumerator` / `hasDenominator`) would let us ask "which definitions use another division's numbers?", which would catch the ATOPU problem automatically. Go/no-go decision on 12 Dec.

**For the report:** write this up even if we skip OWL. Showing where the chosen standard stops, with the ATOPU example, counts toward "application of standards" and "reflection on challenges".

## 6. ML approach

The seed has **no** theme or business-line tags, so ML is their only automatic source. Curators then check them.

| Task | Predicts | Input | Gold labels for evaluation (`data/gold/`) |
|---|---|---|---|
| **T1 Theme** | 1–2 Category themes (perspective derived via `skos:broader`) | `display_name + definition_text` (+ formula, when present) | 40 definitions labelled by hand by one team member, George (details under **Gold set** below) |
| **T2 Business line** | 1 Business line concept | same | The original HF `domain`, mapped through `domain_to_division.csv` (all non-deprecated HF definitions; not evaluated on dbt and hand-written ones) |
| **T3 Unit check** | Measure Type, predicted from the units of the definition's 5 most similar other definitions (method below) | same | Compared with the measure type looked up from `unit`; a disagreement creates a `unit_mismatch` flag (the seeded *Operating Expenses* error must be caught) |

**Method (embedding similarity, no training):**
1. Encode each definition with `sentence-transformers/all-MiniLM-L6-v2` (small and CPU-friendly).
2. Encode each concept as `prefLabel + altLabels + skos:definition`.
3. Compute cosine similarity. T1 keeps the best theme plus a second one if it scores at least `τ_min`; T2 keeps the best business line. The best concept is always kept, however low its score, so every definition gets a theme and a business line; low scores come first in the curator's queue.
4. Write `definition_tags` rows with `source = ml`, the `confidence`, and `status = auto`. They show up straight away as official tags with an **"auto"** marker. The curator's validation queue lists them lowest confidence first.

Embeddings for the seed data are **computed offline once** (`instance/embeddings.npy`, with the definition IDs in `embeddings.ids.txt`); the web app only encodes new submissions. A rerun replaces the `auto` tags and keeps every tag a curator has accepted or rejected. The batch ends by rebuilding the search index, so keyword search (F3) matches the ML tags' labels too ([§11](#11-architecture-and-repo-layout)).

**First run (M2, 15 Nov, untuned, `τ_min` = 0.45):** the top theme matches the T1 gold label for 34 of 40 definitions, but 21 of 107 definitions get a second theme, against 5 of 40 in the gold set, so `τ_min` is too low. T2 matches 39 of 81, no better than always guessing Group-wide (38 of 81): the HF texts rarely name a business line, and Membership's concept text attracts customer-related definitions. Details in `reports/m2_spot_check.md`; M5 tunes and evaluates.

**T3 unit check (decided 15 Nov, task M4):** the 5 most similar other definitions vote on a definition's measure type with their own (looked up from their units), weighted by cosine similarity. If at least 80% of the vote disagrees with the definition's own unit, it gets an open `unit_mismatch` flag, scored with that share. Comparing the text with the Measure Type concepts, as first planned, was rejected: MiniLM captures what a text is about, not what kind of number it gives, so 33 of 107 definitions disagreed, 23 of them money amounts read as counts, and *Operating Expenses* came only third. The neighbour vote uses the catalog's own units as examples, so it catches a unit that is odd *for its topic*. First run: 4 flags. *Operating Expenses* is unanimous (100%), and the other three are reviewed false positives, all percentages among same-topic amounts or ratios (`data/quality_log.md` C10). Limitation: it can't catch a wrong unit shared by most definitions on the same topic, such as every variant of one KPI. A rerun replaces open flags and keeps resolved ones.

**Scope (decided 11 Nov, [§14 Q8](#14-open-questions)):** the batch tasks (T1, T2, T3 and the similarity flags) skip definitions with `status = deprecated`; in the seed that is only DEF-0025, *Capital Expenditure* v1, superseded by DEF-0041. Drafts, in-review and rejected definitions are tagged like approved ones. Deprecated definitions are also left out of the gold set and the evaluation. Reasons: [§4.5](#45-definition-lifecycle-and-visibility) already moves every other live link off a superseded definition; its auto tags and flags would sit in the curator queues for a definition nobody should fix; and its text is nearly the same as its successor's, so it would count twice in the evaluation. Cost: it drops out of the Category and Business line facets and is reached through its successor's version chain. If superseding in the app is built (Q7, task W20), the same rule applies to the old version.

**Gold set (task M3, `data/gold/`):** the pool is the 96 definitions with real source text that the batch tags (82 HF + 15 dbt, minus the deprecated DEF-0025), from 57 KPIs. The T1 sample is 40 of those KPIs drawn at random (seed 42), one definition each, so the five near-identical variants of a KPI such as Inventory Turnover can't count five times. Because every dbt metric is its own KPI, dbt is over-represented in the sample (11 of 40, against 15 of 96 in the pool); the report says so. **One annotator** (George, decided 15 Nov) labels the sample by hand; a second annotator was dropped to save team time, so there is no inter-annotator agreement and the report names this as a limitation of the T1 results. The annotator sees exactly the tagger's input (`display_name`, `definition_text`, `formula`) and chooses `theme_1` (required) and `theme_2` (optional) from the vocabulary's themes, guided by the scope notes. The T2 gold set is generated: all 81 eligible HF definitions with the business line of their `domain`. `uv run python -m kpi_catalog.ml.gold prepare` writes the sample, the blank sheet and the T2 set; `finalize` checks the sheet and writes `t1_gold.csv`.

**Evaluation (for the report):**
- **Metrics:** accuracy and macro-F1 per task. T1 at both theme and perspective level.
- **Baselines:** majority class, and keyword rules (e.g. "revenue|sales" → revenue).
- Use the gold set to tune `τ_min`.
- **Results (M5, 15 Nov; generated in `reports/ml_eval.md` by `uv run python -m kpi_catalog.ml.evaluate`):** T1 top theme 85.0% accuracy, macro-F1 0.707, against keyword rules (57.5%, 0.278) and the majority class (37.5%, 0.078). At perspective level the majority class already reaches 82.5%, because 33 of the 40 gold themes are Financial, so that level says little. T2 reaches 48.1% accuracy, close to the majority class (46.9%) and below keyword rules (56.8%), but has the best macro-F1 (0.506, against 0.380 and 0.071): it gets the smaller business lines right more often and misses Stores most (12 of 16 read as Group-wide). A "Group-wide below a score" fallback was measured (54.3%, 0.513, tuned on the same data) and **not adopted**: the gain is small and optimistic. The keyword baseline is built from the vocabulary's prefLabels and altLabels, so no rule was written after seeing the gold labels.
- **`τ_min` = 0.54 (tuned 15 Nov):** second themes never improved the match with the gold theme sets (micro-F1 0.737 at 0.45, 0.800 once no second themes are added), so `τ_min` is the lowest value with the best F1. In effect a second theme is now rare: 1 of 107 definitions. Tuned on 40 definitions, so the numbers are optimistic.

**Runtime reuse of the same model:**
- **Submit suggestions (M8, 1 Dec):** while a contributor or curator writes a definition, the form suggests a theme and a business line (chosen exactly as the batch chooses them), shows the measure type derived from the chosen unit, and lists the closest existing definitions under "A similar KPI may already exist". The "Check suggestions" button re-renders the form with suggestions and saves nothing; opening a form that has text shows them too. A suggested tag becomes one only when the author ticks it. The editor calls one function, `ml/suggest.py: suggest_for_definition(form)`, with the whole form; it returns `{tags, measure_type, similar, unavailable}`. It encodes the same fields the batch encodes for seed definitions (display name, definition text, formula), so new and seed definitions are compared like for like. The model loads on first use (about 3 seconds); without embeddings or a model the editor works without suggestions.
  - **Similar definitions:** the top 5 with similarity ≥ 0.50 (`TAU_SIMILAR`), approved or in review, and only those the user may see ([§4.5](#45-definition-lifecycle-and-visibility)); the definition being edited is left out. It is a ranked list to check, not a verdict: treating each of the 107 embedded definitions as new, the closest one belongs to the same KPI for 62 of the 63 that have such a sibling, but 41 of the 44 without one also have a definition of another KPI above 0.50, so no cutoff tells a duplicate from a neighbour (at 0.74 it is still 11 of 44, and 10 of 63 siblings are lost). Katerina's draft scores at most 0.601, so M7's `τ_high` would have missed it.
  - **Limitation:** definitions written or edited in the app are compared only after the ML batch is run again.
- **Similarity flags:**
  - Both look at **approved** definitions only. A flag shows as a warning on the KPI page, so it must not reveal an unpublished definition ([§4.5](#45-definition-lifecycle-and-visibility)); new submissions get their own warning (M8).
  - `possible_synonym`: definitions under **different** KPIs with similarity ≥ `τ_high`. One flag per pair of KPIs (the most similar pair). Pairs linked by lineage are skipped; `related_to` pairs aren't. The Admin can merge (altLabel), relate, or dismiss.
  - `definitions_diverge`: definitions of the **same** KPI in different divisions with similarity < `τ_low`, **or** whose stated formulas differ (George, 1 Dec). One flag per KPI and pair of divisions (the least similar pair that qualifies). This shows as a warning on the KPI page.
  - A rerun replaces the open flags and keeps the resolved ones; a pair of KPIs (or a KPI and pair of divisions) the Admin has resolved isn't raised again.
  - Expected hits from the scenarios: Turnover, Active Users, ATOPU, Gross Margin %, gross vs net product revenue, the seeded synonym pair. The false friend should *not* be flagged.
- **Results (M7, 1 Dec, `τ_high` = `τ_low` = 0.74):** 11 synonym and 11 divergence flags, with every expected hit. Seeded synonym pair 0.754, gross vs net 0.742; the false friend peaks at 0.573. Most synonym flags sit in one cluster of revenue KPIs. Similarity alone couldn't find the divergences: ATOPU (0.838) and Active Users (0.866) differ in one detail and read as alike as harmless rewordings, and a `τ_low` of 0.87 would flag 16 of the 18 comparable cases. Similarity finds 8 of the 11, among them real conflicts nobody seeded (*Capital Expenditure*: telecom towers vs factory machinery; *Interest Income*: loans vs leasing network bandwidth); the formula rule adds 3. **Limits for the report:** the formula rule is a rule, not ML, and in the seed only our hand-written conflict cases have formulas on both sides, so it can't be evaluated here; both thresholds were chosen on the seeded cases, and the margins around `τ_high` are thin (the next pair, Net Income vs Total Revenue, scores 0.731).

**How ML improves the organization (report argument):**
- It applies the controlled vocabulary to every definition, including each new submission, without hand-tagging, and that makes the Category and Business line facets possible.
- It catches data-quality errors (wrong units).
- It surfaces synonyms and conflicts that string matching misses, while avoiding string matching's false matches (*Inventory Amount* vs *Investment Amount*).

**Risk (resolved 6 Nov):** `torch` 2.15.0 and `sentence-transformers` 6.2.0 install on Python 3.14 with `uv add`, and `all-MiniLM-L6-v2` encodes on CPU (384-dimensional embeddings), so the project stays on 3.14.

## 7. Personas

> Each persona is a **fixed seed user** from `scenarios.yaml` that the demo can "log in as". The switcher offers **exactly these three personas and Anna Okafor**, the user of UC6 (`auth.PERSONA_USER_IDS`); every other seed user stays an owner or reviewer in the data but can't be chosen. Pronouns are they/them throughout.

### P1: Emma Papadopoulos, Business Analyst, Finance (USR-005, **Observer** in Finance)
- **Context:** joined in October 2026. Builds the weekly finance flash report and is comfortable with spreadsheets and SQL.
- **Goals:** learn which KPIs Finance owns, what each one means, which table it comes from and which dashboards use it, without interrupting colleagues all the time.
- **Frustrations:** the board pack's ATOPU doesn't match the Product dashboard; "turnover" in Commercial's numbers isn't Finance's turnover; column names such as `inv_turn` are cryptic.
- **Uses:** UC1, UC2, UC3, UC5 (and UC9 if adopted).

### P2: Katerina Okafor, Commercial Analytics Lead (USR-007, **Curator** in Commercial)
- **Context:** curates Commercial's definitions (e.g. Sales Revenue, Revenue, Gross Margin %, the inventory-turnover variants), personally owns several of them, and presents them to leadership.
- **Goals:** publish the division's definitions once and stop re-explaining them; keep them tagged and linked to the dashboards that use them; make sure other divisions read *Revenue* the way Commercial means it (excluding tax).
- **Frustrations:** definitions live in slide decks and dbt YAML; Finance and Product use the same words for different numbers; there is no record of who approved what.
- **Uses:** UC4 (UC7: see [§14](#14-open-questions) Q9).

### P3: Noah Garcia, Data Governance Lead (USR-053, **Admin**)
- **Context:** responsible for consistent reporting terminology across all 8 divisions.
- **Goals:** a single consistent catalog; a tidy controlled vocabulary; ML tags that can be trusted; conflicts and duplicates caught early; nothing published without review.
- **Frustrations:** every division invents new names for the same metric; community tags multiply (`north-star`, `northstar`, `North Star`); unit errors slip into reports.
- **Uses:** UC8.

**Supporting seed users (no persona write-up; only Anna is in the switcher):** Dimitris Jansen (USR-008, Commercial Controller, **Reviewer**) is Commercial's reviewer in the seed's review history; Anna Okafor (USR-009, BI Developer, **Contributor** in Commercial) owns proposed definitions and is the user of UC6 (1 Dec). The tests set them as the session user directly, so the Contributor and Reviewer columns of the [§10](#10-site-map-and-permissions) capability table are still covered. In the demo, Noah (Admin) does the reviewing (UC7 gives it to a Curator: [§14](#14-open-questions) Q9).

## 8. Use cases

The nine use cases are Ioanna's user journeys; the steps are in [`user-journeys.md`](user-journeys.md), which is the reference for them. Points still to settle are in [§14](#14-open-questions) Q9.

| ID | Persona | Goal | Pages |
|---|---|---|---|
| **UC1 Explore KPI Concepts** | P1 (Observer) | Understand *Turnover* and its departmental definitions | `/`, `/kpis`, `/kpis/<slug>` |
| **UC2 View KPI Definition Details** | P1 (Observer) | Understand how *Turnover* is defined and calculated in Finance | `/kpis/<slug>`, `/definitions/<id>` |
| **UC3 Compare KPI Definitions** | P1 (Observer) | Identify differences between *Turnover* definitions across divisions | `/`, `/kpis/<slug>`, `/kpis/<slug>/compare` |
| **UC4 Create and Submit KPI Definition** | P2 (Curator) | Complete and submit Commercial's *Stock Turn Ratio* definition for approval | `/definitions/new` |
| **UC5 Search for a KPI** | P1 (Observer) | Quickly find a relevant KPI (*ATOPU*) using search | `/`, `/kpis?q=`, `/kpis/<slug>` |
| **UC6 View My Definitions** | Anna Okafor (USR-009, Contributor, Commercial) | Track and manage their submitted KPI definitions | `/my-definitions` |
| **UC7 Review & Curation** | Curator, Commercial | Ensure accurate KPI definitions and validate ML-generated tags within Commercial | `/curate/tags` |
| **UC8 Govern KPI Catalogue** | P3 (Admin) | Oversee KPI governance, access permissions, and data consistency | `/governance/flags` |
| **UC9 Save KPIs and Comparisons** | P1 (Observer) | Save KPI concepts, definitions and comparisons for future reference. **Not in scope yet** ([§14](#14-open-questions) Q9) | `/kpis/<slug>` |

**Success criteria (for the demo):** each use case runs end to end in the local site with the scenario data, and each step is visible in a screenshot for the report.

## 9. Features

**Priority:** MVP = required for the final deliverable · Stretch = only if time allows · Out = cut.

| ID | Feature | Priority | Use case | Course requirement | Owner |
|---|---|---|---|---|---|
| F0 | **Seed generation**: `kpigen`, curation files, `scenarios.yaml`, `schema.sql`, validation ([§3](#3-collection-and-generation-plan)) | MVP | all | dataset, data quality | A |
| F1 | Navbar + **"log in as" switcher** (Emma, Anna, Katerina, Noah); menus follow the user's permissions; permissions checked through `user_roles` × `role_permissions` | MVP | all | website, interactions | B |
| F2 | **Browse with facets** from official tags and fields: Division, Category (2-level), Business line, Measure Type, Metric Type, Grain, Status; a **separate "Community tags" filter**; A–Z index | MVP | UC1 | formal + informal org | B |
| F3 | **Keyword search** (SQLite FTS5 over KPI names, labels, definition text, official and community tags) with **query expansion through SKOS altLabels** (index: FTS5 table `definitions_fts`, one row per definition, Porter stemming; built by the loader and rebuilt when tags change; visibility applied at query time); each result shows why it matched (e.g. "matched community tag #board-pack") | MVP | UC3, UC5 | vocabulary integration | B + A |
| F4 | **KPI page**: every visible definition, grouped by division (label, text, formula, unit/currency, grain, source table/column, owner, status). **Official tags** as solid chips grouped by facet, linked to concept pages, ML ones marked **"auto"** with the confidence on hover. **Community tags** in a separate row ("unofficial, not reviewed") as outlined `#tag` chips with a count | MVP | UC1, UC2 | formal vs informal, made visible | B |
| F5 | **Divergence panel**: "definitions diverge" warnings + "similar KPIs" | MVP | — | ML | B + A |
| F6 | **Lineage panel** (read-only `kpi_relationships`: numerator/denominator/input, subset, cumulative) | MVP | UC2 | formal org (relationships) | B |
| F7 | **"Used in" panel** (read-only dashboards) + **version chain** (`superseded_by`) + **review history** | MVP | — | website | B |
| F8 | **Vocabulary browser**: schemes → concept pages (definition, broader/narrower/related, synonyms, notations and NAICS links, tagged definitions), a concept tree and search over labels, synonyms and definitions | MVP | — | formal org, standards | B |
| F9 | **Batch ML**: T1 theme + T2 business-line tagging, T3 unit check, similarity flags; evaluation script | MVP | — | ML | A |
| F10 | **Definition editor + submit** (draft → in_review) with ML suggestions and a similar-KPI warning | MVP | UC4 | ML integration, contributor role | B + A |
| F11 | **My definitions** (own drafts, in-review, rejected, with review comments) | MVP | UC6 | contributor role | B |
| F12 | **Review queue** (approve / reject / request changes + comment; bulk approve) for Reviewers in their division and the Admin in all; nobody reviews their own definition | MVP | UC7 | reviewer role, governance | B |
| F13 | **ML tag validation queue** ("auto" tags, lowest confidence first; accept / change / reject) for Curators (own division) and Admin (all) | MVP | UC7 | ML + human in the loop | B |
| F14 | **Community tags**: any user adds free tags to a definition; tag cloud on browse | MVP | — | informal org | B |
| F15 | **Community-tag promotion** to an altLabel or new concept, merging variants; **Export TTL** | MVP | — | informal ↔ formal integration | B + A |
| F16 | **Governance flags page** (possible synonyms, diverging definitions, unit mismatches; merge / relate / dismiss / fixed) | MVP | UC8 | ML | B + A |
| F17 | **Downloads**: SKOS TTL, annotated dataset | MVP | — | deliverables | A |
| F19 | **Vocabulary management**: Curators and the Admin edit Category and Business line concepts (preferred label, broader term, synonyms, definition), add new ones, remove unused ones, and keep synonyms and related links; changes are stored in SQLite on top of the TTL. Reason: Katerina maintains the vocabulary her division tags with, so it can't stay a file only George edits | MVP | — | formal org, controlled vocabulary maintenance | B |
| F18 | **About page**: problem, personas, use cases, method, site map | MVP | — | report ↔ website | W + B |
| S1 | Small OWL schema for KPI / Definition / Division / lineage | Stretch | — | standards | A |
| S2 | Semantic search using the stored embeddings | Stretch | UC5 | ML | A |
| S3 | Comments on definitions (adds a `comments` table) | Stretch | UC3 | social org | B |
| S4 | Dashboard page listing all definitions it uses | Stretch | — | website | B |
| S5 | ~~Inter-annotator agreement (Cohen's κ) on the gold set~~ dropped 15 Nov: the gold set has one annotator | Stretch | — | data quality | A + W |
| — | Admin management UI · editing relationships/dashboard links · version diffs · real auth · hosting · LLM-written content | Out | — | — | — |

## 10. Site map and permissions

```
/                          Home: search, "KPIs of <your divisions>", facet entry points ("Browse by Category" tiles), "Recently Viewed", log-in-as switcher
├── /kpis                  Browse & search (?q=): facets with counts, community-tag filter, A–Z; one row per visible definition, "why it matched"; tag cloud with W14
│   └── /kpis/<slug>       KPI page (tabs: overview, definitions, dependencies, related KPIs): definitions by division, divergence, lineage, tags
│       └── /kpis/<slug>/compare  Compare definitions side by side (?d=… picks them; differing rows highlighted)
├── /definitions/<id>      Definition page (tabs: overview, definition, dependencies, usage, history): every field, lineage, used-in, review history, versions
├── /definitions/new       [definition.propose] Create a definition (or a new KPI concept); save a draft or submit for review
├── /definitions/<id>/edit [draft: owner, definition.propose in the division, Admin · in_review/approved: Admin only] Edit KPI Definition: tags, Change Summary; drafts saved or submitted, published ones saved in place and audited
├── /my-definitions        [definition.propose] Own definitions by status (All / Draft / Pending Review / Approved / Rejected) + review comments
├── /review                [definition.approve] Review queue for the reviewer's divisions (Admin: all); bulk approve (POST /review/decide)
│   └── /review/<id>       [definition.approve in its division] Review Definition Detail: approve / request changes / reject (POST)
├── /vocabulary            Concept schemes and tree; search (?q=) over labels, synonyms, definitions
│   ├── /vocabulary/manage [tag.manage in any division] Vocabulary Management: categories, relationships, synonyms, details; POST actions under /vocabulary/manage/
│   └── /vocabulary/<id>   Concept (or scheme) page: broader/narrower/related, synonyms, notations, tagged definitions
├── /curate/tags           [tag.manage] "Auto" tag validation (own division; Admin sees all); side panel ?id=; POST /curate/tags/accept, /curate/tags/save
├── /curate/community-tags [tag.manage] Community tags by frequency → merge / promote
├── /governance/flags      [governance.manage] Conflicts, duplicates, unit inconsistencies, ML-tag summary; side panel ?flag=; POST /governance/flags/resolve; TTL export (V6)
├── /downloads             SKOS TTL, annotated dataset
├── /about                 Problem, personas, use cases, methodology
└── /login-as, /logout     POST only: switch to one of the four demo users / back to an anonymous, read-only visitor
```

| Capability | Observer | Contributor | Curator | Reviewer | Admin |
|---|:-:|:-:|:-:|:-:|:-:|
| Read approved + deprecated definitions (all divisions), vocabulary, downloads | ✅ | ✅ | ✅ | ✅ | ✅ |
| Add community tags | ✅ | ✅ | ✅ | ✅ | ✅ |
| See drafts / in-review / rejected | — | division | division | division | all |
| Propose and submit definitions | — | division | division | — | all |
| Edit / deprecate approved definitions | — | — | division | — | all |
| Approve / reject / request changes | — | — | — | division | all |
| Validate "auto" tags, promote community tags | — | — | division | — | all |
| Governance flags, TTL export | — | — | — | — | ✅ |

"Division" means: in the divisions where the user holds that role (`user_roles.division_id`). Users can hold roles in more than one division. The home page uses `home_division_id`.

**"Log in as" and menus (W3, from Ioanna's navigation wireframe).** The account icon opens the switcher with the four demo users (name, job title, role); `/login-as` accepts only those IDs and keeps the user in the session. A visitor who picks no persona is a read-only Observer. The Catalog dropdown is built from permissions: Browse KPIs for everyone; My Definitions and Create New KPI ("Create / Edit KPI" with `definition.edit`) with `definition.propose`; Review Queue with `definition.approve`; Tag Curation with `tag.manage`. With only Browse KPIs, Catalog is a plain link. Governance appears in the top bar only with `governance.manage`. One check, `auth.has_permission(user, code, division)`; a page that fails it returns a 403 page that names the missing permission.

**Edit KPI Definition (W11, from Ioanna's wireframe).** The edit page shows a back link, a read-only status badge (status only changes through Save Draft, Submit for Review and the review workflow), the fields, Tags and a Change Summary card (the reviewer's comment when the draft was sent back, version, last updated, owner). Tags are official vocabulary tags only (Category and Business line concepts), chosen as chips: one added by a user with `tag.manage` in the division is `curator`/`accepted`, anyone else's is `user`/`auto` and waits in the validation queue; removing a user or curator tag deletes it, removing an ML tag rejects it (ML tags are never deleted). The division is fixed once a draft has been submitted. Who may edit: a draft → its owner, users with `definition.propose` in its division, Admins; in_review and approved → Admins only; rejected and deprecated → nobody (deprecated ones are history; their successor is edited). Edit buttons on My Definitions, the definition page and the review page follow the same rule, which the server enforces (403). An Admin's edit of a published definition is saved in place (status, owner and version unchanged; "Save changes") with a notice, and writes a `definition_edits` row with the changed fields when something changed; the History tab lists these edits with the reviews. Reason: governance corrections (a wrong unit, a typo) shouldn't need a new version; Curators changing approved definitions stays versioning (W20, §14 Q7).

**Vocabulary Management (W21, from Ioanna's wireframe).** `/vocabulary/manage`, for users with `tag.manage` in any division (the vocabulary is company-wide, so editing isn't division-scoped); a "Manage vocabulary" button on `/vocabulary` and in the Catalog dropdown. Tabs: *Categories* (the Category and Business line trees with the number of definitions tagged with each concept; a form for preferred label, broader term from the same scheme without cycles, synonyms and definition; "+ Add Category"; Delete only for app-added concepts nobody is tagged with, otherwise disabled with the reason), *Relationships* (skos:related links, not between a concept and its broader or narrower terms), *Synonyms* (every altLabel with who added it, a filter, remove, and a warning for homonyms), *Details* (schemes, the TTL file, the number of app changes). Preferred labels are required and unique in their scheme; a synonym can't be the concept's own preferred label. New concept URIs: `kv:` plus the label in CamelCase, numbered if taken.

**Definition editor (W11) and My Definitions (W12).** The form follows the wireframe, mapped onto `schema.sql`: KPI concept (an existing one, or a new concept with a one-line neutral description), division (only those where the user may propose), the name used in the division (missing from the wireframe, required by the schema; defaults to the KPI's name), full text, formula (required unless the metric type is *base*), unit, grain and metric type (the schema's allowed values), source table and column. The wireframe's "Data Source" dropdown is dropped: there is no such field. The owner is the user; Curators and Admins may name another owner, who must hold a role in that division (Admins hold none, so they always name one). "Save Draft" keeps `draft`, "Submit for Review" sets `in_review`; errors are shown next to the fields and nothing is saved. Only drafts are editable here (approved ones: [§14 Q7](#14-open-questions), W20). My Definitions lists the user's own definitions by status with the latest review comment. Definitions created in the app are lost when the database is rebuilt (`kpi-catalog build` or `init-db`); that is fine for the demo.

**Review, tag validation and governance (W13, W15, W17, from Ioanna's wireframes).** Each page is a server-rendered table with filters as query parameters and a side panel for one row; every action is a POST that checks its permission again. *Review queue:* in_review definitions in the divisions where the user holds `definition.approve`; each row opens the Review Definition Detail page (`/review/<id>`), which shows the definition, its tags, a link to the compare page and its earlier reviews. Approve, Request changes and Reject (on the detail page; Approve also for several checked rows in the queue) go through one function: a `reviews` row, then the status as in §4.5 (approved; back to draft; rejected); a comment is required to request changes or reject; nobody can decide their own definition, and only in_review definitions can be decided (others show read-only). In the demo Noah reviews (the Reviewer role isn't in the switcher); the division-scoped Reviewer case is covered by tests. My Definitions labels `in_review` "Pending Review" (the status value is unchanged). *Tag validation:* definitions with ML tags in the user's `tag.manage` divisions, pending ones lowest ML confidence first; ✓ accepts all of a definition's auto tags; the panel's final tags are official vocabulary tags only (kept ML tags → accepted, removed → rejected and hidden but kept, new ones → curator tags). *Governance dashboard:* tabs Conflicts (`definitions_diverge`), Duplicates (`possible_synonym`), Inconsistencies (`unit_mismatch`, with the recorded unit against the measure type the neighbours vote for, recomputed from the saved embeddings) and Tags (ML) (auto/accepted/rejected per division). Resolving maps onto the flag statuses: conflict → keep both (dismissed) or related; duplicate → merged (the decision only; the glossary altLabel comes from the vocabulary export), related or dismissed; unit → fixed (the definition's unit is corrected) or dismissed; with an optional comment (`resolution_comment`). Resolving a conflict removes the KPI page's "definitions diverge" banner. Conflicts and Duplicates come from the similarity flags (M7, §6): the least similar conflicts come first, and a row says when the formulas differ. *Vocabulary browser:* reads the whole vocabulary: the TTL (parsed once per app start) plus the Division and KPI Glossary schemes generated from the database (V4). A `<details>` tree of schemes → top concepts → narrower concepts; a concept page with its definition, broader and narrower terms, synonyms (altLabels), notations with their NAICS links, related concepts and the definitions tagged with it (official tags, visibility applied, ML ones marked "auto"); search over labels, synonyms and definitions ("sales" finds Revenue through its synonym). Concept URLs use the URI's local name. Tagged definitions are not narrower terms: tags link definitions to the vocabulary. *Dependencies (UC2):* the definition page draws its inputs as cards joined to the result by lines labelled numerator / denominator / input (inline SVG, up to 5 inputs; more fall back to the list), next to the formula.

**Browse and search (W4, W5).** `/kpis` is one page for both: the homepage search box sends `?q=`, the category tiles `?division=`. One table row per definition the visitor may see (the §4.5 rule), with its division, official tags ("auto" marked) and community tags, unit and status. Facets: Division, Category (two levels: a perspective includes its themes), Business line, Measure Type (from the unit), Metric Type, Grain, Status (only statuses the visitor may see) and a separate Community-tag filter, plus an A–Z index; each option's count applies the other active filters, and active filters show as removable chips. Facets use official tags that aren't rejected. Search combines the FTS5 index (KPI name, display name, definition text, tag labels; Porter stemming) with query expansion through the effective vocabulary (`glossary.label_index`): a synonym of a KPI in the KPI Glossary brings that KPI's definitions, a synonym of a Category or Business line concept the definitions tagged with it, a division or measure type name its definitions. Direct matches come first; each row says why it matched (name, definition text, tag, or the synonym and concept).

**Visibility on the KPI pages.** The KPI, definition and compare pages apply the §4.5 rule through one helper (`auth.visible()`), also to counts ("Definitions (3)") and to the far end of lineage links. It follows the logged-in user (owner, `definition.view_unpublished` in the division, Admin); a visitor with no persona sees approved and deprecated definitions only. A KPI with no definition the visitor may see, and a definition they may not see, return 404.

**Home page and top bar (from Ioanna's wireframe, 15 Nov).** Every page shares a top bar: the *konfusio* wordmark, Home · Catalog (a dropdown, "Browse KPIs" for now; role-specific entries come with W3) · Vocabulary, a bell icon and the account icon where the "log in as" switcher goes. The bell is decoration only: notifications are not a feature. Home shows the search box (a GET to `/kpis?q=`), "Browse by Category" (the 4 groups with the most KPIs, each linking to `/kpis` filtered to it; for now the groups are divisions counted by distinct KPIs with an approved definition, to be switched to the SKOS Category concepts, which `kpi-catalog build` now attaches to every live definition, W10) and "Recently Viewed" (the last 5 KPIs opened, kept in the Flask session, so no schema change).

## 11. Architecture and repo layout

**Stack:** Python 3.14 (uv) · Flask + Jinja templates · SQLite (FTS5, verified available) · rdflib · sentence-transformers · scikit-learn (metrics only) · pandas · pytest. Minimal CSS: one hand-written stylesheet `web/static/app.css` with the colours, radii and spacing as CSS variables (white, lavender accent, from the wireframes), classless defaults for plain elements; it replaced the vendored Simple.css when the homepage wireframe arrived. Icons: inline SVGs copied from Tabler Icons (MIT) into a Jinja macro. No CDN, no JS build step.

```
data/raw (pinned downloads) + kpigen/curation + scenarios.yaml ──► kpigen ──► data/seed/*.csv
data/seed ──► validate (schema.sql + pytest) ──► load (+ official tags from SKOS) ──► instance/catalog.sqlite
catalog.sqlite ──► ml tag / unit check / similarity ──► definition_tags (source=ml), similarity_flags
data/gold/*.csv ──► ml evaluate ──► reports/ml_eval.md
catalog.sqlite ──► Flask app ──► export ──► data/annotated/, vocab/kpi-vocabulary.export.ttl
```

**Planned layout**
```
schema.sql                  the single schema definition (generator validation + app database)
kpigen/                     hand-edited generator inputs
  curation/                 domain_to_division.csv, kpis.csv, row_to_kpi.csv, exclusions.csv, relationships.csv
  scenarios.yaml            fixtures + hand-written conflict cases
data/raw/                   pinned source downloads (git-ignored)
data/seed/                  generator output; never edited by hand
data/{gold,annotated}/      gold labels; exported annotated dataset
vocab/                      hand-authored SKOS seed + generated exports
src/kpigen/                 seed generator: download, inputs + coverage check, generate, write, validate
src/kpi_catalog/
  cli.py                    `kpi-catalog build`: db.build, then the ML batch (tagger.run)
  db.py                     create from schema.sql + load seed CSVs (shared loader in kpigen), official tags, FTS5 index, get_db()
  vocab/skos.py             load / query / export SKOS; unit → measure type lookup; official tags
  vocab/glossary.py         Division + KPI Glossary schemes from the database; combined vocabulary; label lookup
  ml/tagger.py              T1/T2 tagging, T3 unit check; run() = the batch, then the search index again
  ml/suggest.py             submit suggestions for the editor (M8)
  ml/similarity.py          synonym / divergence flags
  ml/gold.py                gold-set sample, annotator sheet, T2 export, T1 gold check
  ml/evaluate.py            gold-set metrics vs baselines
  auth.py                   log-in-as + permission check
  web/                      Flask app factory, routes, templates/, static/
tests/test_seed_rules.py    business-rule checks (§3.6)
tests/test_kpigen.py        generator tests (determinism, coverage, validation catches errors)
instance/                   catalog.sqlite + embeddings.npy (built, git-ignored)
reports/                    ML spot check (M2) and evaluation (M5)
docs/PRD.md
```

**Commands:** `uv run kpigen download` (pinned sources) · `uv run kpigen` (generate + validate seed) · `uv run kpi-catalog build` (the demo database: load + official tags → ML tags, unit check and similarity flags → search index) · `uv run python -m kpi_catalog.ml.tagger` (re-run the ML batch on an existing database, e.g. after definitions were added in the app) · `uv run flask --app kpi_catalog.web init-db` (the same database without ML tags; quick, what the web tests use) · `uv run flask --app kpi_catalog.web run --debug`.

## 12. Milestones

| Dates | Milestone | A (data/ML) | B (web) | W (writer) |
|---|---|---|---|---|
| **4–19 Nov** | **Mid-term** | Write kpigen, `schema.sql`, curation files and `scenarios.yaml` until validation passes; quality log; vocab v0; first tagging run | Flask skeleton, DB loader, log-in-as, base layout, site map (can start on the generated seed; texts may still change in the D4/D5 review) | Mid-term description ([checklist](#mid-term-checklist-19-nov)), persona drafts, case-study draft |
| 20 Nov–3 Dec | Core catalog | SKOS v1, gold set + evaluation, unit check | Browse, facets, search, KPI page (tags, divergence, lineage, used-in, versions), vocabulary pages | Report skeleton in the ACM Overleaf template; collection + data-quality sections |
| 4–12 Dec | Workflows | Suggestions API, similarity flags, TTL export | Editor + submit, review queue, tag validation, community tags + promotion, governance flags | Use-case write-ups, ML section; **12 Dec: OWL go/no-go** |
| 13–17 Dec | Polish | Final metrics, annotated export | UX polish, scripted demo path per persona | Screenshots, site-map figure, reflection section |
| 18–21 Dec | Ship | — | Demo rehearsal | Final report, presentation, contribution statement |

### Cut order if we fall behind
1. Drop all Stretch items (S1–S5).
2. F16 governance page → keep only the warnings on the KPI page (F5) and on submit.
3. F13 tag validation → accept/reject buttons on the KPI page instead of a separate queue.
4. F15 promotion → curator promotes by editing the TTL by hand; the page only lists community tags by frequency.
5. F7 → keep "used in"; drop the version chain and review history.

**Never cut:** real-content seed with validation, the SKOS file, the annotated dataset, auto-tagging + evaluation, facets + search, community tags shown apart from official tags, log-in-as with per-role views, the submit → review flow, the site map.

## 13. Requirements traceability

| Course requirement (`group_project_description.md`) | Where it is covered | Owner |
|---|---|---|
| **Website** | F1–F19, [§10](#10-site-map-and-permissions) | B |
| **Annotated dataset** | `data/annotated/` ([§4.5](#45-definition-lifecycle-and-visibility)) | A |
| **Ontology / controlled vocabulary in a standard format** | `vocab/kpi-vocabulary.ttl`, SKOS ([§5](#5-controlled-vocabulary-skos)) | A |
| **Final presentation** | Live demo of UC1–UC8 + slides | W + all |
| Report: dataset description + data-quality reflection | [§3](#3-collection-and-generation-plan): sources, company-profile rule, exclusions, real vs synthetic, findings S1–S6, lessons from the sample; `data/quality_log.md` | W + A |
| Report: 6-question case study | Sketch below | W |
| Report: use cases + personas (≥3) | [§7](#7-personas), [§8](#8-use-cases) | W |
| Report: controlled vocabulary / ontology | [§5](#5-controlled-vocabulary-skos) | W + A |
| Report: ML approach + how it improves organization | [§6](#6-ml-approach), `reports/ml_eval.md` | W + A |
| Report: site map | [§10](#10-site-map-and-permissions) | W + B |
| Report: challenges + class concepts | Curation decisions, SKOS limitations, ML vs baselines, official vs community tags, permissions vs transparency | W |
| Report: individual contribution statement | Last section of the report | all |
| Informal **and** formal organization | Community tags + A–Z (informal); SKOS facets, hierarchy, lineage (formal); shown separately in the UI | A + B |
| "Simple ML to auto-tag according to the vocabulary" | F9, tags point to SKOS concept URIs | A |
| "Show how the website enables the intended interactions" | UC1–UC8 demo + screenshots | B + W |

### 6-question case study (sketch for the report)
*Check the exact question wording against the course template.*
- **What is being organized?** About 108 definitions of 62 KPIs owned by 8 divisions of a retail group, plus their lineage, the dashboards that use them and their review history. These are descriptions of data, not the data itself.
- **Why is it being organized?** To reduce onboarding effort, prevent cross-division misinterpretation, and give governance one reviewed source of truth. Supported interactions: find, compare, contribute, review, curate.
- **How much is it being organized?** Per definition: label, text, formula, unit, grain, source, owner, status, version, Category, Business line, Measure Type, Metric Type, official and community tags. Per KPI: preferred/alternative labels and lineage. Six concept schemes, two of them hierarchical.
- **When is it being organized?** Up front, when the seed is curated (mapping files) and tagged (batch ML). At writing time (ML suggestions) and at review time (reviewer). Continuously through community tags, with the vocabulary evolving through promotion.
- **How / by whom?** A hybrid: source authors (HF, dbt); our curation (mapping files); contributors and curators (domain experts); reviewers (managers); the governance lead (professional); the ML tagger (computational); all users (social tagging).
- **Where?** In a web application backed by SQLite and a SKOS vocabulary file. Organizing principles: facets, hierarchy, synonym control, typed relations, alphabetical order, keyword relevance, and access by role.

### Mid-term checklist (19 Nov)
| Mid-term question | Answer from |
|---|---|
| What dataset have you chosen? Present and describe it. | [§3](#3-collection-and-generation-plan): sources, company profile, real vs synthetic, generation plan |
| What is the main problem and who are the users? | [§1](#1-overview-and-problem), [§7](#7-personas) |
| What kind of website; how is information presented; which interactions? | [§8](#8-use-cases), [§9](#9-features), [§10](#10-site-map-and-permissions) |
| What will the ontology look like; which existing vocabularies can you use? | [§5](#5-controlled-vocabulary-skos): SKOS, Balanced Scorecard, NAICS, dbt Semantic Layer metric types, Dublin Core; KPIOnto as related work |
| What kind of ML; how will you use its results? | [§6](#6-ml-approach) |
| Current status | Fill in at submission time; target by 19 Nov = the "Mid-term" row in [§12](#12-milestones) |

## 14. Open questions
1. **Company name:** resolved 11 Nov: **Konfusio** (replaces the working name "Acme"; set in `scenarios.yaml`, which also gives the `konfusio.example` email and BI domains).
2. **Theme *quality*:** resolved 6 Nov: one hand-written quality KPI, *Food Safety Incident Rate* (Operations), was added so the theme isn't empty. An empty concept would still be a T1 candidate that no gold label can match, and would show as an empty facet value.
3. **Thresholds:** `τ_min`, `τ_high`, `τ_low`, tuned on the gold set. `τ_min` = 0.54, tuned on the T1 gold set by M5 (15 Nov; it was 0.45, picked by eye, in M2's first run; see [§6](#6-ml-approach)). The unit check uses 5 neighbours and an 80% vote (M4, 15 Nov). `τ_high` = `τ_low` = 0.74, chosen on the seeded cases by M7 (1 Dec); divergence also uses the formulas ([§6](#6-ml-approach)). The editor lists definitions with similarity ≥ 0.50 (M8, 1 Dec). M9 confirms the final values.
4. **NAICS codes:** resolved 12 Nov: every Business line code was checked against the Census Bureau's NAICS 2022 code list, the 2022-to-2017 concordance and the 2022 NAICS Manual, and all v0 codes stand. Online keeps a `broadMatch` to 445110 (NAICS 2022 dropped the nonstore industries and classifies retailers by merchandise line), Membership has no match, Insurance is a direct carrier (524126, because Konfusio underwrites its policies) and Mobile a reseller (517121, MVNO). Task V2.
5. **OWL (S1):** go/no-go on 12 Dec.
6. **Team split:** resolved 5 Nov (see the header; George owns `kpigen`). Still open: who makes the slides and leads the demo (task P4).
7. **Supersede in the app:** does the website let a Curator create a new version that supersedes an approved definition, or is versioning seed-only (the version chain is displayed but never changed)? Task W20.
8. **ML tags on superseded definitions:** resolved 11 Nov: the ML batch (T1–T3, similarity flags) skips deprecated definitions and leaves them out of the gold set and the evaluation, consistent with [§4.5](#45-definition-lifecycle-and-visibility). Details in [§6](#6-ml-approach). Task M10.
9. **Issues in the use cases (UC1–UC9):** Ioanna's journeys replace the four earlier use cases (1 Dec). UC6 is Anna's (resolved 1 Dec; the draft named both Anna and Katerina with Anna's ID). Anna is in the log-in switcher for it. To settle: who the persona of UC7 is; whether a Curator may approve definitions (UC7; today only Reviewers and the Admin, [§10](#10-site-map-and-permissions)); whether UC4 starts from the seeded draft DEF-0310; whether a conflict between divisions can be merged and whether access management stays out (UC8); whether Save (UC9) is built; and which use cases show the MVP features that no use case covers now (F5, F7, F8, F14, F15, F19 and the unit fix of F16).

## 15. Change log

Every change to a feature or decision gets a row here, with the PRD sections it touched (the rule is in `CLAUDE.md`).

| Date | Version | Change | Sections |
|---|---|---|---|
| 4 Nov 2026 | v1 | First PRD: Hugging Face dataset framed as a conglomerate; SKOS vocabulary; embedding-similarity ML (category + measure type); 3 personas, 4 use cases; Flask + SQLite; local demo | all |
| 4 Nov 2026 | v2 | Schema aligned with the sample catalog: 8 divisions, 5 division-scoped roles, lineage, dashboards, reviews, versions; ML tags theme + industry; measure type from `unit`; approved definitions readable by everyone; personas became seed users | §1, §3–§10 |
| 5 Nov 2026 | v2 | Added the plain-language "What SKOS can't express" subsection and the "At a glance" summary | §5, top |
| 5 Nov 2026 | v3 | Dataset to be generated by a reworked, deterministic `kpigen` from real KPI text plus hand-written conflict cases; retail-group company profile with exclusion rule; Business line replaces Industry; `schema.sql` as the single schema; fixed IDs; official vs community tags shown separately; ML tags marked "auto" | top, §1–§6, §9–§14 |
| 5 Nov 2026 | v3 | Rule added: every feature change is recorded in PRD, CLAUDE.md and README.md where it belongs; this change log added | §15 |
| 5 Nov 2026 | v3 | Team split recorded (George = A; Liam = B + report; Ioanna = personas, user journeys, UI wireframes); task tracker `docs/TASKS.md` added | header, §14 |
| 5 Nov 2026 | v4 | No earlier `kpigen` existed: written from scratch (`src/kpigen/`, `kpigen download` with pinned hashes); `schema.sql` written; new curation file `relationships.csv`; GenAI drafts curation decisions but free text stays `TODO(george)`; several definitions per KPI × division allowed; 2 municipality rows (not 1) excluded → 82 HF, 105 definitions of 60 KPIs | header, top, §3.3, §3.4, §4.2, §11, §12 |
| 5 Nov 2026 | v5 | At George's request the "no LLM-written seed text" rule was waived for the text we had to supply ourselves: KPI descriptions, conflict-case texts and formulas, Katerina's draft, 35 community-tag labels were drafted with GenAI and labelled as such; source KPI text stays real; GenAI-drafted definitions reported separately in the ML evaluation | header, top, §2, §3.4, §3.5 |
| 6 Nov 2026 | v5 | ML stack checked on Python 3.14: `sentence-transformers` 6.2.0 (torch 2.15.0) installs and `all-MiniLM-L6-v2` encodes, so no pin to 3.13 is needed | header, §6 |
| 6 Nov 2026 | v5 | P3: theme *quality* filled with one hand-written, GenAI-drafted KPI, *Food Safety Incident Rate* (Operations, DEF-0308, approved) → 106 definitions of 61 KPIs | header, top, §3.1, §3.3, §3.4, §3.5, §13, §14 Q2 |
| 11 Nov 2026 | v5 | D4, D5 closed: curation files and `scenarios.yaml` reviewed by George; `hf:24` → `hf:40` supersession confirmed; more seed cases for the user journeys follow later (task D10) | header, §3.4 |
| 11 Nov 2026 | v5 | P2: company named **Konfusio** (was the working name "Acme") | top, §1, §3.1, §3.2, §5, §14 Q1 |
| 11 Nov 2026 | v5 | Superseding a definition moves its dashboard links, lineage and community tags to the new version; the old one keeps its review history. New business rule and input check; the 5 dashboards that used the deprecated *Capital Expenditure* v1 now use v2 | §3.4, §3.6, §4.5 |
| 11 Nov 2026 | v5 | Open questions added: supersede in the app (Q7, task W20) and ML tags on superseded definitions (Q8, task M10) | §14 |
| 12 Nov 2026 | v5 | Conflict case *Gross Margin %* added (KPI-0062; Finance DEF-0309 vs Commercial DEF-0311, GenAI-drafted texts), as §3.2 and Katerina's persona already promised → 108 definitions of 62 KPIs, 11 hand-written; the random fill was regenerated | header, top, §3.2, §3.3, §3.4, §3.5, §13 |
| 11 Nov 2026 | v5 | D8: `data/quality_log.md` started (sources, S1–S6 with row references, exclusions E1–E7, seeded cases Q1–Q5, data decisions C1–C8, lessons L1–L5); §3.7 points to it | §3.7 |
| 11 Nov 2026 | v5 | V1: vocabulary v0 drafted in `vocab/kpi-vocabulary.ttl` (Category, Business line, Measure Type, Metric Type) with `tests/test_vocabulary.py`; perspectives renamed `kv:…Perspective`, theme *customer* labelled *Customer Relationship*, profit filed under Revenue; typed notations for units, metric types and NAICS codes; draft NAICS codes; concept texts GenAI-drafted, reviewed by George | header, top, §3.5, §5, §14 Q4 |
| 11 Nov 2026 | v5 | M10: the ML batch (T1–T3, similarity flags) skips deprecated definitions and leaves them out of the gold set and evaluation; deprecated rows have no theme or business line in the annotated dataset | header, §4.5, §6, §14 Q8 |
| 11 Nov 2026 | v5 | W1: Flask skeleton with a placeholder page for every site-map route; Simple.css vendored as the classless stylesheet | header, §11 |
| 11 Nov 2026 | v5 | W2: database loader. `flask init-db` builds `instance/catalog.sqlite` from `schema.sql` + the seed in one transaction (foreign keys on, `foreign_key_check` before commit; a failed build leaves no file), sharing kpigen's CSV loader; FTS5 index `definitions_fts` over KPI name, display name, definition text and tag labels | header, §9 F3, §11 |
| 12 Nov 2026 | v5 | V2: every Business line NAICS code checked against the NAICS 2022 code list, concordance and manual; no code changes; Insurance stays a direct carrier (524126) and Mobile a reseller (517121); Online keeps its `broadMatch`, Membership no match; sources cited in the vocabulary | header, §5, §14 Q4 |
| 15 Nov 2026 | v5 | M3 set up: gold-set tooling `ml/gold.py`; T1 sample = 40 of the 57 eligible KPIs at random (seed 42), one definition each; annotators see only the tagger's input; T2 gold generated for the 81 eligible HF definitions; labels still to be made by two people | header, §6, §11 |
| 15 Nov 2026 | v5 | M3: the T1 gold set has one annotator (George) instead of two; no inter-annotator agreement, named as a limitation; stretch S5 (Cohen's κ) dropped; `compare` replaced by `finalize` | header, §6, §9, §11 |
| 15 Nov 2026 | v5 | W10 (in progress): homepage from Ioanna's wireframe: shared top bar (Catalog dropdown, decorative bell, account icon for W3), search box, "Browse by Category" tiles (divisions for now), "Recently Viewed" in the Flask session; Simple.css replaced by `app.css` with CSS variables; Tabler icons | header, §10, §11 |
| 15 Nov 2026 | v5 | W6–W8: KPI concept page (overview, definitions, dependencies, related KPIs), new definition page `/definitions/<id>` (overview, definition, dependencies, usage, history) and new compare page `/kpis/<slug>/compare` (columns are definitions, not divisions), from Ioanna's wireframes; divergence banner from open `definitions_diverge` flags; one visibility helper, everyone an Observer until W3; KPIs without a visible definition return 404 | header, §10 |
| 15 Nov 2026 | v5 | W3, W11, W12: "log in as" offers only the three personas (Emma, Katerina, Noah); Anna and Dimitris stay seed users and are covered by tests; in UC3 Noah approves Katerina's submission instead of Dimitris. One permission check `has_permission(user, code, division)`, visibility follows the logged-in user, 403 page; role-based top bar and Catalog dropdown from Ioanna's wireframe; new pages `/definitions/new` (editor; the wireframe's "Data Source" dropdown dropped, "name used in your division" added) and `/my-definitions`; ML suggestions are a stub until M8 | header, §7, §8, §9 F1, §10 |
| 15 Nov 2026 | v5 | M2: first tagging run (`ml/tagger.py`). Every definition gets its best theme and business line even below `τ_min`, which only gates a second theme (provisional 0.45). Official tags created from the vocabulary as `TAG-<local name>` (the official-tag part of V3). Until the loader (W2) exists, `--from-seed` builds `instance/catalog.sqlite` from the seed. First results: T1 34/40, T2 at the majority baseline | header, top, §4.3, §6, §11, §14 Q3 |
| 15 Nov 2026 | v5 | M4: T3 predicts the measure type by a vote of the 5 most similar definitions' units (≥ 80% to flag), not by comparing the text with the Measure Type concepts (33 of 107 false mismatches). 4 flags: *Operating Expenses* (100%) and 3 reviewed false positives | header, top, §6, §14 Q3 |
| 15 Nov 2026 | v5 | M5: `ml/evaluate.py` writes `reports/ml_eval.md` (T1 and T2 against majority-class and vocabulary-keyword baselines, T3 flags, unscored GenAI-drafted definitions); `τ_min` tuned from 0.45 to 0.54; the Group-wide fallback for T2 measured, not adopted; scikit-learn added for the metrics | header, §6, §14 Q3 |
| 15 Nov 2026 | v5 | V3: measure type is a lookup from `unit` through the vocabulary's unit notations (`vocab/skos.measure_types()`), not a stored column or table; the load step only adds the official tags | §4.2, §11 |
| 16 Nov 2026 | v5 | V3 + M6: `db.build()` makes the official tags from the vocabulary, so every built database has them; `uv run kpi-catalog build` (`cli.py`) builds the demo database from the seed and runs the ML batch (`tagger.run`: T1/T2, T3, then the search index again, which before missed the ML tags); the tagger's `--from-seed` stopgap removed (its database had no search index). The editor's suggestion interface fixed for M8: `suggest_for_definition(form)` gets the whole form and returns tags, measure type and similar definitions. `tests/test_build.py` covers loader → tagger → index → web | header, §6, §10, §11 |
| 16 Nov 2026 | v5 | V4: `vocab/glossary.py` generates the Division and KPI Glossary schemes from the database and combines them with the seed TTL; altLabels, subjects and lineage come from every non-draft definition (in-review and rejected names are synonyms in use; drafts stay private), so "Stock Turnover Rate" (in review) resolves to Inventory Turnover; KPI concepts are `kpi:<slug>`, divisions `kv:<Name>Division`; `kv:DivisionCode` and the three lineage properties declared in the seed TTL; `label_index()` for search expansion (W5) | header, §5 |
| 22 Nov 2026 | v5 | W13, W15, W17, UC6: review queue (`/review`; Noah reviews in the demo, bulk approve, no self-review), ML tag validation (`/curate/tags`; accept / change / reject, official tags only), governance dashboard (`/governance/flags`; resolve conflicts, duplicates and unit inconsistencies, ML-tag summary) and the dependencies diagram, from Ioanna's wireframes. New nullable column `similarity_flags.resolution_comment` in `schema.sql`. The unit check's vote is shared with the dashboard (`tagger.unit_vote`) | header, §4.4, §8, §9 F12, §10 |
| 22 Nov 2026 | v5 | W9, W12, W13: vocabulary browser (`/vocabulary`: tree, concept pages, search; all six schemes, including V4's generated Division and KPI Glossary); Review Definition Detail `/review/<id>` replaces the queue's side panel (one decision function for the page and bulk approve); My Definitions restyled ("Pending Review" label, Create New KPI button, Rejected tab only when used); UC3 now follows the definition through My Definitions and the review page | header, §8, §9 F8, §10 |
| 22 Nov 2026 | v5 | W11, W21: Edit KPI Definition restyled from Ioanna's wireframe (status badge, official-tag chips with curator/accepted vs user/auto, Change Summary with the sent-back comment, division fixed after submission); Admins may edit in_review and approved definitions in place with an audit trail (new table `definition_edits`, shown in the History tab), Edit buttons on My Definitions, the definition and the review page; Vocabulary Management `/vocabulary/manage` (tag.manage) with app edits in the new tables `vocab_concepts` and `vocab_label_edits`, applied on top of the TTL by `skos.effective_vocab`, which every reader except the gold set and evaluation now uses; new feature F19 | header, §4.6, §5, §9, §10 |
| 22 Nov 2026 | v5 | W4, W5: `/kpis` browse and search: facets with counts (Division, two-level Category, Business line, Measure Type, Metric Type, Grain, Status, Community tag) and A–Z, results as a table of visible definitions; search = FTS5 plus query expansion through the vocabulary's labels, with "why it matched". The homepage search box and category tiles now lead to real results | header, §10 |
| 1 Dec 2026 | v5 | U2: Ioanna's user journeys UC1–UC9 replace the four earlier use cases (Onboard, Clarify across divisions, Contribute, Govern) at George's decision, because the site has changed since; use-case numbers remapped in the personas, features, seed cases and traceability; no feature removed; open issues in Q9 | header, §3.3, §3.4, §5, §7–§9, §13, §14 Q9 |
| 1 Dec 2026 | v5 | D10: seed cases for UC1–UC8: source tables and columns for the three Turnover definitions; DEF-0208 pinned as Anna's sent-back definition (new `pinned_definitions` in `scenarios.yaml`); 4 seed rows changed, counts unchanged. Nothing seeded for UC9 (Save isn't in scope, Q9); UC8's Turnover conflict and UC4's suggestions come from M7 and M8, not the seed | §3.4, §3.5 |
| 1 Dec 2026 | v5 | UC6's user is Anna Okafor (USR-009), as the IDs and the role in Ioanna's draft say; the name Katerina corrected in the journey | §7, §8, §14 Q9 |
| 1 Dec 2026 | v5 | Anna Okafor (USR-009, Contributor) added to the "log in as" switcher, which had only the three personas, so that UC6 can be demoed; it also shows the Contributor's view. Dimitris (Reviewer) stays out | header, top, §7, §9 F1, §10, §14 Q9 |
| 1 Dec 2026 | v5 | Liam's 22 Nov work (`Website_Testing`) merged with U2 and D10. The use cases stay Ioanna's UC1–UC9; Liam's feature descriptions and statuses are kept (F8, F12, F19; W5, W9, W13, W15, W21 done) and their use-case numbers remapped. The four 22 Nov rows above use the earlier use-case numbers (UC3, UC4) and wireframe numbers (UC6) | header, §8–§10, §13, §14 Q9 |
| 1 Dec 2026 | v5 | M7: similarity flags (`ml/similarity.py`, run by `kpi-catalog build`): approved definitions only, one flag per pair of KPIs or per KPI and pair of divisions; `definitions_diverge` also when two stated formulas differ, because similarity alone misses ATOPU and Active Users (George's decision); `τ_high` = `τ_low` = 0.74. The governance page lists the least similar conflicts first and says when the formulas differ | header, §6, §10, §14 Q3 |
| 1 Dec 2026 | v5 | M8: editor suggestions (`ml/suggest.py`): theme and business line, measure type, the 5 closest definitions (≥ 0.50, only those the user may see); "Check suggestions" button (George's decision) that saves nothing; suggested tags can be ticked. A ranked list rather than an alarm, because no cutoff separates duplicates from neighbours | header, §6, §10, §11, §14 Q3 |
| 1 Dec 2026 | v5 | V5: the whole vocabulary validated with Skosify 2.3.0 (new dev dependency, `tests/test_skosify.py`, `reports/vocab_validation.md`); `rdfs:label` added to all six schemes; the one remaining warning (several schemes) is by design; lineage shown to lose its direction in plain SKOS. SKOS Play figures in `reports/figures/` | header, §5 |
