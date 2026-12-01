# Dataset and data quality

<!-- Draft for the report (task R3). Drafted with GenAI from PRD §3 and data/quality_log.md; George approved the GenAI wording, the limitations and the unit-check conclusion on 1 Dec. The IDs in comments (S2, C1, ...) point to data/quality_log.md. -->

## Dataset

Our collection is a KPI catalog: 108 definitions of 62 key performance indicators, owned by the eight divisions of Konfusio, a fictional retail group. A *KPI* is the concept (Turnover); a *definition* is one division's statement of it, with a label, text, unit, grain, source table and, where available, a formula. Nineteen KPIs have more than one definition, and twelve are defined by more than one division. These are the cases the website is built around.

The definitions come from three places. Eighty-two are from a multi-domain collection of business terms on Hugging Face [1] and 15 from the metrics of a dbt Semantic Layer template [2], which also supplies formulas and lineage. The remaining 11 we added ourselves: nine conflicting definitions, in which divisions disagree about Turnover, Active Users, Average Turnover per Active User or Gross Margin, one unfinished draft, and one quality KPI. Neither external source declares a licence, so we download both at pinned versions and do not include the source files in our repository. The names, texts and formulas of the 97 definitions we selected are part of our dataset, each with a reference to its source row.

Public KPI collections have no departments, owners or approval history, so the organization around the definitions is synthetic. Table 1 separates what is real from what is not.

**Table 1. Provenance of the dataset**

| Provenance | Content |
|---|---|
| Real | 97 definition labels and texts; dbt formulas and lineage |
| Designed by us | Which divisions disagree, and how |
| Drafted with GenAI, reviewed by us | Curation decisions (grouping, division, unit, grain, exclusions); the 11 added texts; KPI descriptions; most community-tag labels |
| Generated | Users, roles, owners, statuses, reviews, dashboards, community taggings |

The dataset is built by a deterministic script. It combines the pinned sources with curation files that hold every decision, such as which rows describe the same KPI, and makes no network or language-model calls. Two runs give byte-identical files.

## Controlling data quality

**Selection.** We kept a row only if a retail group could own it and if it describes a measure. Of 124 source rows, 27 were excluded, each with a recorded reason: 12 are not measures (student identifiers, due dates), 13 do not fit the company (hospitals, municipalities, car defects), and 2 only demonstrate a dbt feature. <!-- E1-E7 -->

**Fidelity.** Source text was corrected only where it had a clear defect, never rewritten. Comparing the result with the sources, all 82 Hugging Face texts and labels are unchanged. Six corrections were made in total, each recorded as an explicit old-to-new replacement: three typos in dbt texts, one label's capitalization and two defective column names. <!-- C2 -->

**Review and validation.** GenAI drafted the curation decisions and two team members reviewed them. After each run, the database schema checks references, allowed values and uniqueness, and ten business rules check meaning: for example, that a definition is superseded only within its own KPI and division, and that nobody reviews their own definition.

The sources raised three problems of organization rather than of spelling:

- **Synonyms.** Inventory turnover appears under six labels in eight rows. We made one KPI, and kept each label as that division's name for it and as an alternative label in the vocabulary. <!-- S2 -->
- **Homonyms.** The column `inv_amt` means inventory, investment or invoice amount, and `cust_fb` holds a satisfaction score, a Net Promoter Score and an experience rating. A shared name is not a shared meaning, so these stayed separate KPIs. <!-- S3, S4 -->
- **Mixed facets.** The source's single *domain* field has 19 values that mix industries (retail, insurance) with business functions (finance, marketing). We split it into two facets, division and business line. <!-- S1 -->

Neither source records units, so ours had to be added. This made units the least certain field, and one we could test: each definition's five most similar definitions vote on its kind of unit, weighted by similarity, and it is flagged when at least 80% of the vote goes to another kind. The check found the one error we had planted (Operating Expenses measured as a score) and raised three more flags. We reviewed these and kept the units: all three are legitimate percentages surrounded by amounts or ratios. The check is therefore useful for directing a reviewer's attention, but not for correcting data by itself. <!-- C1, Q1, C10 -->

## Limitations

The disagreements between divisions are mostly ours: they show that the website can express a conflict, not how often conflicts occur. The texts are short (40–115 characters in the Hugging Face file), which limits both readers and the ML. Grouping rows into KPIs is a judgement, and another team could draw some lines differently. Finally, the review history is generated and carries no evidence about real reviewing behaviour.

## References

[1] kavish218. *multi_domain_dataset*, `testcontext_file1.csv`. Hugging Face, revision c148c8c. Retrieved 5 November 2026. https://huggingface.co/datasets/kavish218/multi_domain_dataset

[2] dbt Labs. *jaffle-sl-template*. GitHub, commit c54c8fb. Retrieved 5 November 2026. https://github.com/dbt-labs/jaffle-sl-template
