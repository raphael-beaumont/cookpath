"""Rebuild the public dashboard from the authored fixtures only. No customer logs."""

import argparse
import csv
import json
import platform
import statistics
from collections import Counter

from etl import report
from evaluate import run
from local_model import available
from retrieval import compare, index
from semantic import encoder
from store import ROOT, db


def search_run():
    if encoder() is None:
        raise RuntimeError(
            "Run python semantic.py with embedding dependencies installed"
        )
    with (ROOT / "data/retrieval.tsv").open(encoding="utf8") as f:
        cases = list(csv.DictReader(f, delimiter="\t"))
    for rid in set(x["recipe"] for x in cases):
        index(rid)
        compare(rid, "warmup")  # do not count model startup or building the index
    results = []
    for item in cases:
        if not db.execute(
            "SELECT 1 FROM notes WHERE recipe_id=? AND title=?",
            (item["recipe"], item["topic"]),
        ).fetchone():
            raise ValueError("Unknown target " + item["topic"])
        groups = compare(item["recipe"], item["query"])
        results.append(
            {
                **item,
                "ranks": {
                    k: dict(titles=v["titles"], ms=v["ms"]) for k, v in groups.items()
                },
            }
        )
    for k in groups:
        print(
            k,
            sum(x["topic"] in x["ranks"][k]["titles"][:1] for x in results),
            "/",
            len(results),
            "median ms",
            statistics.median(x["ranks"][k]["ms"] for x in results),
        )
    return results


def build(reuse=False):
    search = search_run()
    paths = [ROOT / "docs" / name for name in ["baseline.json", "evaluation.json"]]
    if reuse:
        base, full = [json.loads(p.read_text(encoding="utf8")) for p in paths]
    else:
        if not available():
            raise RuntimeError(
                "Download the Qwen model before running the full benchmark"
            )
        base = run()
        full = run(True)
    if not any(r.get("trace") and r["mode"] == "qwen" for r in full):
        raise ValueError("Missing Qwen answers or trace. Run the full benchmark first.")
    if not any(r["mode"] == "tools" for r in full):
        raise ValueError("Missing model-selected tool calls")
    if [r["dialogue"] for r in base] != [r["dialogue"] for r in full]:
        raise ValueError("Case mismatch")
    for path, rows in zip(paths, [base, full]):
        path.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf8")
    data = {
        "search": search,
        "dialogues": full,
        "baseline": [
            dict(passed=r["passed"], elapsed_ms=r["elapsed_ms"]) for r in base
        ],
        "etl": report(db),
        "platform": platform.system() + " · " + platform.machine() + " · CPU",
        "corpus": [
            dict(recipe=rid, topic=title, body=text)
            for rid, title, text in db.execute(
                "SELECT recipe_id,title,body FROM notes ORDER BY recipe_id,position"
            )
        ],
    }
    out = ROOT / "web/benchmark.js"
    tmp = out.with_suffix(".part")
    tmp.write_text(
        "window.benchmark="
        + json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace(
            "<", r"\u003c"
        )
        + ";\n",
        encoding="utf8",
    )
    tmp.replace(out)
    print("Guide", sum(x["passed"] for x in full), "of", len(full))
    print(Counter(x["mode"] for x in full))
    print(
        "Tool events",
        Counter(event["actor"] for case in full for event in case["trace"]),
    )
    print("Built", out)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument(
        "--reuse-dialogues",
        action="store_true",
        help="Keep saved guide results, rerun retrieval only",
    )
    build(ap.parse_args().reuse_dialogues)
