"""Matchs inventés. Aucun réseau."""
from datetime import date
import unittest

import promises as p


class PromisesTests(unittest.TestCase):
    def test_rows(self):
        match = {"code": "PL", "day": "2027-01-02", "state": "termine", "probs": [.1, .2, .7], "result": [0, 1]}
        ledger = {"leagues": {"PL": {"open": True}, "ELC": {"trial": True}},
                  "matches": {"1": match, "2": {**match, "code": "ELC"}, "3": {**match, "state": "avant", "result": None}}}
        self.assertEqual(p.football(ledger), [(date(2027, 1, 2), .7, True)])
        game = {"start": "2027-01-03T01:00:00+00:00", "p": .25, "state": "termine", "score": [3, 1]}
        self.assertEqual(p.two_way({"1": game, "2": {**game, "score": [2, 2]}, "3": {**game, "state": "fige", "score": None}}),
                         [(date(2027, 1, 3), .75, False)])
        self.assertEqual((p.football(None), p.two_way(None), p.summary([])), ([], [], None))

    def test_view(self):
        rows = lambda good, n: [(date(2027, 1, 4), .7, i < good) for i in range(n)]
        for good, n, view in ((2, 8, "trop tôt pour juger"), (15, 30, "semble trop sûr de lui"), (16, 30, "pas d'écart net"), (70, 100, "pas d'écart net"), (55, 100, "semble trop sûr de lui"), (85, 100, "semble trop prudent")):
            self.assertEqual(p.summary(rows(good, n))["view"], view)

    def test_normal_range(self):
        self.assertEqual(p.summary([(date(2027, 1, 4), .7, True)] * 30)["normal"], (16, 26))

    def test_bands_and_weeks(self):
        rows = [(date(2027, 1, 3), .498, True), (date(2027, 1, 4), .66, False), (date(2027, 1, 10), .9, True)]
        self.assertEqual([x["n"] if x else 0 for _, x in p.bands(rows)], [0, 1, 1, 1])
        self.assertEqual([(w, x["n"]) for w, x in p.weeks(rows)], [(date(2027, 1, 4), 2), (date(2026, 12, 28), 1)])


if __name__ == "__main__":
    unittest.main()
