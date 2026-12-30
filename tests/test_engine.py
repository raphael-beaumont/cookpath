import unittest
from unittest.mock import patch

from engine import Question, answer, quantity
from evaluate import run
from local_model import supported
from store import db, recipe


class EngineTests(unittest.TestCase):
    def test_dialogues(self):
        for case in run(False):
            with self.subTest(case=case["id"]):
                self.assertTrue(case["passed"], case)

    def test_database(self):
        self.assertEqual(db.execute("pragma foreign_key_check").fetchall(), [])
        self.assertEqual(db.execute("select count(*) from notes").fetchone()[0], 25)

    def test_scaling(self):
        for n in range(1, 7):
            self.assertIn(f"{30 * n} ml", recipe("pasta", n)["steps"][1][1])
            self.assertIn(f"{40 * n} g", recipe("oats", n)["steps"][0][1])

    def test_no_rewrite_of_completed_steps(self):
        for step in range(4):
            for q in [
                "runny sauce before cheese",
                "runny sauce after cheese",
                "sauce too thick",
            ]:
                result = answer(Question(step=step, message=q))
                self.assertTrue(all(k >= step for k in result["updates"]))

    def test_cheese(self):
        x = answer(Question(step=1, message="sauce too thin after adding Parmesan"))
        self.assertNotIn("over low heat", str(x["updates"]))
        self.assertNotIn("20 g", str(x["updates"]))

    def test_small_and_large(self):
        def fix(size):
            s = Question(
                step=1, message=f"{size} extra tbsp of water in sauce before cheese"
            )
            return answer(s)["updates"][1][1]

        self.assertNotEqual(fix(1), fix(10))

    def test_units(self):
        self.assertEqual(quantity("one extra tablespoon", 30), 15)
        self.assertEqual(quantity("2 extra teaspoons", 30), 10)
        self.assertEqual(quantity("1/2 tbsp extra", 30), "check")
        self.assertEqual(quantity("200 ml instead of 60 ml", 60), 140)

    def test_model_cannot_change_plan(self):
        with patch("engine.explain", side_effect=AssertionError):
            self.assertEqual(
                answer(Question(message="my sauce is runny before cheese"))["kind"],
                "plan",
            )

    def test_generated_claim_guard(self):
        evidence = "Starch binds water. Butter adds flavour."
        self.assertFalse(supported("Starch adds flavour.", evidence))
        self.assertFalse(
            supported("Starch binds water because butter adds flavour.", evidence)
        )
        self.assertTrue(
            supported("Starch binds water, and butter adds flavour.", evidence)
        )

    def test_fallback(self):
        with patch("local_model.available", return_value=False):
            data = answer(Question(message="why reserve pasta water?"))
            self.assertEqual(data["mode"], "source")
            self.assertEqual(data["text"], data["sources"][0]["text"])


if __name__ == "__main__":
    unittest.main()
