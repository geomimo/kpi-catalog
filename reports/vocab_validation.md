# Vocabulary validation (task V5)

Skosify run and SKOS Play figures: 1 Dec 2026.

## What was checked

The whole vocabulary, as `vocab/glossary.combined(con)` writes it from a freshly built, ML-tagged database with no app edits: the hand-authored `vocab/kpi-vocabulary.ttl` plus the two generated schemes. 6 schemes, 102 concepts, 969 triples.

| Scheme | Concepts | Origin |
|---|---|---|
| KPI Category | 15 | hand-authored |
| Business line | 10 | hand-authored |
| Measure Type | 5 | hand-authored |
| Metric Type | 5 | hand-authored |
| Division | 8 | generated |
| KPI Glossary | 59 | generated |

Tool: [Skosify](https://pypi.org/project/skosify/) 2.3.0 with RDFS inference on (`skosify -I`; lowercase `-i` turns it off), so that our lineage properties (`kv:composedOf`, `kv:subsetOf`, `kv:cumulativeOf`) are checked as the `skos:related` links they imply.

Skosify reports SKOS violations as *warnings*, never as errors, and repairs some of them while reading. "No errors" would therefore prove little. We treat every warning as a finding, compare the output with the input to see what was repaired, and planted five faults to confirm that each kind is detected: a label that is both pref and alt (S13), two prefLabels in one language (S14), a hierarchy cycle, and `skos:related` between a concept and its broader concept (S27), stated directly and through a lineage property.

## Result

**No errors, one warning (explained below), nothing removed or repaired.** All five planted faults were detected.

| Warning | Status |
|---|---|
| Concept scheme has no label(s) | **Fixed.** All six schemes had only `dct:title`; Skosify looks for `rdfs:label` or `skos:prefLabel`. Each scheme now has the same text as `rdfs:label` too. |
| Multiple concept schemes found | **Explained.** The vocabulary has six schemes by design, one per facet plus the KPI Glossary. Skosify only uses its default scheme for concepts without `skos:inScheme`, and every concept has one. |

Skosify also prints INFO lines that it has no mapping rule for `dct:source`, `dct:subject` and our lineage properties. It keeps them unchanged, as intended.

With inference on, Skosify added 31 triples, all entailed by SKOS or RDFS from what the files state:

- **20 `skos:related`:** the 10 lineage links, each in both directions.
- **11 mapping triples:** 8 inverse `skos:closeMatch` and 1 inverse of the `skos:broadMatch` to NAICS, plus `skos:broader` / `skos:narrower` for that mapping, because `skos:broadMatch` is a sub-property of `skos:broader` (S41). So for a reasoner the NAICS industry 445110 is a broader concept of Online, although it is in none of our schemes.

## For the report: lineage loses its direction

`kv:composedOf` is a sub-property of `skos:related`, and `skos:related` is symmetric. From "Average Turnover per Active User is composed of Turnover" a SKOS reader infers that the two are related, and equally that Turnover is related to Average Turnover per Active User. The direction exists only in our own property, so a tool that knows SKOS but not `kv:` can't tell the whole from its part. Skosify accepts this, as it breaks no SKOS rule. It belongs with "What SKOS can't express" (PRD §5).

## Figures (SKOS Play)

George loaded the same file into [SKOS Play](https://skos-play.sparna.fr/play/) 0.10.0. The labels in both figures were compared with the vocabulary: none is missing.

| Figure | Shows | Crop in LaTeX (`trim=left bottom right top, clip`) |
|---|---|---|
| [kpi_category_tree.pdf](figures/kpi_category_tree.pdf) | KPI Category: 4 Balanced Scorecard perspectives and their 11 themes | `trim=40 420 245 58` |
| [kpi_glossary_tree.pdf](figures/kpi_glossary_tree.pdf) | KPI Glossary: all 59 KPIs. A single level, because the scheme is flat by design | `trim=40 405 305 42` |

The crops remove the browser's header and footer and the empty part of the page (estimated from the page, not tried in LaTeX). SKOS Play's alphabetical listing also shows the lineage problem above: with inference on, *Average Turnover per Active User* lists "RT: Turnover" and *Turnover* lists "RT: Average Turnover per Active User" (seen on 1 Dec; the listing itself isn't kept, the trees don't show related terms).

## What Skosify doesn't check

It checks the structure, not the content: whether the definitions are good or the NAICS codes right (V2). Our own rules (one definition and one scheme per concept, no label used twice in a scheme, hierarchies written both ways, no undeclared `kv:` term) are in `tests/test_vocabulary.py` and `tests/test_glossary.py`.

## Repeat it

`uv run pytest tests/test_skosify.py` fails on any unexplained warning, on any repaired triple, and if a planted fault goes unnoticed. It uses a database without ML tags, so the `dct:subject` links were only checked in the run above.
