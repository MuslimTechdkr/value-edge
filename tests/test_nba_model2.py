"""Nouveau modèle NBA. Joueurs et matchs inventés, aucun réseau."""
from datetime import date, timedelta
from pathlib import Path
import tempfile
import unittest

import nba_exam as x
import nba_exam3 as e3
import nba_model2 as m
from nba_model import Game

START = date(2026, 1, 1)


def sheet(base, star=40.):
    return {f"{base}{i}": (24., star if i == 0 else 12.) for i in range(10)}


def season(n=12):
    games, sheets = [], {}
    for k in range(n):
        day = START + timedelta(days=2 * k)
        games.append(Game(2025, day, "1", "2", 110, 100))
        sheets[day, "1"], sheets[day, "2"] = sheet("a"), sheet("b")
    return games, sheets


class ModelTests(unittest.TestCase):
    def state(self):
        games, sheets = season()
        return m.replay(games, sheets, lambda *a: {}, lambda g: False)[0]

    def test_absent_star(self):
        s, day = self.state(), START + timedelta(days=30)
        full = s.predict(day, "1", "2", {}, {})
        self.assertLess(s.predict(day, "1", "2", {"a0": 1.}, {}), full)
        self.assertLess(s.predict(day, "1", "2", {"a0": 1.}, {}), s.predict(day, "1", "2", {"a3": 1.}, {}))
        self.assertGreater(s.predict(day, "1", "2", {}, {"b0": 1.}), full)

    def test_winner_gets_better(self):
        s = self.state()
        self.assertGreater(s.notes["1"], 0)
        self.assertAlmostEqual(s.notes["1"], -s.notes["2"])

    def test_traded_player_follows_his_new_team(self):
        s, day = self.state(), START + timedelta(days=30)
        before = s.strength("2", day, {})
        s.learn("2", day, {"a0": (24., 40.)})
        self.assertGreater(s.strength("2", day, {}), before)
        self.assertNotIn("a0", s.members["1"])

    def test_no_peeking(self):
        games, sheets = season()
        whole = m.replay(games, sheets, lambda *a: {}, lambda g: True)[1]
        other = [g._replace(hp=80) if g.day == games[-1].day else g for g in games]
        self.assertEqual([p for _, p, _ in whole], [p for _, p, _ in m.replay(other, sheets, lambda *a: {}, lambda g: True)[1]])
        s = self.state()
        with self.assertRaises(ValueError):
            s.prepare(2025, START)

    def test_exam_never_twice(self):
        with tempfile.TemporaryDirectory() as folder:
            report = Path(folder) / "r.json"
            report.write_text("{}")
            with self.assertRaises(x.ExamError):
                e3.main(folder, report)


if __name__ == "__main__":
    unittest.main()
