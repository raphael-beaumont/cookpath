"""Run labelled dialogues. Use --model to include actual llama.cpp calls."""

import argparse
import csv
import json
import statistics
import time

from agent import assist
from engine import Question, answer
from local_model import supported
from store import ROOT

# For explanation cases, test the returned wording as well as the retrieved title.
CONCEPTS = {
    63: ("loosen", "bind"),
    64: ("heat",),
    65: ("aroma",),
    66: ("scorch",),
    67: ("absorb", "thicker"),
    68: ("intact",),
    69: ("clump",),
    70: ("starch",),
    71: ("absorb", "thicker"),
    72: ("dilute", "evaporate"),
}


def run(model=False, full=False):
    records = []
    with open(ROOT / "data/cases.tsv", encoding="utf8") as file:
        for i, row in enumerate(csv.DictReader(file, delimiter="\t"), 1):
            pos = int(row["step"]) - 1
            pending = None
            trace = []
            t = time.perf_counter()
            for q in row["dialogue"].split("|"):
                question = Question(
                    recipe=row["recipe"],
                    message=q,
                    pending=pending,
                    step=pos,
                    servings=int(row["servings"]),
                )
                result = (
                    assist(question, use_model=model)
                    if full or model
                    else answer(question, generate=False)
                )
                trace.extend(result.get("trace", []))
                pending = result.get("pending")
            ms = (time.perf_counter() - t) * 1000
            updates = result.get("updates", {})
            response = (
                result["text"]
                + " "
                + " ".join(" ".join(pair) for pair in updates.values())
            )
            mode = result.get("mode", "rules")
            if mode == "rules" and any(t["actor"] in ("Qwen", "Guard") for t in trace):
                mode = "tools"
            evidence = True
            if result["kind"] == "note":
                src = result["sources"][0]
                response = src["title"]
                evidence = (
                    supported(result["text"], src["text"])
                    if mode == "qwen"
                    else result["text"] == src["text"]
                )
                evidence = evidence and any(
                    t in result["text"].lower() for t in CONCEPTS.get(i, ("",))
                )
            ok = (
                row["kind"] == result["kind"]
                and row["check"].lower() in response.lower()
                and all(pos <= k < 4 for k in updates)
                and evidence
            )
            record = dict(
                id=i,
                **row,
                actual=result["kind"],
                mode=mode,
                passed=ok,
                elapsed_ms=round(ms, 3),
                output=result["text"],
                updates=updates,
                trace=trace,
            )
            records.append(record)
            if not ok:
                print("Mismatch", i, q, result)
    return records


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--model", action="store_true")
    p.add_argument("--save", action="store_true")
    args = p.parse_args()
    results = run(args.model)
    passes = sum(r["passed"] for r in results)
    print(f"{passes}/{len(results)} checks passed")
    for mode in ["rules", "tools", "qwen", "guard", "source"]:
        group = [r["elapsed_ms"] for r in results if r["mode"] == mode]
        if group:
            print(mode, len(group), "median ms", round(statistics.median(group), 2))
    if args.save:
        path = ROOT / "docs" / ("evaluation.json" if args.model else "baseline.json")
        path.write_text(
            json.dumps(results, indent=2, ensure_ascii=False), encoding="utf8"
        )
    if args.model and not any(r["mode"] == "qwen" for r in results):
        raise SystemExit("No accepted model answers. Check the model and runtime.")
    if passes != len(results):
        raise SystemExit(1)
