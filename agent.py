"""Bounded tool selection. Only the browser's Apply button commits a proposal."""

import re

import local_model
from engine import (
    measurement_prompt,
    parse,
    plan,
    quantity,
    reply,
    source,
    texture_question,
    unsupported,
)
from retrieval import ranked
from store import recipe


def method_name(ranks):
    return "Hybrid" if ranks and ranks[0]["cosine"] is not None else "Keyword"


def checked(result, s):
    if result.get("updates") and not all(
        s.step <= k < 4 and len(pair) == 2 and all(pair)
        for k, pair in result["updates"].items()
    ):
        raise ValueError("Invalid future step proposal")
    return result


def assist(s, use_model=True):
    q = s.message.strip().lower().replace("’", "'")
    trace = []

    def log(tool, info, actor="Rule", attempt=None):
        entry = dict(tool=tool, info=info, actor=actor)
        if attempt:
            entry["blocked"] = attempt
        trace.append(entry)

    def finish(out):
        if out["kind"] == "plan":
            log(
                "preview",
                "Review steps "
                + ", ".join(str(k + 1) for k in out["updates"])
                + " before applying.",
            )
        return checked(dict(**out, trace=trace), s)

    parsed = parse(s)
    if isinstance(parsed, dict):
        log(parsed["kind"], "Handled directly before model routing.")
        return finish(parsed)
    r = recipe(s.recipe, s.servings)
    if s.pending:
        log("resume", "Continued the previous clarification with the stored quantity.")
        return finish(plan(s, r, parsed))

    # A note is evidence for an explanation or texture triage, never a licence to invent a number.
    question = bool(
        re.search(
            r"^(why|when|how|what|which|where|explain|does|is|do|should|will|can|isn.t|could)\b|\?$",
            q,
        )
    )
    if parsed is None and re.search(r"how (much|many)|quantity|amount|grams of", q):
        return finish(unsupported())
    if parsed is None:
        hits = ranked(s.recipe, q)
        if not hits:
            return finish(unsupported())
        top = hits[0]
        sim = top["cosine"]
        log(
            "reference",
            method_name(hits)
            + " · "
            + top["title"]
            + (f" · cosine {sim:.2f}" if sim is not None else ""),
        )
        if sim is not None and (sim < 0.20 or (not top["keyword"] and sim < 0.34)):
            return finish(unsupported())
        if not question:
            if top["title"].startswith(("Thin ", "Thick ")) or re.search(
                r"\b(texture|consistency|gloppy|dense|pour|flows?|spread|sloppy|soupy)\b",
                q,
            ):
                return finish(texture_question())
            return finish(unsupported())
        text, mode = (
            local_model.explain(q, top["body"])
            if use_model
            else (top["body"], "source")
        )
        log(
            "explain",
            {
                "source": "Quoted the source.",
                "guard": "Returned the source after validation.",
                "qwen": "Generated within the retrieved sentences.",
            }[mode],
            "Qwen" if mode == "qwen" else "Rule",
        )
        return finish(
            reply(
                "note",
                text,
                mode=mode,
                sources=[source(top["title"], top["body"])],
                matches=[x["title"] for x in hits[:3]],
            )
        )

    # Explicit constraints protect against opposite actions, invented quantities and loops.
    issue = parsed
    if issue.location == "pot":
        return finish(plan(s, r, issue))
    need_math = issue.kind == "thin" and bool(
        re.search(
            r"\d|[¼½¾]|twice|double|triple|spoon|tbsp|tsp|ounce|cup|pint|gallon|lit(re|er)|\bml\b",
            q,
        )
    )
    context = [f"Step {s.step + 1}"]
    used = set()
    desired = "fix_" + issue.kind
    evidence = None
    for turn in range(3):
        offered = ["fix_thin", "fix_thick"]
        if need_math:
            offered = ["measure", "reference"]
        elif not evidence:
            offered.append("reference")
        if "inspect" not in used and turn == 0:
            offered.append("inspect")
        offered = [n for n in offered if n not in used]
        if need_math and turn >= 1:
            offered = ["measure"]
        if turn == 2:
            offered = ["fix_thin", "fix_thick"]
        suggestion = None
        if use_model and len(offered) > 1:
            suggestion = local_model.select_tool(q, " | ".join(context), offered)
        default = "measure" if need_math else desired
        tool = suggestion or default
        bad = tool not in offered or (
            tool in ("fix_thick", "fix_thin") and tool != desired
        )
        if bad:
            tool = default
        actor = "Guard" if bad else "Qwen" if suggestion else "Rule"
        blocked = suggestion if bad else None
        used.add(tool)
        if tool == "inspect":
            observed = f"{r['steps'][s.step][0]} · recipe calls for {r['target']} ml of {r['liquid']}."
        elif tool == "measure":
            delta = quantity(q, r["target"])
            if delta == "check" or delta is None:
                log(
                    "measure",
                    "Could not convert the amount unambiguously.",
                    actor,
                    blocked,
                )
                return finish(measurement_prompt(s.recipe))
            issue.delta = delta
            observed = f"Result: excess liquid. {r['target'] + delta:g} ml − {r['target']} ml = {delta:g} ml extra."
            need_math = False
        elif tool == "reference":
            evidence = ranked(s.recipe, q)
            observed = (
                method_name(evidence)
                + " · "
                + (evidence[0]["title"] if evidence else "no supporting note")
            )
        else:
            log(
                tool,
                "Matched the reported texture and the current cooking step.",
                actor,
                blocked,
            )
            result = plan(s, r, issue)
            if result["kind"] == "clarify":
                log("clarify", result["text"])
            return finish(result)
        context.append(observed)
        log(tool, observed, actor, blocked)
    raise RuntimeError("Tool budget exhausted")
