"""Données inventées uniquement. Aucun réseau, aucune vraie performance."""
from datetime import date, timedelta
import hashlib
from pathlib import Path
import random
import unittest
from unittest.mock import patch

import final_exam as f
import leagues_exam as x
import model3b as b


def rows(seasons, n=6, seed=1):
    rng, out = random.Random(seed), []
    for s in seasons:
        day = date(int(s[:4]), 8, 1)
        for h in range(n):
            for a in range(n):
                if h != a:
                    out.append(b.Match(s, day, f"c{h}", f"c{a}", rng.randrange(4), rng.randrange(3)))
                    day += timedelta(days=len(out) % 2)
    return out


def payload(extra=0, hole=False):
    names = ["Real Betis", "B", "C"]
    pairs = [(h, a) for h in names for a in names if h != a]
    games = [{"date": f"2021-09-{i+1:02d}", "team1": h, "team2": a, "score": {"ft": [1, 0]}}
             for i, (h, a) in enumerate(pairs + pairs[:extra])]
    if hole:
        games[0]["score"] = {}
    return {"matches": games}


class Store:
    def __init__(self, data=None):
        self.data, self.order = dict(data or {}), []

    def read(self, path):
        return (self.data[path], "x") if path in self.data else (None, None)

    def create(self, path, value):
        assert path not in self.data
        self.order.append(path)
        self.data[path] = value


class LeaguesExamTests(unittest.TestCase):
    def test_replay_is_the_first_exam_replay(self):
        history, final = rows(b.ALLOWED), rows((f.SEASON,), seed=2)
        self.assertEqual(x.replay(history + final, f.SEASON), f.replay(history, final))

    def test_same_day_results_never_used(self):
        data = rows(("2024", "2025"))
        last = max(m.day for m in data)
        changed = [m if m.day != last else b.Match(m.season, m.day, m.home, m.away, 9, 0) for m in data]
        self.assertEqual([p for _, p in x.replay(data, "2025")], [p for _, p in x.replay(changed, "2025")])

    @patch.dict(x.TEAMS, {"PD": 3, "ELC": 3})
    def test_archive_rules(self):
        got = x.open_rows("PD", "2021-22", payload(), {"Real Betis Balompié": "fd:1"})
        self.assertEqual(len(got), 6)
        self.assertEqual({m.home for m in got}, {"fd:1", "of:B", "of:C"})
        for bad in (payload(hole=True), payload(extra=1)):
            with self.assertRaises(f.ExamError):
                x.open_rows("PD", "2021-22", bad, {})
        self.assertEqual(len(x.open_rows("ELC", "2021-22", payload(extra=5), {})), 6)
        with self.assertRaises(f.ExamError):
            x.open_rows("ELC", "2021-22", payload(extra=4), {})

    def test_brazil_uses_local_day(self):
        data = {"source": "football-data.org", "season": "2026", "league": "BSA", "results": [
            {"kickoff": "2026-05-03T00:30:00+00:00", "teams": ["fd:1", "fd:2"], "score": [1, 1]}]}
        self.assertEqual(x.official_rows("BSA", "2026", data)[0].day, date(2026, 5, 2))

    def test_changed_data_refused(self):
        data = {"rows": ["2025|2025-05-01|a|b|1|0"]}
        with patch.dict(x.SHA, {"PD": x.digest(data)}):
            self.assertEqual(x.load("PD", data)[0].hg, 1)
            with self.assertRaises(f.ExamError):
                x.load("PD", {"rows": ["2025|2025-05-01|a|b|2|0"]})

    def test_marker_before_any_score_and_single_run(self):
        store, seen = Store(), []
        data = {"rows": ["2025|2025-05-01|a|b|1|0"]}

        def judge(code, _):
            seen.append(x.CLAIM in store.data)
            return {"passed": False}
        with patch.object(x, "build", return_value=data), patch.object(x, "judge", judge), \
                patch.dict(x.SHA, {c: x.digest(data) for c in x.SEASONS}):
            x.run(store)
            self.assertEqual(seen, [True] * 7)
            self.assertEqual(store.order[-2:], [x.CLAIM, x.REPORT])
            with self.assertRaises(f.ExamError):
                x.run(store)
            del store.data[x.REPORT]
            with self.assertRaises(f.ExamError):
                x.run(store)

    def test_store_paths(self):
        store = x.LeagueStore("github_pat_x")
        for path in (f.REPORT, "history/predictions/2026-27.json", "history/football-data.org/2025-26/PL.json"):
            with self.assertRaises(f.ExamError):
                store.read(path)
            with self.assertRaises(f.ExamError):
                store.create(path, {})
        with self.assertRaises(f.ExamError):
            store.create("history/football-data.org/2025-26/PD.json", {})

    def test_every_league_is_pinned_and_paths_readable(self):
        import private_store as ps
        self.assertEqual(set(x.SHA), set(x.SEASONS))
        self.assertEqual(x.OUTPUTS, ps.LEAGUE_PATHS)
        self.assertLessEqual(x.INPUTS, ps.SEASON_PATHS)

    def test_frozen_model(self):
        self.assertEqual(hashlib.sha256(Path(b.__file__).read_bytes()).hexdigest(), f.MODEL_SHA)

    def test_not_authorised(self):
        with patch.dict("os.environ", {"EXAM_AUTHORIZATION": x.AUTH}, clear=True), patch("builtins.print") as out:
            self.assertEqual(x.main(), 1)
        out.assert_called_once_with("Examen non autorisé.")


if __name__ == "__main__":
    unittest.main()
