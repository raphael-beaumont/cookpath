"""Validate raw recipe JSON and CSV notes, then load a new SQLite snapshot."""

import argparse
import csv
import hashlib
import json
import re
import sqlite3
import unicodedata
from decimal import Decimal, InvalidOperation
from pathlib import Path
from string import Formatter

ROOT = Path(__file__).resolve().parent
INPUT = ROOT / "data/inputs"
UNITS = {}
for aliases, unit, factor in [
    ("g gram grams gramme grammes", "g", 1),
    ("kg kilogram kilograms", "g", 1000),
    ("millilitre milliliter milliliters millilitres ml", "ml", 1),
    ("litre litres liter liters l", "ml", 1000),
    ("tbsp tablespoon tablespoons", "ml", 15),
    ("tsp teaspoon teaspoons", "ml", 5),
    ("each item count", "", 1),
    ("drizzle drizzles", "drizzle", 1),
    ("pinch pinches", "pinch", 1),
]:
    for token in aliases.split():
        UNITS[token] = (unit, factor)
UNITS[""] = ("", 1)
ALIASES = {
    "parmigiano reggiano": "Parmesan",
    "porridge oats": "Rolled oats",
    "rolled oat flakes": "Rolled oats",
}


def clean(value):
    if not isinstance(value, str):
        raise ValueError("Missing text field")
    word = " ".join(unicodedata.normalize("NFKC", value).split())
    if not word or len(word) > 1200 or "\x00" in word:
        raise ValueError("Empty or invalid text field")
    return word


def normalise(ingredient):
    title, qty, unit = ingredient
    name = clean(title)
    name = ALIASES.get(name.casefold(), name)
    key = unit.strip().casefold()
    if key not in UNITS:
        raise ValueError(f"Unknown unit {unit!r}")
    measure, factor = UNITS[key]
    try:
        value = Decimal(str(qty).strip())
    except InvalidOperation as exc:
        raise ValueError("Invalid quantity") from exc
    if not value.is_finite() or not Decimal("0.000001") <= value <= 1000000:
        raise ValueError("Invalid quantity")
    return name, float(value * factor), measure


def extract(inputs):
    # Duplicate recipe keys in JSON must not silently overwrite one another.
    def unique(pairs):
        d = dict(pairs)
        if len(d) != len(pairs):
            raise ValueError("Duplicate JSON key")
        return d

    raw = json.loads(
        (inputs / "recipes.json").read_text(encoding="utf-8-sig"),
        object_pairs_hook=unique,
    )
    if not raw:
        raise ValueError("Recipe feed is empty")
    with (inputs / "notes.csv").open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        if reader.fieldnames != ["recipe", "title", "keywords", "body"]:
            raise ValueError("Invalid notes columns")
        return raw, list(reader)


def database(inputs=INPUT):
    inputs = Path(inputs)
    raw, extras = extract(inputs)
    con = sqlite3.connect(":memory:", check_same_thread=False)
    con.executescript((ROOT / "data/schema.sql").read_text(encoding="utf8"))

    def event(src, row, status, before, after):
        con.execute(
            "INSERT INTO import_event VALUES(?,?,?,?,?)",
            (src, row, status, before, after),
        )

    def load_note(rid, fields):
        title, keys, body = map(clean, fields)
        if len(body) > 480:
            raise ValueError("Note exceeds 480 characters")
        i = con.execute(
            "SELECT count(*) FROM notes WHERE recipe_id=?", (rid,)
        ).fetchone()[0]
        con.execute("INSERT INTO notes VALUES(?,?,?,?,?)", (rid, i, title, keys, body))

    with con:
        for filename in ["recipes.json", "notes.csv"]:
            con.execute(
                "INSERT INTO manifest VALUES(?,?)",
                (
                    filename,
                    hashlib.sha256((inputs / filename).read_bytes()).hexdigest(),
                ),
            )
        for rid, r in raw.items():
            if not re.fullmatch("[a-z][a-z0-9_-]{0,40}", rid):
                raise ValueError("Invalid recipe id")
            if len(r["steps"]) != 4 or not r["ingredients"] or not r["notes"]:
                raise ValueError("Incomplete recipe")
            if type(r["target"]) is not int or r["target"] <= 0:
                raise ValueError("Invalid target")
            con.execute(
                "INSERT INTO recipe VALUES (?,?,?,?,?)",
                (
                    rid,
                    clean(r["name"]),
                    clean(r["time"]),
                    clean(r["liquid"]),
                    r["target"],
                ),
            )
            ingredient_rows = []
            for i, source in enumerate(r["ingredients"]):
                row = normalise(source)
                ingredient_rows.append(row)
                con.execute("INSERT INTO ingredients VALUES(?,?,?,?,?)", (rid, i, *row))
                before = " ".join(map(str, source)).strip()
                after = f"{row[0]} {row[1]:g} {row[2]}".strip()
                if before != after or source[0] != row[0]:
                    event("recipes.json", f"{rid}.{i + 1}", "normalised", before, after)
            if not any(
                name.casefold().endswith(clean(r["liquid"]).casefold())
                and unit == "ml"
                and amount == r["target"]
                for name, amount, unit in ingredient_rows
            ):
                raise ValueError(f"{rid} liquid target does not match ingredients")
            for i, fields in enumerate(r["steps"]):
                name, text = map(clean, fields)
                for _, placeholder, spec, conv in Formatter().parse(text):
                    if placeholder is not None and (
                        not placeholder.isdecimal()
                        or int(placeholder) >= len(ingredient_rows)
                        or spec
                        or conv
                    ):
                        raise ValueError(
                            f"Invalid ingredient reference in {rid}, step {i + 1}"
                        )
                con.execute("INSERT INTO steps VALUES(?,?,?,?)", (rid, i, name, text))
            for fields in r["notes"]:
                load_note(rid, fields)
        # A malformed supplementary note is quarantined. Invalid core data aborts the import.
        for index, item in enumerate(extras, 2):
            try:
                if None in item:
                    raise ValueError("Extra column")
                rid = clean(item["recipe"]).lower()
                if rid not in raw:
                    raise ValueError("Unknown recipe")
                title, keys, body = (
                    clean(item[k]) for k in ["title", "keywords", "body"]
                )
                prev = con.execute(
                    "SELECT keywords,body FROM notes WHERE recipe_id=? AND title=? COLLATE NOCASE",
                    (rid, title),
                ).fetchone()
                if prev:
                    if prev != (keys, body):
                        raise ValueError("Conflicting topic")
                    event(
                        "notes.csv", index, "duplicate", title, "Identical note skipped"
                    )
                    continue
                load_note(rid, (title, keys, body))
                event("notes.csv", index, "loaded", rid, title)
            except ValueError as e:
                event(
                    "notes.csv",
                    index,
                    "rejected",
                    str(item.get("title") or "")[:80],
                    str(e),
                )
        con.execute(
            "INSERT INTO search SELECT recipe_id,position,title,keywords,body FROM notes"
        )
        if con.execute("PRAGMA foreign_key_check").fetchall():
            raise ValueError("Broken references")
    return con


def report(con):
    counts = {
        t: con.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
        for t in ["recipe", "ingredients", "steps", "notes", "search"]
    }
    events = [
        dict(zip(("source", "row", "status", "before", "after"), row))
        for row in con.execute("SELECT * FROM import_event ORDER BY rowid")
    ]
    return {
        "counts": counts,
        "events": events,
        "files": dict(con.execute("SELECT * FROM manifest")),
    }


def export(inputs, output):
    con = database(inputs)
    # Do not overwrite existing databases or leave a partial snapshot after a failed backup.
    output = Path(output)
    try:
        output.touch(exist_ok=False)
    except Exception:
        con.close()
        raise
    try:
        target = sqlite3.connect(output)
        try:
            con.backup(target)
        finally:
            target.close()
        return report(con)
    except Exception:
        output.unlink()
        raise
    finally:
        con.close()


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("--inputs", type=Path, default=INPUT)
    cli.add_argument("--output", type=Path, default=ROOT / "cookpath.sqlite")
    args = cli.parse_args()
    print(json.dumps(export(args.inputs, args.output), indent=2, ensure_ascii=False))
