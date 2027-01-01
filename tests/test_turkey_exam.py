"""Matchs inventés. Aucun réseau, aucun résultat réel."""
from datetime import date, timedelta
import random
import unittest
from unittest.mock import patch

import turkey_exam as t
from private_store import UK_CLAIM, UK_EXAM, UK_LEAGUES, uk_path


def rows(code, awarded=0):
    rng, out = random.Random(3), []
    pairs = [(f"C{h}", f"C{a}") for h in range(18) for a in range(18) if h != a]
    for season in ("2023-24", t.LEARN, t.EXAM):
        rng.shuffle(pairs)
        start = date(int(season[:4]), 8, 10)
        for i, (h, a) in enumerate(pairs):
            given = code == "TSL" and season == "2023-24" and i < awarded
            stats = ["", "", "", ""] if given else ["10", "8", "4", "3"]
            out.append("|".join([season, (start + timedelta(days=i // 9 * 7)).isoformat(), "17:00", h, a, str(rng.randint(0, 3)),
                                 str(rng.randint(0, 2)), *stats, "2.1", "3.3", "3.5", "2.05", "3.4", "3.6"]))
    return out


class Store:
    def __init__(self):
        self.data = {uk_path(c): {"league": c, "rows": rows(c, t.AWARDED)} for c in UK_LEAGUES}
        self.order = []

    def read(self, path):
        return (self.data[path], "x") if path in self.data else (None, None)

    def create(self, path, value):
        assert path not in self.data
        self.order.append(path)
        self.data[path] = value


class TurkeyTests(unittest.TestCase):
    def test_full_run_once(self):
        store = Store()
        sha = {c: t.digest(store.data[uk_path(c)]["rows"]) for c in UK_LEAGUES}
        with patch.object(t, "SHA", sha), patch.object(t.f, "DRAWS", 50), patch.object(t.b, "BOOTSTRAP", 50):
            t.run(store)
            self.assertEqual(store.order, [UK_CLAIM, UK_EXAM])
            report = store.data[UK_EXAM]
            self.assertEqual(report["turkey"]["n"], 306)
            self.assertEqual(report["bookmakers"]["all"]["n"], 306 * len(UK_LEAGUES))
            self.assertEqual(report["bookmakers"]["mix"]["learn_n"], 306 * len(UK_LEAGUES))
            with self.assertRaises(t.ExamError):
                t.run(store)

    def test_changed_data_refused(self):
        for change in (lambda r: r[:-1], lambda r: r[:-1] + [r[-1].replace("|17:00|", "|18:00|")]):
            data = {"league": "TSL", "rows": rows("TSL", t.AWARDED)}
            with patch.dict(t.SHA, {"TSL": t.digest(data["rows"])}):
                t.load("TSL", data)
                with self.assertRaises(t.ExamError):
                    t.load("TSL", {**data, "rows": change(data["rows"])})

    def test_awarded_games_only_in_training(self):
        lines = rows("TSL", t.AWARDED)
        with patch.dict(t.SHA, {"TSL": t.digest(lines)}):
            self.assertEqual(len(t.load("TSL", {"league": "TSL", "rows": lines})), 306 * 3 - t.AWARDED)
        bad = lines[:-1] + [lines[-1].replace("|10|8|4|3|", "|||||")]
        with patch.dict(t.SHA, {"TSL": t.digest(bad)}), self.assertRaises(t.ExamError):
            t.load("TSL", {"league": "TSL", "rows": bad})

    def test_margin_bets_and_mix(self):
        self.assertAlmostEqual(sum(t.fair(["2.05", "3.4", "3.6"])), 1)
        self.assertIsNone(t.fair(["2", "", "3"]))
        win, lose = (t.b.Match(t.EXAM, date(2025, 9, 1), "A", "B", *s) for s in ((1, 0), (0, 1)))
        p = {"poisson": [.6, .2, .2], "book": [.5, .25, .25], "open": [2.0, 4.0, 4.0]}
        self.assertEqual(t.bets([(win, p), (lose, p)]), {"n": 2, "profit": 0.0, "return": 0.0})
        self.assertEqual(t.bets([(win, {**p, "open": None})])["n"], 0)
        self.assertEqual(t.mix([(win, p)], 0)[0][1]["poisson"], p["book"])
        self.assertAlmostEqual(t.mix([(win, p)], 1)[0][1]["poisson"][0], .6)


if __name__ == "__main__":
    unittest.main()
