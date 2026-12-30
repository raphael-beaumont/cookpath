"""Load benchmark artifacts into a temporary SQLite database and compare both runs."""

import json
import sqlite3
import statistics
from pathlib import Path


class Median:
    def __init__(self):
        self.items = []

    def step(self, value):
        self.items.append(value)

    def finalize(self):
        return statistics.median(self.items)


root = Path(__file__).resolve().parents[1]
con = sqlite3.connect(":memory:")
con.create_aggregate("median", 1, Median)
con.executescript("""
CREATE TABLE cases (
 id INTEGER PRIMARY KEY, recipe TEXT NOT NULL, prompt TEXT NOT NULL, expected TEXT NOT NULL
);
CREATE TABLE observations (
 run TEXT, case_id INTEGER REFERENCES cases(id), actual TEXT, passed INTEGER,
 mode TEXT, elapsed_ms REAL, PRIMARY KEY(run,case_id)
);
PRAGMA foreign_keys = ON;
""")
for run in ["baseline", "evaluation"]:
    rows = json.loads((root / "docs" / f"{run}.json").read_text(encoding="utf8"))
    with con:
        for r in rows:
            case = (r["id"], r["recipe"], r["dialogue"], r["kind"])
            if run == "baseline":
                con.execute("INSERT INTO cases VALUES(?,?,?,?)", case)
            elif (
                con.execute("SELECT * FROM cases WHERE id=?", (r["id"],)).fetchone()
                != case
            ):
                raise ValueError("The case sets differ. Regenerate both reports.")
            con.execute(
                "INSERT INTO observations VALUES(?,?,?,?,?,?)",
                (run, r["id"], r["actual"], r["passed"], r["mode"], r["elapsed_ms"]),
            )
if len(rows) != con.execute("SELECT count(*) FROM cases").fetchone()[0]:
    raise ValueError("Missing evaluation rows")
for query in (root / "data/analysis.sql").read_text(encoding="utf8").split(";"):
    if query.strip():
        table = con.execute(query)
        print(" | ".join(c[0] for c in table.description))
        for record in table:
            print(" | ".join(map(str, record)))
        print()


# Keep the selector's own error count separate from the final dialogue score.
print("Tool routing | model choices | intercepted | dialogues passed | tool median ms")
for label, filename in (("letters", "selector-v1.json"), ("names", "evaluation.json")):
    sample = json.loads((root / "docs" / filename).read_text(encoding="utf8"))
    if [x["dialogue"] for x in sample] != [x["dialogue"] for x in rows]:
        raise ValueError("Routing comparison requires the same dialogue set")
    calls = [
        item
        for x in sample
        for item in x["trace"]
        if item["actor"] in ("Qwen", "Guard") and item["tool"] != "explain"
    ]
    median = statistics.median(x["elapsed_ms"] for x in sample if x["mode"] == "tools")
    print(
        label,
        len(calls),
        sum("blocked" in x for x in calls),
        sum(x["passed"] for x in sample),
        round(median, 2),
        sep=" | ",
    )
