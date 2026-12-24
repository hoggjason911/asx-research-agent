"""Tests for the pieces in agent/your_turn.py. Each is skipped until you build that piece."""
import unittest
from datetime import date

from agent import your_turn
from agent.scripted import ScriptedClient, picks, says

PRICES = "Date,Close\n2026-08-21,2.50\n2026-08-19,2.10\n2026-08-14,2.00\n"


def built(function, *args):
    try:
        return function(*args)
    except NotImplementedError:
        raise unittest.SkipTest("not built yet") from None


class Piece1AgeNote(unittest.TestCase):
    BRIEF = date(2026, 12, 24)

    def test_old_news_gets_a_warning(self):
        # The real one: a story from 24 September in a brief written on 24 December.
        self.assertEqual(built(your_turn.age_note, date(2026, 9, 24), self.BRIEF),
                         "This is 91 days old, so look for newer news.")

    def test_recent_news_gets_nothing(self):
        self.assertEqual(built(your_turn.age_note, date(2026, 12, 20), self.BRIEF), "")

    def test_exactly_60_days_is_still_fine(self):
        self.assertEqual(built(your_turn.age_note, date(2026, 10, 25), self.BRIEF), "")
        self.assertEqual(built(your_turn.age_note, date(2026, 10, 24), self.BRIEF),
                         "This is 61 days old, so look for newer news.")

    def test_no_date(self):
        self.assertEqual(built(your_turn.age_note, None, self.BRIEF), "The source gives no date.")


class Piece2PriceChange(unittest.TestCase):
    def test_uses_last_close_before_a_weekend(self):
        # 16 August 2026 is a Sunday, so the last close is Friday the 14th.
        self.assertEqual(
            built(your_turn.price_change, PRICES, "2026-08-16", "2026-08-21"),
            {"start_close": 2.0, "end_close": 2.5, "change_percent": 25.0},
        )

    def test_a_fall_is_negative(self):
        got = built(your_turn.price_change, "Date,Close\n2026-01-05,4.00\n2026-01-06,3.00\n", "2026-01-05", "2026-01-06")
        self.assertEqual(got["change_percent"], -25.0)

    def test_no_price_early_enough(self):
        try:
            your_turn.price_change(PRICES, "2020-01-01", "2026-08-21")
        except NotImplementedError:
            self.skipTest("not built yet")
        except ValueError:
            return
        self.fail("should raise ValueError")


class Piece3NewFacts(unittest.TestCase):
    def test_only_new_quotes_come_back(self):
        old = {"facts": [{"text": "a", "quote": "Revenue was  $84.2 million"}]}
        repeat = {"text": "worded differently", "quote": "revenue was $84.2 million"}
        fresh = {"text": "b", "quote": "The Chair will retire in November"}
        self.assertEqual(built(your_turn.new_facts, old, {"facts": [repeat, fresh]}), [fresh])


class Piece4SecondOpinion(unittest.TestCase):
    def test_reads_the_verdict(self):
        client = ScriptedClient(says(picks("verdict", supported=False, reason="The quote says it fell.")))
        fact = {"text": "Profit rose to $6.1 million.", "quote": "Profit fell to $6.1 million", "source_id": "S1"}
        self.assertEqual(built(your_turn.second_opinion, client, fact), (False, "The quote says it fell."))
        self.assertIn("Profit fell to $6.1 million", str(client.requests[0]["messages"]))


if __name__ == "__main__":
    unittest.main()
