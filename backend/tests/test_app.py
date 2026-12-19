"""Tests of the whole test flow with an in-memory database and a fake Groq (no internet, no API key).

Run from the backend folder:   python -m unittest discover -s tests -v
"""
import unittest

from tests.support import FakeDB, FakeLLM  # noqa: F401  (must be imported first: installs stand-ins)

from app import agents, engine  # noqa: E402
from app.topics import BASIC_COUNT, TOPICS  # noqa: E402

USER = {"_id": "u1", "name": "Asha", "email": "asha@example.com"}
OTHER = {"_id": "u2", "name": "Ravi", "email": "ravi@example.com"}


class FlowCase(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.db = FakeDB()
        engine.db = self.db
        self.llm = FakeLLM()
        agents.chat_json = self.llm

    async def stored(self, sid):
        return await self.db.sessions.find_one({"_id": sid})

    async def play(self, sid, plan, user=USER):
        """plan: list of 'right' / 'wrong', one per question."""
        for step in plan:
            state = await engine.get_state(sid, user)
            q = (await self.stored(sid))["questions"][-1]
            if state["qtype"] == "mcq":
                right = q["correct_index"]
                res = await engine.submit_answer(sid, user, "", right if step == "right" else (right + 1) % 4)
            else:
                res = await engine.submit_answer(sid, user, "my answer", None)
        return res

    async def test_mcq_test_of_20_questions_and_report(self):
        state = await engine.start_test(USER, "oops", "mcq")
        sid = state["id"]
        cur = state["current"]
        self.assertEqual(state["total"], 20)
        self.assertNotIn("correct_index", cur)            # the answer key is never sent before answering
        self.assertEqual(len(cur["options"]), 4)
        last = await self.play(sid, ["right"] * 14 + ["wrong"] * 6)
        self.assertTrue(last["is_last"])
        await engine.finish(sid, USER)
        rep = await engine.get_report(sid, USER)
        self.assertEqual(rep["report"]["marks"], 14)
        self.assertEqual(rep["report"]["percent"], 70)
        self.assertEqual(len(rep["review"]), 20)
        self.assertEqual(len(rep["report"]["roadmap"]), 15)           # 15-day roadmap
        self.assertEqual([d["day"] for d in rep["report"]["roadmap"]], list(range(1, 16)))
        self.assertTrue(rep["report"]["feedback"]["strengths"])

    async def test_descriptive_scoring(self):
        state = await engine.start_test(USER, "python", "descriptive")
        res = await self.play(state["id"], ["right"])
        self.assertEqual(res["evaluation"]["marks"], 0.7)
        self.assertIn("model_answer", res["evaluation"])
        self.llm.desc_score = 2
        res = await self.play(state["id"], ["right"])
        self.assertEqual(res["evaluation"]["marks"], 0.2)
        await engine.get_state(state["id"], USER)                      # opens the next question
        with self.assertRaises(Exception) as ctx:                      # an empty answer is refused
            await engine.submit_answer(state["id"], USER, "  ", None)
        self.assertEqual(ctx.exception.status_code, 400)

    async def test_difficulty_goes_up_and_down(self):
        state = await engine.start_test(USER, "java", "mcq")
        sid = state["id"]
        await self.play(sid, ["right", "right"])
        self.assertEqual((await self.stored(sid))["level"], 2)         # medium -> hard after two right answers
        await self.play(sid, ["wrong", "wrong"])
        self.assertEqual((await self.stored(sid))["level"], 0)         # hard -> medium -> easy

    async def test_easy_questions_use_basic_concepts_only(self):
        for topic, t in TOPICS.items():
            for _ in range(30):
                c = agents.DifficultyTracker.pick_concept({}, t["concepts"], "easy", [])
                self.assertIn(c, t["concepts"][:BASIC_COUNT], topic)
        stats = {"Arrays": {"score": 0.0, "attempts": 3}, "Stack": {"score": 3.0, "attempts": 3}}   # weak vs strong
        picks = [agents.DifficultyTracker.pick_concept(stats, TOPICS["dsa"]["concepts"], "medium", []) for _ in range(900)]
        self.assertGreater(picks.count("Arrays"), 2 * picks.count("Stack"))   # weak concepts come back more often

    async def test_earlier_questions_are_given_to_the_ai(self):
        first = await engine.start_test(USER, "sql", "mcq")
        await self.play(first["id"], ["right"] * 20)
        await engine.finish(first["id"], USER)
        first_q = (await self.stored(first["id"]))["questions"][0]["question"]   # even the very first one
        await engine.start_test(USER, "sql", "mcq")
        self.assertIn(first_q[:100], self.llm.prompts[-1])             # the AI is told not to repeat it

    async def test_repeated_question_is_rejected_and_rewritten(self):
        state = await engine.start_test(USER, "java", "mcq")
        sid = state["id"]
        old = (await self.stored(sid))["questions"][0]
        await self.play(sid, ["right"])
        # the AI now "repeats" an old question twice before writing a new one
        self.llm.force_text = [old["question"], old["question"]]
        await engine.get_state(sid, USER)
        newest = (await self.stored(sid))["questions"][-1]
        self.assertNotEqual(newest["question"], old["question"])
        self.assertIn("too similar", self.llm.prompts[-1])

    async def test_question_with_two_correct_options_is_rejected(self):
        self.llm.ambiguous = 2                                          # checker finds 2 correct options, twice
        state = await engine.start_test(USER, "aiml", "mcq")
        self.assertGreaterEqual(self.llm.checks, 3)                     # kept regenerating until the checker agreed
        self.assertIn("more than one correct option", self.llm.prompts[-1])
        self.assertEqual(len(state["current"]["options"]), 4)

    async def test_twenty_questions_do_not_use_one_concept_too_often(self):
        state = await engine.start_test(USER, "dsa", "mcq")
        await self.play(state["id"], ["right", "wrong"] * 10)
        concepts = [q["concept"] for q in (await self.stored(state["id"]))["questions"]]
        self.assertLessEqual(max(concepts.count(c) for c in set(concepts)), 6)
        self.assertTrue(all(a != b for a, b in zip(concepts, concepts[1:])))   # never the same concept twice in a row

    async def test_prompt_rules_for_levels(self):
        gen = agents.QuestionGenerator
        easy = gen.prompt("oops", "Abstraction", "easy", "mcq", [])
        self.assertIn("VERY EASY", easy)
        self.assertIn("What is abstraction?", easy)
        self.assertIn("SOMEWHAT HARD", gen.prompt("oops", "SOLID Principles", "hard", "mcq", []))
        medium = gen.prompt("oops", "Inheritance", "medium", "mcq", [])
        self.assertIn("MODERATE, clearly harder than a definition", medium)
        self.assertIn("exactly ONE option is correct", medium)         # one correct answer only

    async def test_long_questions_are_rejected_and_code_is_cleaned(self):
        gen = agents.QuestionGenerator
        long_q = {"question": "word " * 90, "options": ["a", "b", "c", "d"], "correct_index": 0}
        self.assertIsNone(gen.validate(long_q, "mcq", "easy", strict=True))
        self.assertIsNotNone(gen.validate(long_q, "mcq", "easy", strict=False))
        q = gen.validate({"question": "What does this print?\n```java\nint a=1;\n\tprint(a);\n```",
                          "options": ["1", "2", "3", "4"], "correct_index": 0}, "mcq", "hard", strict=True)
        self.assertNotIn("```", q["question"])
        self.assertEqual(q["code"], "int a=1;\n    print(a);")
        self.assertIsNone(gen.validate({"question": "Which one is right here?", "options": ["a", "a", "b", "c"],
                                        "correct_index": 0}, "mcq", "easy", strict=False))

    async def test_code_is_laid_out_neatly(self):
        squeezed = ('class A{A(){System.out.print("X");}A(int i){this();System.out.print(i);}}\n'
                    'public class Test{public static void main(String[] args){new A(5);}}')
        neat = agents.format_code(squeezed)
        self.assertEqual(neat.splitlines()[:5], ["class A {", "    A() {", '        System.out.print("X");', "    }", "    A(int i) {"])
        self.assertIn("        new A(5);", neat)
        self.assertEqual(agents.format_code(neat), neat)                 # formatting twice changes nothing
        self.assertEqual(agents.format_code("int[] a = {1, 2, 3};\nint b = 2;"), "int[] a = {1, 2, 3};\nint b = 2;")   # no change
        py = "def f(x):\n    return x\nprint(f(2))"
        self.assertEqual(agents.format_code(py), py)                     # Python is left as it is
        q = agents.QuestionGenerator.validate({"question": "What is the output?\n```\n" + squeezed + "\n```",
                                               "options": ["1", "2", "3", "4"], "correct_index": 0}, "mcq", "hard", True)
        self.assertNotIn("```", q["question"])
        self.assertTrue(q["code"].startswith("class A {\n    A() {"))     # code moved out of the question and formatted
        broken = agents.QuestionGenerator.validate({"question": "What is the output?\n```java\nint a=1;",
                                                    "options": ["1", "2", "3", "4"], "correct_index": 0}, "mcq", "hard", True)
        self.assertNotIn("```", broken["question"])                      # an unclosed code fence is handled too

    async def test_pdf_and_history(self):
        state = await engine.start_test(USER, "dbms", "mcq")
        await self.play(state["id"], ["right"] * 20)
        await engine.finish(state["id"], USER)
        data, name = await engine.get_pdf(state["id"], USER)
        self.assertTrue(data.startswith(b"%PDF"))
        self.assertTrue(name.endswith(".pdf"))
        rows = await engine.history(USER)
        self.assertEqual(rows[0]["percent"], 100)
        self.assertEqual(rows[0]["status"], "completed")

    async def test_access_control_and_one_unfinished_test(self):
        state = await engine.start_test(USER, "os", "mcq")
        for call in (engine.get_state(state["id"], OTHER), engine.get_report(state["id"], OTHER)):
            with self.assertRaises(Exception) as ctx:
                await call
            self.assertEqual(ctx.exception.status_code, 404)
        with self.assertRaises(Exception) as ctx:                      # one unfinished test at a time
            await engine.start_test(USER, "java", "mcq")
        self.assertEqual(ctx.exception.status_code, 409)
        with self.assertRaises(Exception) as ctx:                      # cannot finish early
            await engine.finish(state["id"], USER)
        self.assertEqual(ctx.exception.status_code, 400)
        await engine.discard(state["id"], USER)
        await engine.start_test(USER, "java", "mcq")                   # allowed again

    async def test_ai_outage_leaves_no_half_started_test(self):
        self.llm.fail = True
        with self.assertRaises(Exception) as ctx:
            await engine.start_test(USER, "aiml", "mcq")
        self.assertEqual(ctx.exception.status_code, 503)
        self.assertEqual(self.db.sessions.docs, [])

    async def test_report_survives_bad_ai_output(self):
        original = self.llm.__call__

        async def broken(system, user, **kw):
            if '"strengths"' in user or '"days"' in user:
                return {"summary": None, "strengths": None, "days": "nope"}
            return await original(system, user, **kw)

        agents.chat_json = broken
        state = await engine.start_test(USER, "core", "mcq")
        await self.play(state["id"], ["wrong"] * 20)
        await engine.finish(state["id"], USER)
        rep = await engine.get_report(state["id"], USER)
        self.assertEqual(rep["report"]["label"], "Beginner")
        self.assertEqual(len(rep["report"]["roadmap"]), 15)            # rule-based fallback roadmap
        self.assertTrue(rep["report"]["feedback"]["improvements"])

    async def test_topics_are_valid(self):
        self.assertEqual(len(TOPICS), 10)
        for tid, t in TOPICS.items():
            self.assertGreaterEqual(len(t["concepts"]), 10 if tid != "aptitude" else 8, tid)
            self.assertTrue(all("." not in c for c in t["concepts"]), tid)


if __name__ == "__main__":
    unittest.main()
