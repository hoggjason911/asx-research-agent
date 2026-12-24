"""Tests for choosing companies and running a whole list. Free: a made-up run stands in for Claude."""
import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import demo
import run_list
from agent import runs
from agent.company import Company, read_code, read_list
from agent.loop import Result
from agent.sources import Source
from agent.ways_to_run import CantRun


class Codes(unittest.TestCase):
    def test_asx_unless_it_says_otherwise(self):
        self.assertEqual(read_code("bhp"), Company("ASX", "BHP"))
        self.assertEqual(read_code("BHP.AX"), Company("ASX", "BHP"))
        self.assertEqual(read_code("nasdaq:aapl", "Apple"), Company("NASDAQ", "AAPL", "Apple"))
        self.assertEqual(str(read_code("TSE:7203")), "TSE: 7203")

    def test_claude_is_told_which_exchange(self):
        told = runs.task_for(read_code("NASDAQ:AAPL", "Apple"))
        for words in ("Apple", "AAPL", "Nasdaq", "another company on another exchange"):
            self.assertIn(words, told)

    def test_bad_codes(self):
        for text in ("MARS:ABC", "", "ASX:", "../../x", "BHP BHP"):
            with self.assertRaises(ValueError, msg=text):
                read_code(text)

    def test_the_list_that_comes_with_it(self):
        companies = read_list(run_list.HERE / "companies.csv")
        self.assertEqual(len(companies), 15)
        self.assertTrue(all(c.name for c in companies))


class WholeList(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)
        self.briefs, self.downloads = self.home / "briefs", self.home / "downloads"
        self.downloads.mkdir()
        self.list = self.home / "list.csv"
        self.list.write_text("exchange,code,name\nASX,AAA,One\nNASDAQ,BBB,Two\nTSE,1234,Three\nLSE,DDD,Four\n")
        self.asked = []
        self.outcomes = {}      # code -> a Result or an error, instead of a good brief

    def fake_run(self, task, toolbox, say=print):
        code = task.split("code ")[1].split()[0]
        self.asked.append(code)
        outcome = self.outcomes.get(code)
        if isinstance(outcome, BaseException):
            raise outcome
        if outcome:
            return outcome
        toolbox.sources["S1"] = Source("S1", "Results", "https://example.com/results", "...")
        toolbox.sources["S2"] = Source("S2", "Not used", "https://example.com/other", "...")
        brief = {"company": f"Company ({code})", "facts": [demo.REVENUE], "open_questions": ["Why?"]}
        return Result(brief, toolbox, "the brief passed every check", steps=3, cost=0.1, trace=["submit_brief"])

    def run_it(self, *arguments):
        arguments = ["run_list.py", "--list", str(self.list), "--copy-to", str(self.downloads), *arguments]
        out = io.StringIO()
        out.reconfigure = lambda **_: None
        with (mock.patch.object(runs, "BRIEFS", self.briefs), mock.patch.object(run_list, "BRIEFS", self.briefs),
              mock.patch.object(run_list, "latest", lambda c: runs.latest(c, self.briefs)),
              mock.patch.object(run_list, "save", lambda c, r, w: runs.save(c, r, w, folder=self.briefs)),
              mock.patch.dict(run_list.WAYS, {"plan": self.fake_run}), mock.patch("sys.argv", arguments),
              contextlib.redirect_stdout(out)):
            code = run_list.main()
        return code, out.getvalue()

    def sent(self):
        return json.loads((self.downloads / "all-briefs.txt").read_text(encoding="utf-8"))["briefs"]

    def test_runs_them_all_then_has_nothing_left(self):
        code, _ = self.run_it()
        self.assertEqual((code, self.asked), (0, ["AAA", "BBB", "1234", "DDD"]))
        first = self.sent()[0]
        self.assertEqual((first["exchange"], first["code"], first["name"]), ("ASX", "AAA", "One"))
        self.assertEqual(list(first["sources"]), ["S1"])
        self.run_it()
        self.assertEqual(len(self.asked), 4)
        self.run_it("--again", "--max", "1")
        self.assertEqual(self.asked[4:], ["AAA"])
        self.assertEqual(len(self.sent()), 4)

    def test_stops_at_the_limit_and_carries_on_later(self):
        self.outcomes["1234"] = Result(None, None, "limit", hit_limit=True, limit_resets_at=1_800_000_000)
        code, out = self.run_it()
        self.assertEqual((code, self.asked), (1, ["AAA", "BBB", "1234"]))
        self.assertIn("limit is reached", out)
        self.assertIn("resets at", out)
        self.assertIn("run the same command again", out)
        self.assertEqual(len(self.sent()), 2)
        self.outcomes.clear()
        self.assertEqual(self.run_it()[0], 0)
        self.assertEqual(self.asked[3:], ["1234", "DDD"])

    def test_one_failure_doesnt_stop_the_rest(self):
        self.outcomes["BBB"] = Result(None, None, "it used all 20 steps")
        _, out = self.run_it()
        self.assertEqual(len(self.asked), 4)
        self.assertIn("No brief for: NASDAQ: BBB", out)

    def test_three_failures_in_a_row_do(self):
        for code in ("AAA", "BBB", "1234"):
            self.outcomes[code] = Result(None, None, "something broke")
        self.run_it()
        self.assertEqual(len(self.asked), 3)

    def test_ctrl_c_and_sign_in_problems(self):
        self.outcomes = {"BBB": KeyboardInterrupt()}
        self.assertIn("You stopped it", self.run_it()[1])
        self.assertEqual(len(self.sent()), 1)
        self.outcomes = {"BBB": CantRun("Sign in first")}
        self.assertIn("Sign in first", self.run_it()[1])


if __name__ == "__main__":
    unittest.main()
