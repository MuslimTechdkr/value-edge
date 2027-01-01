"""Matchs inventés. Aucun réseau."""
from datetime import date, datetime, timedelta, timezone
import unittest
from unittest.mock import patch

import sharp_model as s

NOW = datetime(2027, 1, 2, 9, tzinfo=timezone.utc)


def ledger(n=600, **change):
    """Favori annoncé à 70 %, gagnant quatre fois sur cinq."""
    return {"matches": {str(i): {"code": "PL", "day": (date(2027, 1, 4) + timedelta(days=i % 140)).isoformat(), "home": f"A{i}", "away": f"B{i}",
                                 "probs": [.7, .18, .12], "model": "P1-cotes", "state": "termine",
                                 "result": [[2, 0], [1, 1]][i % 5 == 0], **change} for i in range(n)}}


class SharpTests(unittest.TestCase):
    def test_formula(self):
        p = s.sharpen([.8, .12, .08])
        self.assertAlmostEqual(sum(p), 1)
        self.assertGreater(p[0], .8)
        self.assertEqual(max(s.sharpen([.0, .1, .9])), s.sharpen([.0, .1, .9])[2])

    def test_one_verdict_after_the_season(self):
        led = ledger()
        s.judge(led, NOW)
        self.assertIsNone(led["correction"]["verdict"])
        s.judge(led, s.WHEN)
        got = led["correction"]["verdict"]
        self.assertEqual((got["n"], got["passed"], got["favoris"]["P1"]["reel"]), (600, True, .8))
        with patch.object(s, "counted", side_effect=AssertionError):
            s.judge(led, s.WHEN)

    def test_only_p1_matches_of_the_period(self):
        for change in ({"model": "P0-xG"}, {"state": "fige"}, {"day": "2027-01-01"}, {"day": "2027-06-01"}):
            self.assertEqual(s.counted(ledger(3, **change)["matches"]), [])
        few = ledger(10)
        s.judge(few, s.WHEN)
        self.assertFalse(few["correction"]["verdict"]["passed"])

    def test_changed_formula_refused(self):
        with self.assertRaises(ValueError):
            s.judge({"matches": {}, "correction": {"sha256": "autre", "verdict": None}}, NOW)


if __name__ == "__main__":
    unittest.main()
