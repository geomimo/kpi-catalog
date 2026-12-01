# Annotated dataset

The Konfusio KPI catalog after automatic tagging: 108 KPI definitions of 62 KPIs, with the concepts of our SKOS vocabulary (`vocab/kpi-vocabulary.export.ttl`) attached. Konfusio is a fictional retail group.

Start with **`definitions_annotated.csv`**: one row per definition. The other files are the relational tables behind it.

## How it was made
1. `kpigen` generates the seed (`data/seed/`) from the pinned sources and our curation files.
2. `uv run kpi-catalog build` loads it, tags every definition except the one deprecated definition with a theme and a business line (sentence embeddings, `all-MiniLM-L6-v2`), checks the units and flags similar definitions.
3. `uv run kpi-catalog annotate` writes this folder.

**No person has checked these tags yet:** all 215 ML tags have status `auto`, and all 26 flags are open. On the website, curators accept or reject tags and the Admin resolves flags; those decisions would appear here if the export ran on that database. Against hand-made gold labels, the theme is right for 85.0% of 40 definitions, and the business line agrees with the label derived from the source's `domain` for 48.1% of 81 (`reports/ml_eval.md`). Use the confidence column, and treat business lines with care.

The seed contains errors on purpose (for example *Operating Expenses*, DEF-0007, recorded in `score`). They are kept, because finding them is part of the project (`data/quality_log.md`).

## `definitions_annotated.csv`

| Columns | Meaning |
|---|---|
| `definition_id`, `kpi_id`, `kpi_name`, `kpi_uri` | The definition and its KPI. `kpi_uri` is empty for 3 drafts (DEF-0089, DEF-0097, DEF-0208): a KPI with only drafts isn't in the KPI Glossary |
| `display_name` | The name this division uses |
| `division`, `division_uri` | The division that owns the definition |
| `status`, `version`, `superseded_by_id` | `approved`, `deprecated`, `draft`, `in_review` or `rejected`; the newer definition, if there is one |
| `definition_text`, `formula`, `unit`, `grain` | The definition itself; `formula` is empty if none is recorded |
| `measure_type`, `metric_type` (+ `_uri`) | Looked up from `unit` and from the recorded metric type, not predicted |
| `theme`, `business_line` (+ `_uri`) | Official tags |
| `…_confidence` | Cosine similarity with the concept; empty for a tag set by a person |
| `…_source` | `ml` or `curator` |
| `…_status` | `auto` (unchecked) or `accepted`; rejected tags are left out |
| `community_tags` | Free tags added by users |
| `origin`, `origin_ref` | `huggingface`, `dbt` or `handwritten`, and the source row |

Several values in one cell are separated by ` | `, in the same order in every column of that tag. One definition (DEF-0023) has two themes. The deprecated definition (DEF-0025) has no theme or business line.

## The tables
Same files and columns as `data/seed/`, described in `schema.sql`. Only `tags.csv` (25 official tags added) and `definition_tags.csv` (215 ML tags added, including rejected ones once a curator rejects any) differ from the seed. `similarity_flags.csv` is new: 11 possible synonyms, 11 diverging definitions, 4 unit mismatches. `excluded.csv` lists the source rows we left out and why.

A rebuild gives the same files, except for the build time in `tags.created_at` and `definition_tags.tagged_at` of the added rows.

## Sources and rights
82 definitions come from `kavish218/multi_domain_dataset` (Hugging Face) and 15 from dbt Labs' `jaffle-sl-template`; neither declares a licence. The other 11 (`origin` = `handwritten`), the KPI descriptions, the community-tag labels (except five we designed) and the vocabulary's labels and definitions were drafted with GenAI and reviewed by the team. The same holds for the decisions about the source rows (grouping into KPIs, division, unit, grain, exclusions). Users, roles, owners, statuses, versions, reviews, dashboards and who used which community tag are synthetic.

All definitions are included here, whatever their status. The website's Downloads page offers only the 85 approved and deprecated ones, because the others are private to their division.
