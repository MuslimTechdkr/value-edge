"""Noms courts. Analyses fictives, aucun réseau."""
from datetime import datetime, timezone
import unittest

import journal as j
import performance as perf


def entry(probs, **extra):
    return {"id": "fd:1", "home": "Arsenal FC", "away": "Ipswich Town FC", "probs": probs,
            "promoted": [False, True], "state": "avant", "result": None, **extra}


class JournalTests(unittest.TestCase):
    def test_yellow_follows_displayed_number(self):
        self.assertTrue(j.strong(entry([.496, .26, .244])))
        self.assertFalse(j.strong(entry([.484, .262, .254])))

    def test_names(self):
        for name, wanted in (("Arsenal FC", "Arsenal"), ("AFC Bournemouth", "Bournemouth"), ("AS Monaco FC", "Monaco"),
                             ("AC Milan", "AC Milan"), ("Bologna FC 1909", "Bologne"), ("SS Lazio", "Lazio"), ("Paris FC", "Paris FC")):
            self.assertEqual(j.short(name), wanted)
        self.assertEqual(j.plain("A*B [x](y) :red"), r"A\*B \[x\]\(y\) \:red")

    def test_double_chance(self):
        home, away = entry([.55, .25, .2]), entry([.1, .3, .6])
        self.assertEqual((perf.double(home), perf.double(home, 2), perf.double(away)), (80, 45, 90))
        rows = [entry(p, state="termine", result=r, code=c) for p, r, c in (
            ([.55, .25, .2], [1, 1], "PL"), ([.55, .25, .2], [0, 1], "PL"), ([.1, .3, .6], [0, 2], "PL"), ([.4, .3, .3], [1, 0], "PL"), ([.55, .25, .2], [1, 0], "ELC"))]
        ledger = {"leagues": {"PL": {"open": True}, "ELC": {"trial": True}}, "matches": dict(enumerate(rows))}
        self.assertEqual((perf.double_record(ledger), perf.double_record(None)), ((2, 3), (0, 0)))

    def test_surest_matches(self):
        def one(i, probs, hour=15, code="PL", **extra):
            return {**entry(probs, **extra), "id": str(i), "code": code, "day": "2027-01-02", "kickoff": f"2027-01-02T{hour}:00:00+00:00"}
        rows = [one(1, [.70, .2, .1]), one(2, [.1, .1, .8]), one(3, [.64, .2, .16]), one(4, [.9, .05, .05], code="ELC"),
                one(5, [.9, .05, .05], hour=11), one(6, [.7, .2, .1], state="termine", result=[2, 0]),
                one(7, [.1, .1, .8], state="termine", result=[1, 1]), one(8, [.5, .3, .2], state="termine", result=[1, 0]),
                one(9, [.9, .05, .05], code="ELC", state="termine", result=[1, 0])]
        ledger = {"leagues": {"PL": {"open": True}, "ELC": {"trial": True}}, "matches": {e["id"]: e for e in rows}}
        days = perf.sure(ledger, datetime(2027, 1, 2, 12, tzinfo=timezone.utc))
        self.assertEqual([e["id"] for e in days["2027-01-02"]], ["2", "1"])
        self.assertEqual(perf.sure_record(ledger), (1, 2))
        self.assertEqual((perf.sure(None, datetime.now(timezone.utc)), perf.sure_record(None)), ({}, (0, 0)))


if __name__ == "__main__":
    unittest.main()
