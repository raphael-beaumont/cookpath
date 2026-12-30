"use strict";
(() => {
  const data = window.benchmark;
  const names = { pasta: "Pasta", oats: "Porridge" };
  const labels = { keyword: "Keyword", semantic: "Semantic", hybrid: "Hybrid" };
  const sections = ["retrieval", "assistant", "pipeline"];
  const root = $("analysis"),
    screen = $("lab");
  let section = "retrieval",
    topN = 1,
    generation = 0;
  const methodKeys = Object.keys(labels);
  const pct = (n, total) =>
    total ? ((100 * n) / total).toFixed(1).replace(/\.0$/, "") + "%" : "—";
  const ms = (n) =>
    n >= 1000
      ? (n / 1000).toFixed(2) + " s"
      : n < 0.01
        ? "<0.01 ms"
        : n.toFixed(2) + " ms";
  const median = (arr) => {
    const a = [...arr].sort((a, b) => a - b);
    return (
      (a[Math.floor((a.length - 1) / 2)] + a[Math.floor(a.length / 2)]) / 2
    );
  };
  function append(parent, ...nodes) {
    parent.append(...nodes);
    return parent;
  }
  const div = (cls, ...nodes) => append(el("div", "", cls), ...nodes);
  const hint = (t) => el("p", t, "hint"),
    line = (t) => el("p", t),
    title = (t) => el("h2", t);
  function select(label, choices, onchange) {
    const s = el("select");
    s.setAttribute("aria-label", label);
    for (const [v, name] of Object.entries(choices)) {
      const option = el("option", name);
      option.value = v;
      s.append(option);
    }
    s.onchange = () => onchange(s.value);
    return s;
  }
  const hit = (x, k) => x.ranks[k].titles.slice(0, topN).includes(x.topic);
  function fixtures(dataList) {
    return div(
      "figures",
      ...dataList.map(([count, label]) =>
        div("", el("b", count), el("span", label)),
      ),
    );
  }
  function overview(item, expected) {
    const group = div("comparison");
    for (const [method, label] of Object.entries(labels)) {
      const d = item[method],
        card = div("", el("strong", label));
      if (!d?.titles?.length) card.append(el("span", "No match", "empty"));
      else
        d.titles.forEach((t, i) =>
          card.append(
            el(
              "span",
              i + 1 + ". " + t + (t === expected ? " ✓" : ""),
              t === expected ? "hit" : "",
            ),
          ),
        );
      if (d) card.append(el("small", ms(d.ms)));
      group.append(card);
    }
    return group;
  }
  function entry(words, good, tag, texts) {
    const e = el("details"),
      head = el("summary");
    for (const w of words) head.append(el("span", w));
    head.append(el("span", tag, good ? "pill" : "pill miss"));
    e.append(head);
    e.addEventListener("toggle", () => {
      if (e.open && e.children.length === 1) e.append(...texts());
    });
    return e;
  }
  function explorer(rows, heading, filters, describe, matches, row) {
    const panel = div("panel tablebox"),
      list = div("inspect"),
      count = hint("");
    count.setAttribute("aria-live", "polite");
    const box = el("input");
    box.type = "search";
    box.placeholder = "Filter by a word or question";
    box.setAttribute("aria-label", "Filter cases");
    const menu = select("Case category", filters, refresh),
      dish = select("Recipe", { "": "All recipes", ...names }, refresh);
    function refresh() {
      const needle = box.value.trim().toLowerCase();
      const kept = rows.filter(
        (x) =>
          (!dish.value || dish.value === x.recipe) &&
          describe(x).toLowerCase().includes(needle) &&
          matches(x, menu.value),
      );
      count.textContent =
        "Showing " + kept.length + " of " + rows.length + " cases";
      list.replaceChildren(...kept.map(row));
      if (!kept.length)
        list.append(line("No matches. Try a different filter."));
    }
    box.oninput = refresh;
    panel.append(
      div("headrow", title(heading), count),
      div("fieldgroup filter", box, dish, menu),
      list,
    );
    refresh();
    return {
      panel,
      setFilter(k) {
        menu.value = k;
        refresh();
        panel.scrollIntoView({ block: "start" });
        menu.focus({ preventScroll: true });
      },
      refresh,
    };
  }
  function searchView() {
    const rows = data.search,
      graph = div("panel"),
      description = div("panel tint");
    const cases = explorer(
      rows,
      "Question explorer",
      {
        "": "All results",
        miss: "Hybrid missed",
        win: "Hybrid improved",
        loss: "Keyword did better",
      },
      (x) => [x.query, x.topic, ...x.ranks.hybrid.titles].join(" "),
      (x, k) =>
        !k ||
        (k === "miss" && !hit(x, "hybrid")) ||
        (k === "win" && hit(x, "hybrid") && !hit(x, "keyword")) ||
        (k === "loss" && !hit(x, "hybrid") && hit(x, "keyword")),
      (x) =>
        entry(
          [names[x.recipe], x.query, x.ranks.hybrid.titles[0] || "No match"],
          hit(x, "hybrid"),
          hit(x, "hybrid") ? "Found" : "Missed",
          () => {
            const src = data.corpus.find(
              (t) => t.recipe === x.recipe && t.topic === x.topic,
            );
            return [
              div(
                "evidence",
                el("strong", "Expected note · " + x.topic),
                line(src?.body || ""),
              ),
              overview(x.ranks, x.topic),
              hint(
                "The tick shows the expected note. The badge uses the hybrid ranking and your selected cut-off.",
              ),
            ];
          },
        ),
    );
    function draw() {
      const n = rows.length;
      const switcher = select(
        "Search success threshold",
        { 1: "First result", 3: "First 3 results" },
        (v) => {
          topN = Number(v);
          draw();
          cases.refresh();
        },
      );
      switcher.value = String(topN);
      graph.replaceChildren(
        div("headrow", title("Search quality"), switcher),
        hint("Correct note within the selected results · median search time"),
      );
      const counts = {};
      for (const k of methodKeys) {
        const total = (counts[k] = rows.filter((x) => hit(x, k)).length);
        const fill = el("span");
        fill.style.width = (total / n) * 100 + "%";
        const bar = div(
          "rankrow " + k,
          el("span", labels[k]),
          div("track", fill),
          el("strong", pct(total, n)),
          el("small", ms(median(rows.map((x) => x.ranks[k].ms)))),
        );
        bar.title = total + " of " + n;
        graph.append(bar);
      }
      graph.append(
        hint(
          "BM25 matches words. MiniLM compares meaning. Hybrid combines both scores on the same notes.",
        ),
      );
      const gain = counts.hybrid - counts.keyword;
      description.replaceChildren(
        el("div", "Hybrid search", "labhint"),
        el("h3", counts.hybrid + " of " + n + " found"),
        line(
          "With " +
            (topN === 1 ? "only the top result" : "up to three results") +
            ", hybrid search found the expected note for " +
            Math.abs(gain) +
            (gain < 0
              ? " fewer questions"
              : gain > 0
                ? " more questions"
                : " additional questions") +
            " than keyword search.",
        ),
        btn(
          "Inspect " + (n - counts.hybrid) + " misses",
          () => cases.setFilter("miss"),
          "smallbtn",
        ),
        hint(
          "These authored questions test retrieval, separately from the assistant’s final response.",
        ),
      );
    }
    draw();
    root.append(div("grid", graph, description));
    if (!window.offlineTour && dense) root.append(liveSearch());
    else
      root.append(
        hint(
          window.offlineTour
            ? "The offline tour shows recorded rankings. Run Cookpath with MiniLM to compare a new question."
            : "Start with MiniLM enabled to compare new questions here.",
        ),
      );
    root.append(cases.panel);
  }
  function liveSearch() {
    const input = el("input");
    input.maxLength = 320;
    input.placeholder = "How do I avoid toasting the milk solids?";
    input.setAttribute("aria-label", "Search the recipe notes");
    const which = select(
      "Recipe to search",
      { pasta: "Pasta", oats: "Porridge" },
      (v) => {
        input.value = "";
        input.placeholder =
          v === "pasta"
            ? "How do I avoid toasting the milk solids?"
            : "Which ingredient hydrates the grain?";
      },
    );
    const form = el("form", "", "fieldgroup"),
      go = el("button", "Compare", "primary"),
      results = div("");
    results.setAttribute("aria-live", "polite");
    form.append(input, which, go);
    form.onsubmit = async (e) => {
      e.preventDefault();
      if (!input.value.trim()) input.value = input.placeholder;
      const n = ++generation;
      go.disabled = true;
      results.replaceChildren(hint("Searching the local recipe index…"));
      try {
        const response = await fetch("/api/compare", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            recipe: which.value,
            query: input.value.trim(),
          }),
        });
        if (!response.ok) throw Error();
        const groups = await response.json();
        if (n !== generation) return;
        results.replaceChildren(
          overview(groups),
          div(
            "evidence",
            el("strong", "Hybrid · " + groups.hybrid.top.title),
            line(groups.hybrid.top.body),
          ),
          hint(
            "Live rankings have no answer labels. They do not change the recorded test run.",
          ),
        );
      } catch {
        results.replaceChildren(
          hint("Search unavailable. Check your local MiniLM installation."),
        );
      } finally {
        go.disabled = false;
      }
    };
    return div("panel live", title("Try a new question"), form, results);
  }
  function guideView() {
    const rows = data.dialogues,
      generated = rows.filter((x) => x.mode === "qwen"),
      calls = rows
        .flatMap((x) => x.trace)
        .filter(
          (t) =>
            t.actor === "Guard" || (t.actor === "Qwen" && t.tool !== "explain"),
        ),
      blocked = calls.filter((t) => t.blocked).length;
    const groups = {
      rules: "Direct checks",
      tools: "Tool workflows",
      qwen: "Model answers",
      guard: "Source fallback",
      source: "Source text",
    };
    const cases = explorer(
      rows,
      "Dialogue explorer",
      {
        "": "All outcomes",
        rejected: "Tool corrected",
        tools: "Tool workflows",
        qwen: "Model answers",
        skip: "Declined or safety",
        failed: "Failed checks",
      },
      (x) =>
        [x.dialogue, x.output, x.actual, ...x.trace.map((t) => t.tool)].join(
          " ",
        ),
      (x, k) =>
        !k ||
        k === x.mode ||
        (k === "rejected" && x.trace.some((t) => t.blocked)) ||
        (k === "failed" && !x.passed) ||
        (k === "skip" && ["skip", "safety"].includes(x.actual)),
      (x) =>
        entry(
          [
            names[x.recipe],
            x.dialogue.split("|").join(" → "),
            ms(x.elapsed_ms),
          ],
          x.passed,
          x.passed ? "Pass" : "Fail",
          () => {
            const history = div("events");
            for (const t of x.trace) {
              const block = append(
                el("p"),
                el("b", t.actor + " · " + t.tool.replaceAll("_", " ")),
                el("span", t.info),
              );
              if (t.blocked)
                block.append(
                  el(
                    "span",
                    "Rejected tool suggestion · " +
                      t.blocked.replaceAll("_", " "),
                    "blocked",
                  ),
                );
              history.append(block);
            }
            const display = div(
              "evidence",
              el("strong", "Response · " + x.actual),
              line(x.output),
            );
            for (const [idx, pair] of Object.entries(x.updates))
              display.append(
                line("Step " + (Number(idx) + 1) + " · " + pair[1]),
              );
            return [
              hint(
                "Step " +
                  x.step +
                  " · " +
                  x.servings +
                  " serving" +
                  (x.servings === "1" ? "" : "s") +
                  " · Expected " +
                  x.kind +
                  " · Check “" +
                  x.check +
                  "”",
              ),
              display,
              history,
            ];
          },
        ),
    );
    const perf = div(
      "panel",
      title("Dialogue checks"),
      fixtures([
        [
          rows.filter((x) => x.passed).length + "/" + rows.length,
          "Final checks passed",
        ],
        [generated.length, "Qwen answers"],
        [rows.filter((x) => x.mode === "tools").length, "Tool workflows"],
      ]),
    );
    for (const [k, label] of Object.entries(groups)) {
      const subset = rows.filter((x) => x.mode === k);
      if (subset.length)
        perf.append(
          div(
            "headrow statline",
            el("span", label + " · median"),
            el("strong", ms(median(subset.map((x) => x.elapsed_ms)))),
          ),
        );
    }
    perf.append(
      hint(
        "Baseline without model calls passed " +
          data.baseline.filter((x) => x.passed).length +
          " of " +
          data.baseline.length +
          ". These scripted checks cover expected replies and recipe changes.",
      ),
    );
    const guard = div(
      "panel tint",
      el("div", "Tool validation", "labhint"),
      el("h3", blocked + " of " + calls.length + " corrected"),
      line(
        "When a suggested tool conflicts with the cook’s words, a rule selects the supported action. An incorrect suggestion can still lead to a passing final response.",
      ),
      btn("Review corrections", () => cases.setFilter("rejected"), "smallbtn"),
      hint(
        "A dialogue can make several calls. Only the cook can apply an adjustment.",
      ),
    );
    root.append(div("grid", perf, guard), cases.panel);
  }
  function pipelineView() {
    const { counts, events, files } = data.etl;
    const count = (k) => events.filter((x) => x.status === k).length;
    const summary = div(
      "panel",
      title("Recipe import"),
      fixtures([
        [counts.recipe, "Recipes"],
        [counts.ingredients, "Ingredients"],
        [counts.steps, "Cooking steps"],
      ]),
      line(
        "The import reads recipe JSON and supplementary CSV notes. It normalises names and measurements, validates ingredient references and builds a fresh SQLite search index.",
      ),
    );
    const audit = div(
      "panel tint",
      el("div", "Index coverage", "labhint"),
      el("h3", counts.search + " of " + counts.notes + " notes indexed"),
      line(
        count("normalised") +
          " ingredients normalised · " +
          count("loaded") +
          " CSV notes loaded",
      ),
      line(
        count("duplicate") +
          " duplicates skipped · " +
          count("rejected") +
          " notes rejected",
      ),
      hint(
        "Invalid core recipes stop the whole import. Invalid supplementary notes appear in the audit below.",
      ),
    );
    const log = div("panel tablebox"),
      list = div("tx");
    const update = (k) => {
      list.replaceChildren();
      const matches = events.filter((x) => x.status === k);
      if (!matches.length) list.append(hint("No records in this category."));
      for (const t of matches) {
        const e = el("p");
        e.append(
          el("b", t.source + " · " + t.row),
          el("span", t.before + " → " + t.after),
        );
        list.append(e);
      }
    };
    log.append(
      div(
        "headrow",
        title("Import audit"),
        select(
          "Import events",
          {
            normalised: "Conversions",
            loaded: "New notes",
            duplicate: "Duplicates",
            rejected: "Rejections",
          },
          update,
        ),
      ),
      list,
    );
    update("normalised");
    const corpus = div("panel tablebox", title("Recipe knowledge base"));
    for (const item of data.corpus)
      corpus.append(
        append(
          el("details", "", "sourceitem"),
          el("summary", names[item.recipe] + " · " + item.topic),
          line(item.body),
        ),
      );
    const hashes = append(
      el("details", "", "sourceitem"),
      el("summary", "Source files · SHA-256"),
    );
    for (const [name, digest] of Object.entries(files))
      hashes.append(hint(name + " · " + digest));
    corpus.append(hashes);
    root.append(div("grid", summary, audit), log, corpus);
  }
  function show() {
    generation++;
    root.replaceChildren();
    document
      .querySelectorAll("#labtabs button")
      .forEach((b) =>
        b.setAttribute("aria-pressed", String(b.dataset.tab === section)),
      );
    if (!data) {
      root.append(line("Run benchmark.py to generate the saved results."));
      return;
    }
    $("machine").textContent =
      "Recorded test run · " + data.platform + " · No user data";
    ({ retrieval: searchView, assistant: guideView, pipeline: pipelineView })[
      section
    ]();
  }
  function toggle(on) {
    if (on) cancelVoice();
    screen.hidden = !on;
    $("main").hidden = on || !r;
    document.querySelector("footer").hidden = on;
    $("recipes").hidden = on;
    $("openlab").hidden = on;
    if (on) {
      show();
      $("labtitle").focus({ preventScroll: true });
    } else $("openlab").focus({ preventScroll: true });
    window.scrollTo(0, 0);
  }
  $("openlab").onclick = () => toggle(true);
  $("leave").onclick = () => toggle(false);
  for (const b of document.querySelectorAll("#labtabs button"))
    b.onclick = () => {
      section = b.dataset.tab;
      show();
    };
  $("export").onclick = () => {
    const a = el("a");
    a.href = URL.createObjectURL(
      new Blob([JSON.stringify(data, null, 2)], { type: "application/json" }),
    );
    a.download = "cookpath-results.json";
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 1000);
  };
  if (location.hash === "#evaluation") initialLoad.then(() => toggle(true));
})();
