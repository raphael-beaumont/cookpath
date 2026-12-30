"""Recipe projection and lexical search over a fresh ETL snapshot."""

import re

from etl import INPUT, ROOT, database, export

STOP = set(
    "i me you can have do a an why on into my in how to of the and does will with is so are when am should it would what this that do not".split()
)


db = database()


def amount(n, unit):
    if unit in ("drizzle", "pinch") and n > 1:
        unit += "es" if unit == "pinch" else "s"
    return f"{n:g} {unit}".strip()


def recipe(rid, servings):
    name, time, liquid, target = db.execute(
        "SELECT name, duration, liquid, target_ml FROM recipe WHERE id=?", (rid,)
    ).fetchone()
    ingredients = [
        [title, amount(n * servings, unit)]
        for title, n, unit in db.execute(
            "SELECT title,qty,unit FROM ingredients WHERE recipe_id=? ORDER BY position",
            (rid,),
        )
    ]
    steps = [
        [title, body.format(*(a[1] for a in ingredients))]
        for title, body in db.execute(
            "SELECT title,body FROM steps WHERE recipe_id=? ORDER BY position", (rid,)
        )
    ]
    return dict(
        id=rid,
        name=name,
        time=time,
        liquid=liquid,
        target=target * servings,
        ingredients=ingredients,
        steps=steps,
    )


def retrieve(rid, q):
    terms = sorted(set(re.findall("[a-z]{2,}", q.lower())) - STOP)
    if not terms:
        return []
    return db.execute(
        """SELECT title,body FROM search WHERE search MATCH ? AND recipe_id=?
        ORDER BY bm25(search,0,0,3,2,1),position LIMIT 2""",
        (" OR ".join('"' + t + '"' for t in terms), rid),
    ).fetchall()


if __name__ == "__main__":
    print(export(INPUT, ROOT / "cookpath.sqlite")["counts"])
