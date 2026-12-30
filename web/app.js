"use strict";
const $ = (id) => document.getElementById(id);
const icons = {
  chart: "M3 3v18h18M8 15v-4m5 4V6m5 9V9",
  down: "M12 3v12m-5-5 5 5 5-5M4 16v5h16v-5",
  grid: "M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z",
  info: "M12 8h.01 M12 12v4 M22 12a10 10 0 1 0-20 0 10 10 0 1 0 20 0",
  list: "M4 6h1m4 0h11M4 12h1m4 0h11M4 18h1m4 0h11",
  sound: "M3 9h4l5-5v16l-5-5H3zM16 8q4 4 0 8m3-11q7 7 0 14",
  undo: "M3 10h12a6 6 0 1 1 0 12M9 4l-6 6 6 6",
  left: "M20 12H4m7-7-7 7 7 7",
  right: "M4 12h16m-7-7 7 7-7 7",
  star: "M10 3q1 9 9 10-8 1-9 9-1-8-9-9 8-1 9-10ZM19 2v6m-3-3h6",
  refresh: "M4 10a8.5 8.5 0 1 1 1 7M4 4v6h6",
  mic: "M9 5a3 3 0 0 1 6 0v7a3 3 0 0 1-6 0zM5 11a7 7 0 0 0 14 0m-7 7v4",
  up: "M12 20V4m-7 7 7-7 7 7",
  x: "M5 5l14 14M5 19 19 5",
  clock: "M12 6v6l4 2M22 12a10 10 0 1 0-20 0 10 10 0 1 0 20 0",
  arrow: "M5 19 19 5M6 5h13v13",
};
function icon(i) {
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  for (const [k, v] of Object.entries({
    viewBox: "0 0 24 24",
    fill: "none",
    stroke: "currentColor",
    "stroke-width": "1.9",
    "stroke-linecap": "round",
    "stroke-linejoin": "round",
    "aria-hidden": "true",
  }))
    svg.setAttribute(k, v);
  const path = document.createElementNS(svg.namespaceURI, "path");
  path.setAttribute("d", icons[i]);
  svg.append(path);
  return svg;
}
document
  .querySelectorAll("[data-icon]")
  .forEach((el) => el.prepend(icon(el.dataset.icon)));
function el(tag, text = "", cls = "") {
  const e = document.createElement(tag);
  e.textContent = text;
  e.className = cls;
  return e;
}
function btn(text, fn, cls = "") {
  const b = el("button", text, cls);
  b.onclick = fn;
  return b;
}
const fresh = () => ({
  step: 0,
  servings: 1,
  changes: {},
  history: [],
  done: false,
});
let state = { id: "pasta", pasta: fresh(), oats: fresh() };
const key = "cookpath-v1";
try {
  const s = JSON.parse(localStorage.getItem(key));
  if (s?.pasta && s.oats && ["oats", "pasta"].includes(s.id)) state = s;
} catch {}
const session = () => state[state.id];
let all,
  r,
  pending = null,
  request = 0,
  model = false,
  dense = false,
  recorder;
const active = () => r.steps.map((a, i) => session().changes[i] || a);
function save() {
  try {
    localStorage.setItem(key, JSON.stringify(state));
    $("saved").textContent = "Progress saved on this device";
  } catch {
    $("saved").textContent = "Progress kept in this tab only";
  }
}
function cancelVoice() {
  if (window.speechSynthesis) window.speechSynthesis.cancel();
  $("read").replaceChildren(icon("sound"), "Read aloud");
  if (recorder) {
    recorder.onresult = null;
    recorder.abort();
    recorder = null;
  }
}
function clearChat() {
  request++;
  pending = null;
  $("messages").replaceChildren();
  $("welcome").hidden = false;
  $("question").value = "";
  $("question").placeholder = "Ask about this recipe…";
  lock(false);
  $("scroll").scrollTop = 0;
}
function move(step) {
  cancelVoice();
  clearChat();
  session().step = step;
  session().done = false;
  render();
  if (matchMedia("(max-width:740px)").matches)
    $("main").scrollIntoView({ block: "start" });
}
function render() {
  const s = session(),
    i = s.step,
    steps = active(),
    done = s.done;
  $("name").textContent = r.name;
  $("photo").src = r.id + ".webp";
  $("photo").alt = r.name;
  $("facts").replaceChildren(
    icon("clock"),
    r.time,
    el("i"),
    s.servings + (s.servings === 1 ? " serving" : " servings"),
  );
  $("number").textContent = done
    ? "Complete"
    : "Step " + (i + 1) + " of 4" + (s.changes[i] ? " · Adjusted" : "");
  $("progress").replaceChildren(
    ...steps.map((_, j) =>
      el("span", "", done || j < i ? "done" : j === i ? "active" : ""),
    ),
  );
  $("title").textContent = done ? "Ready to eat" : steps[i][0];
  $("instruction").textContent = done
    ? "Your " + r.name.toLowerCase() + " is ready. Enjoy it while it’s warm."
    : steps[i][1];
  $("prev").disabled = i === 0 && !done;
  $("undo").hidden = !s.history.length || done;
  $("next").replaceChildren(
    done ? "Cook again" : i === 3 ? "Finish" : "Next step",
    icon("right"),
  );
  $("status").textContent = window.offlineTour
    ? "Offline preview · Recipe rules"
    : [model ? "Local Qwen" : null, dense ? "Hybrid search" : "Keyword search"]
        .filter(Boolean)
        .join(" · ");
  const prompts =
    r.id === "pasta"
      ? [
          "I added too much water",
          "My sauce is too thin",
          "Why reserve pasta water?",
        ]
      : [
          "I added too much milk",
          "My porridge is too thick",
          "Why rest the oats?",
        ];
  $("ideas").replaceChildren(
    ...prompts.map((q) => {
      const b = btn(q, () => ask(q));
      b.prepend(icon("arrow"));
      return b;
    }),
  );
  $("main").hidden = !$("lab").hidden;
  save();
}
async function load(id = state.id, n = state[id].servings, reset = false) {
  const token = ++request;
  try {
    const result = await fetch("/api/recipes?servings=" + n);
    if (!result.ok) throw Error();
    const data = await result.json();
    if (token !== request) return;
    $("error").hidden = true;
    cancelVoice();
    clearChat();
    all = data.recipes;
    model = data.model;
    dense = !!data.dense;
    state.id = id;
    if (reset) state[id] = fresh();
    session().servings = n;
    r = all.find((x) => x.id === id);
    render();
  } catch {
    const e = $("error");
    e.hidden = false;
    e.textContent =
      "Start Cookpath with the supplied launcher and open http://127.0.0.1:8765 in your browser.";
  }
}
function dialog(title) {
  $("heading").textContent = title;
  $("detail").replaceChildren();
  if (!$("modal").open) $("modal").showModal();
  return $("detail");
}
const closeModal = () => $("modal").close();
$("close").onclick = closeModal;
$("recipes").onclick = () => {
  const d = dialog("Choose a recipe");
  for (const item of all) {
    const b = btn(
      "",
      () => {
        closeModal();
        load(item.id);
      },
      "choice",
    );
    const image = el("img");
    image.src = item.id + ".webp";
    image.alt = "";
    const label = el("div", item.name);
    label.append(
      el(
        "div",
        item.time +
          " · " +
          (state[item.id].done
            ? "Complete"
            : "Step " + (state[item.id].step + 1)),
        "small",
      ),
    );
    b.append(image, label);
    d.append(b);
  }
  const a = el("a", "Open original Recipe Guide ↗", "link");
  a.href = "studio.html";
  a.target = "_blank";
  a.rel = "noopener";
  d.append(
    el(
      "p",
      "For the original creator, video drafts and profiles, open the separate Recipe Guide. Its browser storage is independent.",
      "small",
    ),
    a,
  );
};
$("ingredients").onclick = () => {
  const d = dialog("Ingredients"),
    s = session();
  let count = s.servings;
  const row = el("div", "", "row"),
    n = el("strong");
  function fill() {
    n.textContent = count + " " + (count === 1 ? "serving" : "servings");
    minus.disabled = count === 1;
    plus.disabled = count === 6;
    d.replaceChildren(row);
    for (const [name, measure] of r.ingredients) {
      const line = el("div", "", "row");
      const val = (parseFloat(measure) * count) / s.servings;
      let unit = measure.split(" ")[1] || "";
      if (unit.startsWith("drizzle")) unit = val > 1 ? "drizzles" : "drizzle";
      if (unit.startsWith("pinch")) unit = val > 1 ? "pinches" : "pinch";
      line.append(el("span", name), el("strong", val + " " + unit));
      d.append(line);
    }
    d.append(
      el(
        "p",
        "Original quantities. Changing servings starts a new cook for this dish and clears its adjustments.",
        "small",
      ),
    );
    if (count !== s.servings)
      d.append(
        btn(
          "Start with " + count + " serving" + (count === 1 ? "" : "s"),
          () => {
            closeModal();
            load(state.id, count, true);
          },
          "primary",
        ),
      );
  }
  const minus = btn("−", () => {
      count--;
      fill();
    }),
    plus = btn("+", () => {
      count++;
      fill();
    });
  minus.ariaLabel = "Fewer servings";
  plus.ariaLabel = "More servings";
  row.append(minus, n, plus);
  fill();
};
$("steps").onclick = () => {
  const d = dialog("Cooking steps");
  active().forEach(([t, desc], i) => {
    const b = btn(
      i + 1 + ". " + t + (session().changes[i] ? " · Adjusted" : ""),
      () => {
        closeModal();
        move(i);
      },
      "choice",
    );
    d.append(b, el("p", desc, "small"));
  });
};
$("about").onclick = () => {
  const d = dialog("How it works");
  for (const [title, body] of [
    [
      "One step at a time",
      "Choose a recipe, scale the ingredients and listen to each step. Your cooking position and accepted changes are saved in this browser.",
    ],
    [
      "Questions with sources",
      "The full version pairs keyword search with MiniLM embeddings. Local Qwen can choose cooking tools and answer from a retrieved note. A validator checks proposed actions. Expand the source or tool history to inspect the result.",
    ],
    [
      "You approve every change",
      "Rules handle extra liquid and thick or thin textures. They use the portion size and cooking stage. Review changes before applying. Undo restores future instructions, not ingredients already added.",
    ],
    [
      "Privacy and limits",
      "Typed questions go to your local server and are not saved in chat history after refresh. Voice features may use your browser’s online speech services. This prototype cannot assess food safety or allergies.",
    ],
  ]) {
    d.append(el("strong", title), el("p", body, "small"));
  }
};
function reset() {
  const d = dialog("Start this recipe again?");
  d.append(
    el(
      "p",
      "This clears progress and adjustments for " +
        r.name.toLowerCase() +
        ". Your other recipe stays as it is.",
    ),
  );
  d.append(
    btn(
      "Start again",
      () => {
        closeModal();
        load(state.id, session().servings, true);
      },
      "primary",
    ),
    btn("Cancel", closeModal),
  );
}
$("reset").onclick = reset;
$("clear").onclick = clearChat;
$("prev").onclick = () => move(session().done ? 3 : session().step - 1);
$("next").onclick = () => {
  const s = session();
  if (s.done) return reset();
  if (s.step < 3) move(s.step + 1);
  else {
    cancelVoice();
    s.done = true;
    clearChat();
    render();
  }
};
$("undo").onclick = () => {
  const s = session();
  cancelVoice();
  clearChat();
  const old = s.history.pop();
  if (!old) return;
  for (let i = s.step; i < 4; i++) {
    if (old[i]) s.changes[i] = old[i];
    else delete s.changes[i];
  }
  render();
  notice(
    "Restored the previous instructions for this step and the remaining recipe.",
  );
};
function notice(text) {
  $("welcome").hidden = true;
  $("messages").append(el("div", text, "response"));
  scrollChat();
}
function scrollChat() {
  const panel = $("scroll");
  panel.scrollTop = panel.scrollHeight;
}
function lock(on) {
  for (const control of $("ask").elements) control.disabled = on;
}
function apply(result) {
  cancelVoice();
  const s = session();
  s.history.push({ ...s.changes });
  if (s.history.length > 12) s.history.shift();
  Object.assign(s.changes, result.updates);
  clearChat();
  render();
  notice(
    "Recipe updated. " +
      (s.step === 0 ? "Finish your current step first. " : "") +
      "You can undo this change at any time during this cook.",
  );
  if (matchMedia("(max-width:740px)").matches)
    $("title").scrollIntoView({ block: "center" });
}
function present(data) {
  const m = $("messages"),
    box = el("div", "", "response"),
    ctrl = el("div", "", "chips");
  pending = data.pending || null;
  $("question").placeholder = pending
    ? "Reply to the guide…"
    : "Ask about this recipe…";
  if (data.kind === "plan") box.append(el("strong", "Review your changes"));
  box.append(el("div", data.text));
  if (data.link) {
    const a = el("a", "Food Standards Agency ↗");
    a.href = data.link;
    a.target = "_blank";
    a.rel = "noopener";
    box.append(a);
  }
  if (data.sources) {
    const trace = el("details"),
      label =
        {
          qwen: "Local Qwen",
          source: "Recipe note",
          guard: "Checked fallback",
        }[data.mode] || "Recipe source";
    trace.append(el("summary", label + " · " + data.sources[0].title));
    for (const src of data.sources) trace.append(el("p", src.text));
    trace.append(el("p", "Server time · " + data.elapsed + " ms"));
    box.append(trace);
  }
  if (data.trace?.length) {
    const audit = el("details", "", "events");
    audit.append(el("summary", "How the guide responded"));
    for (const item of data.trace) {
      const block = el("p");
      block.append(
        el("b", item.actor + " · " + item.tool.replaceAll("_", " ")),
        el("span", item.info),
      );
      if (item.blocked)
        block.append(
          el(
            "span",
            "Rejected tool: " + item.blocked.replaceAll("_", " "),
            "blocked",
          ),
        );
      audit.append(block);
    }
    box.append(audit);
  }
  if (data.updates) {
    for (const [idx, [title, body]] of Object.entries(data.updates)) {
      const line = el("details", "", "proposal");
      line.open = Number(idx) === Number(Object.keys(data.updates)[0]);
      line.append(
        el("summary", "Step " + (Number(idx) + 1) + " · " + title),
        el("p", body),
      );
      box.append(line);
    }
    ctrl.append(
      btn("Apply changes", () => apply(data), "primary"),
      btn("Keep original plan", clearChat),
    );
  }
  if (data.choices)
    ctrl.append(
      ...data.choices.map((c) => btn(c, () => ask(c))),
      btn("Cancel", clearChat),
    );
  m.append(box, ctrl);
  scrollChat();
  if (data.updates && box.clientHeight > $("scroll").clientHeight - 65)
    box.scrollIntoView({ block: "nearest" });
}
async function ask(q) {
  q = q.trim();
  if (!q || $("question").disabled) return;
  if (session().done) {
    notice(
      "This cook is complete. Go back to a step or start again to make changes.",
    );
    return;
  }
  const token = ++request;
  $("question").value = "";
  $("welcome").hidden = true;
  $("messages")
    .querySelectorAll(".chips")
    .forEach((x) => x.remove());
  const wait = el("div", "Checking your recipe…", "wait");
  $("messages").append(el("div", q, "user"), wait);
  scrollChat();
  lock(true);
  const s = session();
  const slow = setTimeout(() => {
    if (token === request)
      wait.textContent =
        "Still checking locally. The first model response can take longer.";
  }, 4500);
  try {
    const res = await fetch("/api/ask", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        recipe: state.id,
        servings: s.servings,
        step: s.step,
        pending,
        message: q,
        current: active().map((x) => x[1]),
      }),
    });
    if (!res.ok) throw Error();
    const data = await res.json();
    if (token !== request) return;
    wait.remove();
    present(data);
  } catch {
    if (token === request) {
      wait.remove();
      notice(
        "Couldn’t reach the guide. Check your local server and try again.",
      );
      $("question").value = q;
    }
  } finally {
    clearTimeout(slow);
    if (token === request) lock(false);
  }
}
$("ask").onsubmit = (e) => {
  e.preventDefault();
  ask($("question").value);
};
$("read").onclick = () => {
  if (!window.speechSynthesis)
    return notice("Read aloud isn’t available in this browser.");
  if (speechSynthesis.speaking) return cancelVoice();
  const u = new SpeechSynthesisUtterance($("instruction").textContent);
  u.lang = "en-GB";
  $("read").replaceChildren(icon("sound"), "Stop reading");
  u.onend = u.onerror = () => {
    $("read").replaceChildren(icon("sound"), "Read aloud");
  };
  speechSynthesis.speak(u);
};
const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition;
$("mic").hidden = !Recognition;
$("mic").onclick = () => {
  const d = dialog("Dictate a question");
  d.append(
    el(
      "p",
      "Your browser may send audio to its speech service. Check the transcript before sending it to the guide.",
    ),
  );
  d.append(
    btn(
      "Enable microphone",
      () => {
        closeModal();
        cancelVoice();
        const rec = (recorder = new Recognition());
        rec.lang = "en-GB";
        rec.onstart = () => {
          $("question").placeholder = "Listening…";
        };
        rec.onend = () => {
          $("question").placeholder = "Ask about this recipe…";
        };
        rec.onerror = () =>
          notice("Dictation unavailable. Type your question instead.");
        rec.onresult = (e) => {
          $("question").value = e.results[0][0].transcript;
          $("question").focus();
        };
        rec.start();
      },
      "primary",
    ),
  );
};
const initialLoad = load();
