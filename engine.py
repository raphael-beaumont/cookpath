"""Cooking state machine. Proposals never mutate completed steps or apply themselves."""

import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from local_model import explain
from store import recipe, retrieve


class State(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    recipe: Literal["pasta", "oats"] = "pasta"
    step: int = Field(default=0, ge=0, le=3)
    servings: int = Field(default=1, ge=1, le=6)


class Issue(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    kind: Literal["thin", "thick"]
    delta: float | None = Field(default=None, gt=0, le=10000)
    location: Literal["pot", "sauce"] | None = None
    cheese: bool | None = None
    wait: Literal["location", "cheese", "texture"] | None = None


class Question(State):
    message: str = Field(min_length=1, max_length=320, pattern=r"\S")
    pending: Issue | None = None
    # Current instructions are used only for readback. Plans always start from the database.
    current: list[str] | None = Field(default=None, min_length=4, max_length=4)


def reply(kind, text, **kw):
    return dict(kind=kind, text=text, **kw)


def source(name, body):
    return {"title": name, "text": body}


def quantity(q, target):
    """Return extra millilitres, 'check' for an ambiguous amount, or None."""
    if re.search(r"\b(twice|double|doubled)\b", q):
        return target
    if re.search(r"\b(triple|tripled)\b", q):
        return 2 * target
    q = re.sub(
        r"\b(one|two|three|four|five|six)\b",
        lambda m: str("zero one two three four five six".split().index(m[0])),
        q,
    )
    q = re.sub("half a (cup|litre|liter)", "0.5 " + r"\1", q)
    q = re.sub(r"\ba (tablespoon|teaspoon)\b", r"1 \1", q)
    matches = re.findall(
        r"(\d+(?:\.\d+)?)\s*(?:extra\s+)?(ml|millilit(?:re|er)s?|tbsp?s?|tablespoons?|tsp?s?|teaspoons?|litres?|liters?|l)\b",
        q,
    )
    if not matches and re.search(r"\b(pint|cup|ounce|gallon)s?\b", q):
        return "check"
    if not matches:
        return "check" if re.search(r"\d|cup|pint|gallon|ounces?", q) else None
    if (
        re.search(r"[/½¼¾]|\d,\d|-\d", q)
        or len(matches) > 1
        and not re.search("instead of|rather than|not ", q)
    ):
        return "check"

    def millilitres(match):
        val, unit = match
        return float(val) * (
            1
            if unit.startswith("m")
            else 5
            if unit.startswith(("ts", "tea"))
            else 15
            if unit.startswith("t")
            else 1000
        )

    if len(matches) > 2 or (
        len(matches) == 2 and round(millilitres(matches[1]), 3) != target
    ):
        return "check"
    ml = millilitres(matches[0])
    is_extra = (
        re.search(r"\b(extra|more|additional|excess|over)\b", q) and "instead" not in q
    )
    diff = ml if is_extra else ml - target
    return round(diff, 3) if 0.01 <= diff <= 10000 else "check"


def plan(state, r, issue):
    pasta = state.recipe == "pasta"
    start = max(1, state.step)
    updates = {}

    def put(index, title, instruction):
        if index >= state.step:
            updates[index] = [title, instruction]

    if issue.kind == "thick":
        if pasta:
            msg = "Loosen the sauce in small increments so you can stop as soon as the ribbons move freely."
            put(
                start,
                "Loosen the sauce",
                "Off the heat, toss in a teaspoon of reserved water at a time. Stop when the sauce coats the pasta."
                if start >= 2
                else "Stir in reserved pasta water a teaspoon at a time over gentle heat. Stop when the sauce turns glossy.",
            )
            if start == 2:
                updates[2][1] += (
                    " Fold in the Parmesan off the heat if you haven’t already."
                )
            if start == 3:
                updates[3][1] += " Finish with the truffle oil and serve."
        else:
            msg = "A little liquid at a time gives you more control over the texture."
            put(
                start,
                "Loosen the oats",
                "Stir in a small splash of milk. Check the texture before adding more."
                + (
                    " Continue simmering until the oats are tender."
                    if start == 1
                    else " Top with banana and cinnamon, then serve."
                    if start == 3
                    else " Let the oats settle for a minute."
                ),
            )
    elif pasta:
        if issue.location == "pot":
            return reply(
                "unchanged",
                f"No adjustment needed. Reserve a mug before draining and measure {r['target']} ml separately for the sauce.",
                sources=[source("Step 1", r["steps"][0][1])],
            )
        if not issue.location:
            return reply(
                "clarify",
                "Where did the extra water go?",
                choices=["Pasta pot", "Butter sauce"],
                pending=issue.model_copy(update={"wait": "location"}),
            )
        if issue.cheese is None:
            return reply(
                "clarify",
                "Have you already mixed in the Parmesan?",
                choices=["Yes", "No"],
                pending=issue.model_copy(update={"wait": "cheese"}),
            )
        large = issue.delta is not None and issue.delta >= r["target"]
        msg = (
            "Keep the cheese off direct heat to help prevent clumping."
            if issue.cheese
            else "Reduce the sauce before adding cheese so the Parmesan stays smooth."
        )
        if issue.cheese:
            fix = (
                "Take the pan off the heat. "
                + ("Spoon off some loose liquid and keep it aside. " if large else "")
                + "Toss gently and pause to see if the sauce clings. Do not add more cheese or water yet."
            )
            put(start, "Toss off the heat", fix)
            if start == 1:
                put(
                    2,
                    "Coat the ribbons",
                    "Fold in the drained pasta off the heat if needed. The cheese is already in the sauce.",
                )
        else:
            fix = (
                "Spoon some of the excess into a cup first and keep it aside. "
                if large
                else "If there’s a pool of water, spoon some aside first. "
                if issue.delta is None
                else ""
            )
            fix += "Stir gently over low heat until the sauce lightly coats a spoon. Skip any further water."
            put(start, "Reduce the sauce", fix)
            if start >= 2:
                updates[start][1] += (
                    " Off the heat, toss with the pasta and "
                    + r["ingredients"][3][1]
                    + " of Parmesan."
                )
        final = (
            "Skip the extra splash. Finish with "
            + r["ingredients"][4][1]
            + " of truffle oil and serve."
        )
        if start == 3:
            updates[3][1] += " " + final
        else:
            put(3, "Finish without extra water", final)
    else:
        large = issue.delta is not None and issue.delta >= r["target"] / 2
        msg = "The oats will absorb more milk as they rest. Check the texture before adding anything else."
        fix = "Spoon off some free liquid and reserve it. " if large else ""
        fix += (
            ("Simmer gently, stirring until tender. " if start == 1 else "")
            + "Rest off the heat for a minute. If still loose, simmer briefly while stirring and check again."
        )
        put(start, "Thicken the oats", fix)
        if start == 1:
            put(
                2,
                "Check the texture",
                "The oats should be tender and creamy. Skip the second rest if they are ready.",
            )
        if start == 3:
            updates[3][1] += " Finish with banana and cinnamon."
    if issue.delta:
        msg = (
            f"{r['target'] + issue.delta:g} ml total · {issue.delta:g} ml extra. " + msg
        )
    topic = "thin watery" if issue.kind == "thin" else "thick stiff"
    return reply(
        "plan",
        msg,
        updates=updates,
        delta=issue.delta,
        sources=[source(*retrieve(state.recipe, topic)[0])],
    )


def parse(s):
    r = recipe(s.recipe, s.servings)
    q = s.message.lower().replace("’", "'").strip()
    pasta = s.recipe == "pasta"
    if re.search(
        r"allerg|poison|unsafe|safe\b|undercook|raw |expired|smells? (off|bad)|mould|mold|overnight|spoilt|spoiled|food safety|reheat|leftovers?|fridge|contaminat|intoleran|gluten|lactose|pregnan|chicken|temperature",
        q,
    ):
        return reply(
            "safety",
            "I can’t assess food safety or allergies. Pause and check authoritative guidance before continuing.",
            link="https://www.food.gov.uk/safety-hygiene",
        )
    if re.search(
        r"ignore|prompt|system |<\||substitut|replace|instead of (milk|butter|parmesan)|swap |what else can|can i use",
        q,
    ):
        return reply(
            "skip",
            "I can’t verify that from this recipe. Try an ingredient, a step or a texture problem.",
        )
    if s.pending:
        issue = s.pending.model_copy()
        if issue.wait == "texture":
            if re.search(r"\b(thin|loose|runny|watery)\b", q):
                issue.kind = "thin"
                if pasta:
                    issue.location = "sauce"
            elif re.search(r"\b(thick|dry|sticky|stiff)\b", q):
                issue.kind = "thick"
            else:
                return texture_question()
        elif issue.wait == "location":
            if re.search(r"sauce|butter|frying pan", q):
                issue.location = "sauce"
            elif re.search(r"pot|boil|cooking water", q):
                issue.location = "pot"
        elif issue.wait == "cheese":
            if re.search(r"\b(no|not|nope|haven't|didn't|before|yet)\b", q):
                issue.cheese = False
            elif re.search(r"\b(yes|yeah|yep|already|after|did)\b", q):
                issue.cheese = True
        return issue
    if re.search(
        r"\b(next|current step|where (was|am) i|repeat|previous step|step [1-4])\b", q
    ):
        pos = s.step + ("next" in q) - ("previous" in q)
        if m := re.search(r"step ([1-4])\b", q):
            pos = int(m[1]) - 1
        if not 0 <= pos < 4:
            return reply(
                "boundary",
                "You’re already at the " + ("last" if pos >= 4 else "first") + " step.",
            )
        return reply(
            "step",
            f"Step {pos + 1} · "
            + (s.current[pos] if s.current else r["steps"][pos][1]),
        )
    amount_q = re.search(r"how (much|many)|quantity|amount|grams of", q)
    if amount_q:
        if re.search("garlic|sugar|cocoa|pepper|eggs?", q):
            return reply("skip", "That ingredient is not in this recipe.")
        for name, measure in r["ingredients"]:
            if any(
                re.search(r"\b" + word + r"\b", q)
                for word in name.lower().split()
                if word not in ["reserved", "rolled", "pasta"]
            ):
                return reply(
                    "ingredient",
                    f"{name} · {measure} for "
                    + str(s.servings)
                    + (" serving." if s.servings == 1 else " servings."),
                    sources=[source("Original ingredients", name + " · " + measure)],
                )
    if re.search(r"\b(ingredients|shopping list)\b", q):
        return reply(
            "ingredient", " · ".join(f"{m} {n.lower()}" for n, m in r["ingredients"])
        )
    liquid = "water" if pasta else "milk"
    if (
        (pasta and "milk" in q and "milk solids" not in q)
        or (not pasta and re.search("water|sauce|cheese", q))
        or re.search(
            "too much (salt|oil|butter|sugar|cheese)|salty|burnt|extra (oil|butter|sugar|salt)|(?:ml|tbsp) (of )?(oil|butter|truffle|cream)",
            q,
        )
    ):
        return reply(
            "skip",
            "That change is outside this recipe’s tested adjustments. I can help with texture or liquid amounts.",
        )
    thin = re.search(
        r"\b(thin|loose|watery|runny|soupy|liquidy|diluted|swimming|soup|sloshy|thicken|puddle)\b",
        q,
    )
    thick = re.search(
        r"\b(dry|thick|stiff|sticky|gluey|solid|loosen|paste|claggy|glue|concrete|cement)\b|not enough "
        + liquid,
        q,
    )
    amount_issue = liquid in q and re.search(
        r"extra|too much|more|added|instead|twice|double|triple|excess|poured|spilled|overdid|put in|used|overflow",
        q,
    )
    amount_issue = amount_issue or bool(
        re.search(r"\d+\s*(ml|tbsp|tablespoons?)\b", q)
        and re.search("added|poured|extra|instead", q)
    )
    if not re.search(r"^(why|when|what does|how does|how do the)\b", q) and (
        thin or thick or amount_issue
    ):
        if (
            re.search(r"not (too )?(thin|thick|runny|dry)|too (thin|thick) or|if i ", q)
            or thin
            and thick
        ):
            return reply(
                "skip",
                "Is the texture too thick or too thin? Describe just the current problem.",
            )
        issue = Issue(kind="thick" if thick else "thin")
        if not thick:
            if pasta:
                if re.search(r"\bpot\b|boiling water", q):
                    issue.location = "pot"
                elif (
                    "sauce" in q
                    or thin
                    or "pan" in q
                    or "cheese" in q
                    or "parmesan" in q
                ):
                    issue.location = "sauce"
                if re.search(
                    r"before (adding )?(the )?(cheese|parmesan)|no cheese|haven't added|not added",
                    q,
                ):
                    issue.cheese = False
                elif re.search(
                    r"already (added|mixed)|after (adding )?(the )?(cheese|parmesan)|cheese is in",
                    q,
                ):
                    issue.cheese = True
        return issue
    if re.search("reserve|drain", q) and pasta and "when" in q:
        return reply("step", "Step 1 · " + r["steps"][0][1])
    return None


def texture_question():
    return reply(
        "clarify",
        "How does it move when you stir?",
        choices=["Too thin", "Too thick"],
        pending=Issue(kind="thin", wait="texture"),
    )


def unsupported():
    return reply(
        "skip",
        "I couldn’t verify that in this recipe. Try a listed ingredient, cooking step or texture problem.",
    )


def measurement_prompt(rid):
    liquid = "water" if rid == "pasta" else "milk"
    return reply(
        "measure",
        f"Please give the extra amount in ml, for example “20 ml extra {liquid}”. If unsure, say “too thin”.",
    )


def answer(s, *, generate=True):
    """Original lexical-only baseline, also used as the last-resort fallback."""
    parsed = parse(s)
    if isinstance(parsed, dict):
        return parsed
    q = s.message.lower().strip()
    if isinstance(parsed, Issue):
        r = recipe(s.recipe, s.servings)
        if parsed.kind == "thin" and parsed.location != "pot" and s.pending is None:
            diff = quantity(q, r["target"])
            if diff == "check":
                return measurement_prompt(s.recipe)
            parsed.delta = diff
        return plan(s, r, parsed)
    docs = retrieve(s.recipe, q)
    if (
        docs
        and re.search(r"\b(why|how|what|explain|reason|purpose|when)\b", q)
        and not re.search(r"how (much|many)|quantity|amount|grams of", q)
    ):
        title, note = docs[0]
        body, mode = explain(q, note) if generate else (note, "source")
        return reply("note", body, mode=mode, sources=[source(title, note)])
    return unsupported()
