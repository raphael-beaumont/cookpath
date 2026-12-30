# Cookpath 2

**Raphael Beaumont** · Personal project · AI-assisted development

**What happens when a recipe stops matching what’s in the pan?** A pasta sauce needs 30 ml of water. The cook adds 100 ml. Cookpath works out the 70 ml difference, asks whether the Parmesan is already in, then previews changes to the remaining steps. Put the same water in the boiling pot and the sauce instructions stay as they were.

[Watch the 67-second walkthrough](https://github.com/raphael-beaumont/cookpath/raw/refs/heads/main/docs/Cookpath-demo.mp4) · [Read the measured results](docs/RESULTS.md) · [Explore the design](docs/DESIGN.md)

![Butter pappardelle with a single cooking step and a contextual kitchen guide](docs/cookpath.png)

## Start cooking

[Download the project ZIP](https://github.com/raphael-beaumont/cookpath/archive/refs/heads/main.zip) for the source, demo, tests and offline preview.

The standalone [Cookpath-2.html](https://github.com/raphael-beaumont/cookpath/raw/refs/heads/main/Cookpath-2.html) opens in a browser with two recipes, a small JavaScript parser, exported corrections and a recorded evaluation dashboard. For live model inference and comparison of new search queries, use the Python project.

Use 64-bit **Python 3.12** with SQLite FTS5 and a modern browser. The launcher creates a local virtual environment. Initial setup needs internet access for dependencies and any selected models. The app was tested on Linux x86-64 with Chromium.

**Windows** — Extract the entire ZIP. Open the extracted project folder and double-click **Start-Cookpath.cmd**. If the launcher cannot find Python 3.12, open a terminal in that folder and run `py -3.12 launch.py --ai`.

**macOS and Linux** — Open a terminal in the project directory and use one of these commands.

| Windows choice | Terminal command | Capabilities | Model download |
| --- | --- | --- | ---: |
| 1 | `python3.12 launch.py --ai` | MiniLM hybrid search, Qwen tool selection and source-backed explanations | ~582 MB |
| 2 | `python3.12 launch.py --search` | MiniLM hybrid search, quoted notes and rule-based corrections | ~91 MB |
| 3 | `python3.12 launch.py` | Keyword search, quoted notes and rule-based corrections | None |

Keep the terminal open. Visit [Cookpath](http://127.0.0.1:8765) if the browser does not open. Press Ctrl+C to stop. Compatible CPU wheels are required. If a model installation fails, the launcher attempts to continue with the remaining capabilities. Check the status below the question field. No API key is needed.

## A two-minute tour

1. Select **Butter pappardelle**, keep one serving and go to step 2.
2. Type “I added 100 ml of water to my sauce instead of 30 ml”. Open **How the guide responded** in the full version, then answer **No** to the Parmesan question.
3. Check the proposed changes for steps 2 and 4. Select **Apply changes**, refresh and try **Undo change**. The cook controls all edits.
4. Ask “Why reserve pasta water?” and expand the source. Switch to **Banana porridge** and try “My porridge is too thick”.
5. Open **Evaluation**. Compare the first result with the first three. Select **Inspect 11 misses** with the first-result setting. Under **Assistant**, use **Review corrections** to see a model mistake and the rule that intercepted it.
6. In **Data quality**, inspect the conversion of two tablespoons of pasta water to 30 ml. Export the recorded run as JSON.

## What changed in version 2

- **Semantic retrieval.** MiniLM encodes the active recipe’s notes and each question into 384-dimensional vectors. Cosine similarity ranks paraphrases.
- **Hybrid retrieval-augmented generation.** SQLite BM25 and vector similarity rank the same notes. For a supported explanation, the local language model selects or combines sentences from one retrieved source.
- **Tool selection.** Qwen can request inspection, measurement, reference lookup or a texture correction within a three-call limit. Python calculates quantities and builds the proposed plan. A rule can reject a conflicting choice.
- **Automated imports.** Every server start creates a fresh SQLite database from JSON and CSV, checks the recipe structure and records conversions, rejected notes and source hashes.
- **Evaluation.** The dashboard exposes individual rankings, missed questions, model corrections, dialogue outcomes, timings and import events. With MiniLM enabled, it also compares new searches live.

![Cookpath’s evaluation dashboard compares keyword, semantic and hybrid rankings](docs/evaluation.png)

Hybrid search placed the labelled note first for **64 of 75** questions. Keyword search did so for **59 of 75**. Both the original baseline and the full guide passed **72 of 72** scripted dialogue checks. These are small development sets for two recipes. The results do not establish a general accuracy gain or a real-world cooking benefit.

## Reproduce the work

After running the launcher, use the virtual environment’s interpreter. On Windows replace `python` with `.venv\Scripts\python.exe`. On macOS or Linux use `.venv/bin/python`.

```sh
python -m unittest discover -s tests -v
python etl.py --output my-snapshot.sqlite
python evaluate.py
python benchmark.py
python tools/metrics.py
python tools/portable.py Cookpath-2.html
```

The database command refuses to overwrite an existing file. The full benchmark requires both models and rewrites the current reports and dashboard. The metrics command reads saved reports and runs SQL. It also compares the earlier tool selector with the current run. The HTML builder embeds the most recent dashboard. Reload the app after rebuilding.

For browser checks, install Playwright and Chromium in the same environment.

```sh
python -m pip install playwright
python -m playwright install chromium
python tests/browser.py
```

[Local API documentation](http://127.0.0.1:8765/docs) covers recipe state, questions and live search comparison. This app binds to 127.0.0.1 and is intended for one local user.

## Scope and credits

Cookpath supports two four-step recipes, one to six servings and a limited set of English questions. It cannot see the pan, verify substitutions or assess food safety or allergies. The [Food Standards Agency](https://www.food.gov.uk/safety-hygiene) publishes food hygiene guidance.

Typed questions are processed locally. The browser saves position and accepted changes in local storage. Refreshing clears the chat. Voice features depend on the browser and may use external speech services. The evaluation contains authored examples, with no private conversation logs.

This prototype was developed with AI coding assistance from an existing voice-guided Recipe Guide concept. Recipe images were AI-generated. The original Recipe Guide is available separately under **Recipes** in the full app. Its drafts and profiles use separate browser storage. Original video files referenced by the studio were unavailable.

Model weights are downloaded separately from [sentence-transformers/all-MiniLM-L6-v2](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2) and [Qwen2.5-0.5B-Instruct GGUF](https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF) under their respective terms. Cookpath checks the file digests before loading them.
