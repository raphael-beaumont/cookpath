"""Three search methods on the same corpus. Never return a note from a different recipe."""

import re
from threading import Lock
from time import perf_counter

from semantic import encoder
from store import STOP, db


def documents(rid):
    return db.execute(
        "SELECT position,title,keywords,body FROM notes WHERE recipe_id=? ORDER BY position",
        (rid,),
    ).fetchall()


def lexical(rid, q):
    terms = sorted(set(re.findall("[a-z]{2,}", q.lower())) - STOP)
    if not terms:
        return {}
    query = " OR ".join('"' + w + '"' for w in terms)
    return dict(
        db.execute(
            """SELECT position, -bm25(search,0,0,3,2,1) AS relevance
        FROM search WHERE search MATCH ? AND recipe_id=? ORDER BY relevance DESC,position""",
            (query, rid),
        )
    )


_indices = {}
_guard = Lock()


def index(rid):
    model = encoder()
    if model is None:
        return None
    with _guard:
        if rid not in _indices:
            rows = documents(rid)
            texts = [f"{name}. {body} {keys}" for _, name, keys, body in rows]
            _indices[rid] = model.encode(texts)
        return _indices[rid]


def vector_scores(rid, q):
    vectors = index(rid)
    if vectors is None:
        return {}
    scores = vectors @ encoder().encode([q])[0]
    return {i: float(x) for i, x in enumerate(scores)}


def fused(lex, dense):
    if not dense:
        return lex
    if not lex:
        return dense
    # Lexical scores are query-relative. Give the rare-word match a bounded boost.
    highest = max(2.0, max(lex.values()))
    return {i: dense[i] + 0.30 * lex.get(i, 0) / highest for i in dense}


def ordered(scores):
    return sorted(scores, key=lambda i: (-scores[i], i))


def ranked(rid, q, method="hybrid"):
    if method not in ("keyword", "semantic", "hybrid"):
        raise ValueError("Unknown ranker")
    docs = documents(rid)
    lex = lexical(rid, q) if method != "semantic" else {}
    vec = vector_scores(rid, q) if method != "keyword" else {}
    scores = (
        lex if method == "keyword" else vec if method == "semantic" else fused(lex, vec)
    )
    return [
        dict(
            title=docs[i][1],
            body=docs[i][3],
            score=round(scores[i], 5),
            cosine=round(vec[i], 5) if i in vec else None,
            keyword=round(lex.get(i, 0), 5),
        )
        for i in ordered(scores)
    ]


def compare(rid, q):
    results = {}
    for method in ("keyword", "semantic", "hybrid"):
        start = perf_counter()
        rows = ranked(rid, q, method)
        ms = round(1000 * (perf_counter() - start), 3)
        results[method] = dict(
            titles=[d["title"] for d in rows[:3]], ms=ms, top=rows[0] if rows else None
        )
    return results
