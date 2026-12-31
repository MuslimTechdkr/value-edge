"""Matchs inventés. Aucun réseau, aucune vraie performance."""
from datetime import date, timedelta
import random
import unittest
from unittest.mock import patch

import nba_exam as x
import nba_model as m
from private_store import NBA_CLAIM, NBA_EXAM, nba_path


def season(year, skill=True, days=60, seed=1):
    rng, out = random.Random(seed + year), []
    for d in range(days):
        order = list(range(30))
        rng.shuffle(order)
        for h, a in zip(order[::2], order[1::2]):
            edge = (a - h) * .8 if skill else 0
            gap = round(rng.gauss(edge + 2, 11)) or 1
            out.append(m.Game(year, date(year, 10, 20) + timedelta(days=2 * d), str(h), str(a), 110 + gap, 110))
    return out


class NbaExamTests(unittest.TestCase):
    def test_same_day_scores_never_used(self):
        data = season(2024)
        last = max(g.day for g in data)
        changed = [g if g.day != last else g._replace(hp=60, ap=140) for g in data]
        get = lambda rows: [p for _, p, _ in m.walk(rows, 2024)[1]]
        self.assertEqual(get(data), get(changed))

    def test_tired_team_and_home(self):
        s = m.State()
        d = date(2025, 11, 5)
        self.assertGreater(s.predict(d, "a", "b"), .5)
        s.last["a"] = d - timedelta(days=1)
        self.assertLess(s.predict(d, "a", "b"), .5)
        self.assertEqual(m.State().predict(date(2020, 8, 5), "a", "b"), .5)

    def test_dates_must_increase(self):
        s = m.State()
        s.prepare(2025, date(2025, 11, 5))
        s.update(date(2025, 11, 5), [])
        with self.assertRaises(ValueError):
            s.prepare(2025, date(2025, 11, 5))

    def test_real_skill_passes_and_pure_luck_fails(self):
        with patch.object(x, "SIMULATIONS", 400), patch.object(x, "BLOCK_DRAWS", 300):
            self.assertTrue(x.judge(season(2023) + season(2024) + season(2025))["gates"]["log_loss"])
            self.assertFalse(x.judge([g for y in (2023, 2024, 2025) for g in season(y, skill=False)])["passed"])

    def test_marker_first_then_single_run(self):
        order, data = [], {}

        class Store:
            def read_nba(self, path):
                return (data[path], "sha") if path in data else (None, None)

            def write_nba(self, path, value, sha):
                order.append(path)
                data[path] = value
        for y in x.SHA:
            data[nba_path(y)] = {}
        with patch.dict(x.SHA, {y: "sha" for y in x.SHA}), patch.object(x, "games", return_value=[0]), \
                patch.object(x, "COUNT", 1), \
                patch.object(x, "judge", side_effect=lambda g: {"marker": NBA_CLAIM in data}):
            x.run(Store())
            self.assertEqual(order, [NBA_CLAIM, NBA_EXAM])
            self.assertTrue(data[NBA_EXAM]["marker"])
            with self.assertRaises(x.ExamError):
                x.run(Store())

    def test_changed_data_refused(self):
        class Store:
            def read_nba(self, path):
                return (None, None) if "exam" in path else ({}, "autre")
        with self.assertRaises(x.ExamError):
            x.run(Store())

    def test_not_authorised(self):
        with patch.dict("os.environ", {"EXAM_AUTHORIZATION": x.AUTH}, clear=True), patch("builtins.print") as out:
            self.assertEqual(x.main(), 1)
        out.assert_called_once_with("Examen non autorisé.")


if __name__ == "__main__":
    unittest.main()
