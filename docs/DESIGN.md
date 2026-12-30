# Design decisions

Cookpath keeps one step in view. It can read the instruction aloud and retain an accepted adjustment across a refresh. A cook sees a proposed change before committing it. The usability of this design still needs testing with cooks.

## How a question becomes a proposed change

1. The browser submits the active recipe, servings, step, text and any pending clarification. [FastAPI](../app.py) validates the request. A request ID prevents a late response from taking over a different step.
2. [The recipe engine](../engine.py) handles steps, quantities, exclusions and clear texture language. It checks for some safety questions before model routing. When the meaning is unclear, the guide may ask a question or decline.
3. [The tool controller](../agent.py) limits each eligible turn to three calls. It offers a subset of inspection, recipe search, measurement and two texture fixes. [Qwen](../local_model.py) chooses a name under a grammar. The controller enforces a measurement for numeric excess claims before considering a change. An incompatible texture action is replaced by the supported one. The trace records tool names, observations and rejections.
4. The calculator distinguishes totals from extra amounts and converts supported units. A conflicting stated recipe amount, ambiguous fraction or unsupported measure prompts a check. If 100 ml went into a 30 ml sauce, 70 ml is extra. If it went into the boiling pot, the sauce plan stays unchanged. If Parmesan is already in the sauce, the guide avoids direct heat.
5. Python builds the adjustment from recipe templates. For pasta, an excess at least as large as the original sauce water counts as large. For porridge the threshold is half the planned milk. These are prototype heuristics. The controller checks that only current or future steps change. Browser state holds up to twelve undo snapshots. A fresh cook resets the recipe.

This is bounded tool selection. The model has no write access to the recipe, database, terminal or network. The engine controls arithmetic and edits. Its rule path can still run when either model is absent.

## How a question gets a source

[Retrieval](../retrieval.py) filters candidates to the active recipe. SQLite FTS5 uses Porter stemming and BM25 weights of 3 for titles, 2 for keywords and 1 for bodies. Relevance is the negated SQLite BM25 value.

[MiniLM](../semantic.py) tokenises each note with its title and keywords. The ONNX encoder runs on CPU, averages token embeddings with a padding mask and normalises the result. Each 384-dimensional vector is cached in memory. A dot product with the normalised query gives cosine similarity. At this scale an exhaustive scan is easy to audit.

Hybrid ranking adds a bounded keyword bonus to the cosine score. The fixed denominator floor limits the influence of very common words.

```python
score = cosine + 0.30 * keyword_score / max(2.0, best_keyword_score)
```

A weak match may lead to an unsupported response. The thresholds are heuristics. For a supported explanation, the top note supplies the answer grammar. The local language model can select a sentence or combine two sentences from that note. A wording and concept check can replace its choice with the source. Wrong retrieval can still lead to an irrelevant answer.

## How the data is built

- [Recipe JSON](../data/inputs/recipes.json) supplies the two base recipes, ingredients, steps and 11 notes. [CSV](../data/inputs/notes.csv) supplies 14 additional technique notes.
- [The import](../etl.py) standardises names and measurement units, checks the liquid target against the ingredients, validates step references and builds a fresh in-memory [SQLite schema](../data/schema.sql) at startup. Each input’s SHA-256 digest is recorded.
- Invalid core recipe data aborts the transaction. Identical supplementary notes are skipped. Conflicts and malformed notes are excluded from the index and logged in the audit. A separate export creates a standalone database without overwriting an existing file.
- [The benchmark](../benchmark.py) embeds the ranking results, dialogue checks and import audit in a [snapshot](../web/benchmark.js). The dashboard shows this saved run until it is rebuilt. Live comparisons do not modify the recorded results. The [portable build](../tools/portable.py) embeds the dashboard, recipe images and precomputed recovery options in one HTML file.

## Limits

The guide assumes two specific four-step recipes. Adding a new recipe needs new step templates and adjustment rules. The parser is English-only and may misread negations, multiple errors or unclear quantities. A later adjustment can replace a previous one. Keyword filters cannot identify every safety question. The system cannot determine whether food is safe to eat. It is intended for local demonstrations.
