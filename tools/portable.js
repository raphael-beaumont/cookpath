// An offline tour of the two recipes. The Python build exports the instruction
// variants. This small client routes supported examples without pretending to run Qwen.
window.offlineTour = true;
const deck = JSON.parse(document.querySelector("#deck").textContent);
function localAnswer({ message, recipe, servings, step, pending, current }) {
  const r = deck[servings].recipes.find((x) => x.id === recipe),
    pasta = recipe === "pasta";
  const q = message.trim().toLowerCase();
  const response = (text, more = {}) => ({ text, ...more });
  if (/safe|raw|allerg|poison|expired|reheat|overnight|gluten|lactose/.test(q))
    return response(
      "I can’t assess safety or allergies. Check authoritative guidance.",
      { link: "https://www.food.gov.uk/safety-hygiene" },
    );
  if (/replace|substitut|swap|ignore|instead of (butter|cheese|milk)/.test(q))
    return response("I can’t verify substitutions in this guide.");
  if (/how much|how many/.test(q)) {
    let row = r.ingredients.find(([k]) =>
      k
        .toLowerCase()
        .split(" ")
        .some(
          (w) => !["reserved", "rolled", "pasta"].includes(w) && q.includes(w),
        ),
    );
    if (row) return response(row.join(" · "));
  }
  if (/next|repeat|where was i|previous/.test(q))
    return response(
      current[
        step + Number(q.includes("next")) - Number(q.includes("previous"))
      ] || "That’s the end of the recipe.",
    );
  if (/ingredients/.test(q))
    return response(r.ingredients.map((x) => x.join(" · ")).join("\n"));
  if (!pending && /^(why|explain|when|how does)/.test(q)) {
    const tokens = q.match(/[a-z]{3,}/g) || [];
    const docs = r.notes
      .map(([title, keys, text]) => ({
        title,
        text,
        hits: tokens.filter((x) =>
          (keys + " " + title).toLowerCase().includes(x),
        ).length,
      }))
      .sort((a, b) => b.hits - a.hits);
    if (docs[0].hits)
      return response(docs[0].text, { mode: "source", sources: [docs[0]] });
  }
  const topic = pending || {
    kind: /thick|dry|stiff|sticky|glue|concrete|cement|paste/.test(q)
      ? "thick"
      : "thin",
  };
  if (!pending) {
    if (
      (!pasta && /water|sauce|cheese/.test(q)) ||
      (pasta && /milk/.test(q)) ||
      /salty|too much (butter|oil|cheese|salt)/.test(q) ||
      !/dry|thin|runny|watery|loose|thick|stiff|sticky|glue|concrete|cement|paste|soupy|too much|extra|double|twice|added|poured|instead/.test(
        q,
      )
    )
      return response(
        "This preview supports liquid adjustments, texture, ingredients and recipe notes. Try “I added too much " +
          (pasta ? "water" : "milk") +
          "”.",
      );
    if (pasta && /pot|boiling/.test(q)) topic.location = "pot";
    else if (
      /sauce|watery|thin|loose|soupy|runny|swimming|puddle|cheese|pan/.test(q)
    )
      topic.location = "sauce";
    if (/before|not yet|no cheese/.test(q)) topic.cheese = false;
    else if (/already|after|cheese is in/.test(q)) topic.cheese = true;
    const amounts = Array.from(
      q.matchAll(
        /(\d+(?:\.\d+)?)\s*(?:extra\s+)?(ml|tbsp|tablespoon|teaspoon|tsp|litre|liter|l\b)/g,
      ),
    );
    const found = amounts[0];
    function toMl([, n, u]) {
      return (
        Number(n) *
        (u.startsWith("l")
          ? 1000
          : u.startsWith("m")
            ? 1
            : u.startsWith("ts") || u.startsWith("tea")
              ? 5
              : 15)
      );
    }
    if (
      amounts.length > 2 ||
      (amounts.length > 1 &&
        (!/instead of|rather than|not /.test(q) ||
          Math.abs(toMl(amounts[1]) - r.target) > 0.0005))
    )
      return response(
        "Check the amount for this serving size. How much extra liquid did you add in ml?",
      );
    if (/twice|double/.test(q)) topic.delta = r.target;
    else if (found) {
      const total = toMl(found);
      topic.delta = total - (/extra|additional|more/.test(q) ? 0 : r.target);
    }
    if (
      (/\d/.test(q) && !found) ||
      /\/|½|¼|\d,\d|-\d/.test(q) ||
      topic.delta <= 0 ||
      topic.delta > 10000
    )
      return response(
        "Please give a positive extra amount in ml, or say “too thin” if you’re unsure.",
      );
  } else if (topic.wait === "location") {
    if (/sauce|butter|pan/.test(q)) topic.location = "sauce";
    else if (/pot|boil/.test(q)) topic.location = "pot";
  } else if (topic.wait === "cheese") {
    if (/\b(no|not|nope|haven't|before|yet)\b/.test(q)) topic.cheese = false;
    else if (/yes|yeah|already|after/.test(q)) topic.cheese = true;
  }
  if (pasta && topic.kind === "thin") {
    if (!topic.location)
      return response("Where did the extra water go?", {
        pending: { ...topic, wait: "location" },
        choices: ["Pasta pot", "Butter sauce"],
      });
    if (topic.location === "pot")
      return response(
        "No change needed. Reserve a mug and measure " +
          r.target +
          " ml separately for your sauce.",
      );
    if (topic.cheese == null)
      return response("Have you already mixed in the Parmesan?", {
        pending: { ...topic, wait: "cheese" },
        choices: ["Yes", "No"],
      });
  }
  const size = !topic.delta
    ? "unknown"
    : topic.delta >= r.target * (pasta ? 1 : 0.5)
      ? "large"
      : "small";
  const plan =
    r.plans[[step, topic.kind, Number(!!topic.cheese), size].join("-")];
  let detail = topic.delta
    ? Number((r.target + topic.delta).toFixed(2)) +
      " ml total · " +
      Number(topic.delta.toFixed(2)) +
      " ml extra. "
    : "";
  return { ...plan, text: detail + plan.text };
}
async function portable(url, params) {
  const data = params
    ? localAnswer(JSON.parse(params.body))
    : deck[Number(url.split("=").pop())];
  return { ok: true, json: async () => data };
}
