"""Build a single-file, network-independent tour using exported recipe plans."""

import json
import sys
from base64 import b64encode
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from engine import Issue, State, plan
from store import ROOT, db, recipe


def export(rid, n):
    r = recipe(rid, n)
    r["notes"] = db.execute(
        "select title, keywords, body from notes where recipe_id=?", (rid,)
    ).fetchall()
    r["plans"] = {}
    for step in range(4):
        for kind in ["thin", "thick"]:
            for cheese in (0, 1):
                for scale, extra in [
                    ("unknown", None),
                    ("small", 1),
                    ("large", r["target"]),
                ]:
                    data = plan(
                        State(step=step, recipe=rid, servings=n),
                        r,
                        Issue(
                            kind=kind,
                            location="sauce",
                            cheese=bool(cheese),
                            delta=extra,
                        ),
                    )
                    if extra:
                        data["text"] = data["text"].split("extra. ", 1)[-1]
                    data.pop("delta", None)
                    r["plans"][f"{step}-{kind}-{cheese}-{scale}"] = data
    return r


def build(out):
    web = ROOT / "web"
    data = {
        n: {"recipes": [export(rid, n) for rid in ("pasta", "oats")], "model": False}
        for n in range(1, 7)
    }
    images = {
        rid: "data:image/webp;base64,"
        + b64encode((web / (rid + ".webp")).read_bytes()).decode()
        for rid in ("pasta", "oats")
    }
    js = (web / "app.js").read_text(encoding="utf8").replace("fetch(", "portable(")
    import re

    js = re.sub(r"""(item|r)\.id\s*\+\s*['"]\.webp['"]""", r"photos[\1.id]", js)
    js = js.replace(
        "Recipe notes · Local search", "Offline preview · No language model"
    ).replace("Server time · ", "Preview · ")
    js = re.sub(
        r"""trace\.append\(\s*el\(\s*['"]p['"],\s*['"]Preview · ['"].*?\)\s*,?\s*\);""",
        "",
        js,
        flags=re.S,
    )
    js = js.replace(
        "The full version pairs keyword search with MiniLM embeddings. Local Qwen can choose cooking tools and answer from a retrieved note. A validator checks proposed actions. Expand the source or tool history to inspect the result.",
        "This offline tour uses exported plans and simple matching. Evaluation shows recorded results from the full Python app. Live model calls require the project download.",
    )
    js = js.replace(
        "Typed questions go to your local server",
        "Typed questions are processed inside this page",
    )
    js = js.replace("Open original Recipe Guide ↗", "").replace(
        "For the original creator, video drafts and profiles, open the separate Recipe Guide. Its browser storage is independent.",
        "The full download also includes the original Recipe Guide studio.",
    )
    js = js.replace('a.href = "studio.html";', "a.hidden = true;").replace(
        "a.href='studio.html';", "a.hidden=true;"
    )
    template = (web / "index.html").read_text(encoding="utf8")
    template = re.sub(
        r'<link rel="stylesheet" href="style.css"[^>]*>',
        "<style>" + (web / "style.css").read_text(encoding="utf8") + "</style>",
        template,
    )
    template = template.replace('<script defer src="app.js"></script>', "")
    scripts = (
        '<script type="application/json" id="deck">'
        + json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace(
            "<", r"\u003c"
        )
        + "</script><script>const photos="
        + json.dumps(images)
        + ";\n"
        + (ROOT / "tools/portable.js").read_text(encoding="utf8")
        + "\n"
        + js
        + "</script>"
    )
    for name in ["benchmark.js", "lab.js"]:
        template = template.replace(f'<script defer src="{name}"></script>', "")
        scripts += "<script>" + (web / name).read_text(encoding="utf8") + "</script>"
    out.write_text(template.replace("</body>", scripts + "</body>"), encoding="utf8")


if __name__ == "__main__":
    build(Path(sys.argv[1] if len(sys.argv) > 1 else "Cookpath.html"))
