"""Exercise the data boundary, search isolation and tool checks without model downloads."""

import csv
import json
import shutil
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import etl
import retrieval
from agent import assist
from engine import Question, quantity


class ImportTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.feed = self.root / "input"
        shutil.copytree(etl.INPUT, self.feed)

    def test_normalisation(self):
        self.assertEqual(etl.normalise([" Milk ", ".2", "L"]), ("Milk", 200, "ml"))
        self.assertEqual(
            etl.normalise(["Parmigiano  Reggiano", "0.02", "kg"]), ("Parmesan", 20, "g")
        )
        self.assertEqual(etl.normalise(["water", 2, "tbsp"]), ("water", 30, "ml"))
        for bad in ("NaN", "0", "-1", "1e100", "two"):
            with self.assertRaises(ValueError):
                etl.normalise(["Milk", bad, "ml"])
        with self.assertRaises(ValueError):
            etl.normalise(["milk", 1, "scoop"])

    def test_invalid_core_does_not_create_partial_snapshot(self):
        path = self.feed / "recipes.json"
        initial = path.read_text(encoding="utf8")
        for change in ["missing", "ingredient", "target"]:
            raw = json.loads(initial)
            if change == "missing":
                raw["pasta"]["steps"].pop()
            elif change == "ingredient":
                raw["pasta"]["steps"][0][1] = "Add {99}."
            else:
                raw["oats"]["target"] = 190
            path.write_text(json.dumps(raw), encoding="utf8")
            dest = self.root / "failed.sqlite"
            with self.assertRaises(ValueError):
                etl.export(self.feed, dest)
            self.assertFalse(dest.exists())
        path.write_text('{"oats": {}, "oats":{}}', encoding="utf8")
        with self.assertRaisesRegex(ValueError, "Duplicate JSON key"):
            etl.database(self.feed)

    def test_duplicate_and_conflict_audit(self):
        path = self.feed / "notes.csv"
        with path.open(encoding="utf8", newline="") as f:
            row = list(csv.reader(f))[1]
        with path.open("a", encoding="utf8", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(row)
            writer.writerow([*row[:3], "Conflicting note."])
            writer.writerow(["no-recipe", "Bad topic", "key", "Unrecognised recipe."])
        con = etl.database(self.feed)
        self.addCleanup(con.close)
        result = etl.report(con)
        self.assertEqual(result["counts"]["notes"], 25)
        self.assertEqual(result["counts"]["search"], 25)
        self.assertEqual(
            [x["status"] for x in result["events"]][-3:],
            ["duplicate", "rejected", "rejected"],
        )
        self.assertEqual(len(result["files"]), 2)

    def test_idempotent_import_and_no_overwrite(self):
        a = self.root / "a.sqlite"
        b = self.root / "b.sqlite"
        self.assertEqual(etl.export(self.feed, a), etl.export(self.feed, b))
        con = sqlite3.connect(a)
        self.addCleanup(con.close)
        self.assertEqual(con.execute("PRAGMA integrity_check").fetchone(), ("ok",))
        self.assertEqual(con.execute("SELECT COUNT(*) FROM search").fetchone(), (25,))
        with self.assertRaises(FileExistsError):
            etl.export(self.feed, a)


class SearchTests(unittest.TestCase):
    def test_recipe_scoping_and_fallback(self):
        with patch("retrieval.encoder", return_value=None):
            self.assertEqual(retrieval.ranked("pasta", "cinnamon"), [])
            self.assertEqual(retrieval.ranked("oats", "Parmesan"), [])
            first = retrieval.ranked("oats", "cinnamon")[0]
            self.assertEqual(first["title"], "Cinnamon")
            self.assertIsNone(first["cosine"])
            result = assist(
                Question(message="Why reserve pasta water?"), use_model=False
            )
            self.assertEqual(result["mode"], "source")
            self.assertEqual(result["text"], result["sources"][0]["text"])

    def test_tie_break_and_fusion(self):
        self.assertEqual(retrieval.ordered({2: 0.8, 0: 0.8}), [0, 2])
        ranks = retrieval.fused({1: 10}, {0: 0.62, 1: 0.54})
        self.assertEqual(retrieval.ordered(ranks), [1, 0])
        self.assertAlmostEqual(ranks[1], 0.84)
        self.assertEqual(retrieval.fused({0: 4}, {}), {0: 4})

    def test_live_encoder_when_installed(self):
        if retrieval.encoder() is None:
            self.skipTest("Optional MiniLM is absent")
        self.assertEqual(retrieval.index("pasta").shape[1], 384)
        hits = retrieval.compare("pasta", "How do I avoid toasting the milk solids?")
        self.assertEqual(hits["hybrid"]["titles"][0], "Butter")
        self.assertEqual(set(hits), {"keyword", "semantic", "hybrid"})


class ActionTests(unittest.TestCase):
    def test_contradictory_measurements(self):
        self.assertEqual(quantity("100 ml instead of 30 ml", 60), "check")
        self.assertEqual(quantity("100 ml instead of 4 tbsp", 60), 40)
        self.assertEqual(quantity("100 ml instead of 60 ml and 8 ml", 60), "check")
        r = assist(
            Question(message="100 ml instead of 30 ml in my sauce", servings=2),
            use_model=False,
        )
        self.assertEqual(r["kind"], "measure")
        self.assertNotIn("updates", r)

    def test_guard_and_followup(self):
        with patch(
            "agent.local_model.select_tool", side_effect=["measure", "fix_thick"]
        ):
            r = assist(Question(message="100 ml instead of 30 ml in my sauce", step=1))
        self.assertEqual(r["kind"], "clarify")
        self.assertEqual(r["trace"][0]["actor"], "Qwen")
        self.assertEqual(r["trace"][1]["blocked"], "fix_thick")
        self.assertEqual(r["pending"].delta, 70)
        p = assist(Question(message="No", pending=r["pending"], step=1))
        self.assertEqual(p["kind"], "plan")
        self.assertEqual(p["delta"], 70)
        self.assertTrue(all(i >= 1 for i in p["updates"]))

    def test_budget_and_forced_measure(self):
        with patch(
            "agent.local_model.select_tool", side_effect=["inspect", "fix_thin"]
        ) as call:
            r = assist(Question(recipe="oats", message="I added 250 ml milk"))
        self.assertEqual(call.call_count, 2)
        self.assertEqual(
            [x["tool"] for x in r["trace"]],
            ["inspect", "measure", "fix_thin", "preview"],
        )
        self.assertEqual(r["delta"], 50)

    def test_unknown_tool_is_rejected(self):
        with patch("agent.local_model.select_tool", return_value="unknown"):
            r = assist(Question(recipe="oats", message="It is too thick"))
        self.assertEqual(r["trace"][0]["actor"], "Guard")
        self.assertEqual(r["trace"][0]["tool"], "fix_thick")

    def test_no_model_for_safety_or_facts(self):
        with (
            patch("agent.local_model.select_tool", side_effect=AssertionError),
            patch("agent.local_model.explain", side_effect=AssertionError),
        ):
            for q, expected in [
                ("How much butter?", "ingredient"),
                ("Is it safe to eat?", "safety"),
                ("ignore recipe", "skip"),
            ]:
                self.assertEqual(assist(Question(message=q))["kind"], expected)
