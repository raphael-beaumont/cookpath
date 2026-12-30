# What the tests show

The clearest improvement was in finding the relevant recipe note. A separate experiment found that using descriptive tool names reduced how often a rule had to intervene in the model’s choice. Final dialogue scores stayed the same.

## Search across 25 recipe notes

Each of the [75 labelled questions](../data/retrieval.tsv) has one expected note for the active recipe. Each note has three questions. A hit means that the expected title appears within the selected number of results. Search evaluation runs independently of any answer generation or clarification.

| Method | First result | First three results | Median warm query |
| --- | ---: | ---: | ---: |
| SQLite FTS5 with BM25 | 59/75 · 78.7% | 66/75 · 88.0% | 0.185 ms |
| MiniLM cosine similarity | 61/75 · 81.3% | 70/75 · 93.3% | 5.103 ms |
| Hybrid | 64/75 · 85.3% | 73/75 · 97.3% | 5.278 ms |

The hybrid method recovered five additional first-place results over the keyword baseline, a gain of 6.7 percentage points using unrounded counts. It missed 11 first-choice labels. The guide uses the top note for explanations, so the three-result score describes a possible shortlist. It cannot stand in for the quality of an answer.

- **Improvement.** “How do I avoid toasting the milk solids?” retrieved the Butter note. Keyword search alone returned no match.
- **Miss.** “How do the fat and liquid stay mixed?” ranked Tossing above Pasta water. An answer copied faithfully from that source could still miss the point.
- **Remaining gap.** Both “I could stand a spoon upright in this” and “This is like wallpaper paste” missed Thick porridge even within three results. The single-label test also penalises some plausible alternative matches.

The fusion weight was adjusted during development. These examples helped guide the design. An independent test set would be needed to estimate how well this works on new wording.

## Cooking dialogues

The [72 scripted dialogues](../data/cases.tsv) include quantities, recovery, follow-up questions, out-of-scope requests and explanations. The baseline and full systems use the same expected outcomes. They both passed all 72 checks.

| Version | Path | Passed | Median per dialogue |
| --- | --- | ---: | ---: |
| Baseline | Rules | 62/62 | 0.11 ms |
| Baseline | Quoted keyword result | 10/10 | 0.09 ms |
| Full | Direct checks | 24/24 | 0.04 ms |
| Full | Tool workflows | 38/38 | 1,749.01 ms |
| Full | Constrained Qwen explanations | 10/10 | 1,793.25 ms |

A dialogue passes when the last action type and expected phrase or source title match. Plans must leave earlier steps untouched. Explanation checks require a relevant concept and source support. These checks do not judge every step, the taste of the food or the quality of an open-ended conversation. There was no measured gain in final dialogue pass rate. The local model added latency.

## What the final score hides

The same 38 tool workflows were run with two selectors. The first used a letter for each allowed tool. The revision provided short examples, descriptive tool names and more direct context. Changing several parts together means the comparison cannot isolate any single cause.

| Tool selector | Suggested calls | Calls overridden | Median workflow |
| --- | ---: | ---: | ---: |
| [Earlier letter choices](selector-v1.json) | 78 | 23 | 3,657.29 ms |
| [Current named choices](evaluation.json) | 55 | 3 | 1,749.01 ms |

A workflow can invoke several tools. Forced checks and sentence generation are excluded from the suggestion count. The validator intercepted the opposite action for “The sauce is thick”, “My pasta is dry” and “The oats are too thick”. It cannot detect every possible error. The other 52 suggestions passed the program’s checks, which does not establish that each was optimal.

Under **Evaluation → Assistant → Review corrections**, expand a dialogue to see the rejected suggestion, action and final output. Compare the [baseline](baseline.json) with the [model run](evaluation.json) using [SQL](../data/analysis.sql) and `python tools/metrics.py`.

## Data and measurement

The normal import produced two recipes, nine ingredient rows, eight steps and 25 indexed notes. Seven ingredient lines changed during normalisation. Fourteen supplementary notes loaded. The clean input had no rejections or duplicates. Automated tests inject malformed core records, bad units, duplicate records and conflicts into temporary copies.

Measurements came from Python 3.12 on a shared Linux x86-64 CPU. Search timings exclude startup and initial indexing. Dialogue times include all engine turns and the first model load where applicable. Browser rendering, voice and network transport are excluded. Hardware and CPU contention affect timings.

## A useful next experiment

Freeze the current weights and the two input files. Ask several cooks to describe situations in their own words before showing them the guide. With permission, remove identifying details and label each question against the available notes or mark it unsupported. Keep these questions separate from development examples. Compare first-choice hits, unsupported answers, rejected tool choices, accepted adjustments and undo frequency. Record ambiguous cases explicitly.
