"""Matchs inventés. Aucun réseau."""
from datetime import datetime, timezone
import unittest

import markets as m


def game(i, goals, **change):
    return {"id": str(i), "code": "PL", "day": "2027-01-03", "kickoff": "2027-01-03T15:00:00+00:00", "goals": goals, "model": "P1-cotes",
            "state": "avant", "result": None, **change}


def book(*games):
    return {"leagues": {"PL": {"open": True}, "ELC": {"trial": True}}, "matches": {g["id"]: g for g in games}}


class MarketsTests(unittest.TestCase):
    def test_football_chances(self):
        low, high = m.football([.8, .6]), m.football([2.6, 1.6])
        for name in low:
            self.assertTrue(0 < low[name] < high[name] < 1)
        self.assertGreater(high["+1,5"], high["+2,5"])

    def test_one_team_and_handicap(self):
        few, many = m.team(.9), m.team(2.4)
        self.assertTrue(many["+0,5"] > many["+1,5"] > many["+2,5"] > few["+2,5"])
        (home, a), (away, b) = m.handicap([2.4, .7]), m.handicap([.7, 2.4])
        self.assertEqual((home, away), (True, False))
        self.assertEqual(a, b)
        self.assertGreater(a["favori -1,5"], a["favori -2,5"])
        self.assertAlmostEqual(a["favori -1,5"] + a["autre +1,5"], 1)

    def test_double_chance_with_goals(self):
        p = m.double_and_goals([2.4, .7], True)
        self.assertAlmostEqual(p, m.double_and_goals([.7, 2.4], False))
        self.assertTrue(m.double_and_goals([2.4, .7], False) < p < 1)

    def test_basketball_is_symmetric_and_ordered(self):
        (home, a), (away, b) = m.basketball(.8), m.basketball(.2)
        self.assertEqual((home, away), (True, False))
        for line in m.LINES:
            self.assertAlmostEqual(a[line], b[line])
        self.assertTrue(.8 > a[3.5] > a[6.5] > a[9.5])

    def test_coming_keeps_only_open_leagues_and_this_model(self):
        led = book(game(1, [1.5, 1.]), game(2, [1.5, 1.], code="ELC"), game(3, [1.5, 1.], model="P0-xG"), game(4, [1.5, 1.], state="fige"))
        days = m.coming(led, datetime(2027, 1, 3, 9, tzinfo=timezone.utc))
        self.assertEqual([e["id"] for e in days["2027-01-03"]], ["1"])
        self.assertEqual((m.coming(led, datetime(2027, 1, 3, 15, tzinfo=timezone.utc)), m.coming(None, datetime.now(timezone.utc))), ({}, {}))

    def test_records(self):
        done = {"state": "termine"}
        led = book(game(1, [2.9, 1.6], result=[3, 1], **done), game(2, [.8, .5], result=[2, 2], **done),
                   game(3, [1.4, 1.1], result=[2, 2], **done), game(4, [2.9, 1.6], result=[3, 1], **{**done, "day": "2027-01-01"}))
        got = m.football_record(led)
        self.assertEqual((got["+2,5"], got["equipe +1,5"], got["autre +1,5"]), ((1, 2), (1, 1), (2, 2)))
        nba = {str(i): {"state": "termine", "day": "2027-01-02", "p": p, "score": s}
               for i, (p, s) in enumerate(((.1, [90, 100]), (.9, [100, 95]), (.55, [100, 80]), (.9, [100, 80])))}
        self.assertEqual(m.basketball_record(nba), (2, 3))
        self.assertEqual((m.football_record(None)["+2,5"], m.basketball_record(None)), ((0, 0), (0, 0)))


if __name__ == "__main__":
    unittest.main()
