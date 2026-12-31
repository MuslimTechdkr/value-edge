"""Matchs et joueurs inventés. Aucun réseau, aucune vraie performance."""
from collections import defaultdict
from datetime import date, timedelta
import random
import unittest
from unittest.mock import patch

import nba_exam as x
import nba_model as m
from private_store import NBA_CLAIM, NBA_EXAM

DAY = date(2025, 11, 5)


def season(year, skill=True, days=60, seed=1):
    rng, out = random.Random(seed + year), []
    for d in range(days):
        order = list(range(30))
        rng.shuffle(order)
        for h, a in zip(order[::2], order[1::2]):
            gap = round(rng.gauss((a - h) * .8 * skill + 2, 11)) or 1
            out.append(m.Game(year, date(year, 10, 20) + timedelta(days=2 * d), str(h), str(a), 110 + gap, 110))
    return out


def with_star(days=6):
    """L'équipe a : la star s joue 36 minutes avec un gros apport ; r est un remplaçant."""
    games = [m.Game(2025, DAY + timedelta(days=3 * i), "a", "b", 110, 100) for i in range(days)]
    sheet = {"s": (36., 40.), "r": (10., 5.)}
    return games, {(g.day, "a"): sheet for g in games}


class NbaModelTests(unittest.TestCase):
    def test_missing_star_lowers_the_chance_and_bench_player_does_not(self):
        state, _ = m.walk(*with_star())
        d = DAY + timedelta(days=40)
        full = state.predict(d, "a", "b", {}, {})
        self.assertLess(state.predict(d, "a", "b", {"s": 1.}, {}), full - .05)
        self.assertEqual(state.predict(d, "a", "b", {"r": 1.}, {}), full)
        doubt = state.predict(d, "a", "b", {"s": m.WEIGHTS["D"]}, {})
        self.assertTrue(state.predict(d, "a", "b", {"s": 1.}, {}) < doubt < full)
        self.assertGreater(state.predict(d, "b", "a", {}, {"s": 1.}), state.predict(d, "b", "a", {}, {}))

    def test_traded_player_leaves_his_old_team(self):
        state, _ = m.walk(*with_star())
        state.squads.learn("c", 2025, {"s": (36., 40.)})
        self.assertEqual(state.squads.regulars("a", 2025), {})
        self.assertIn("s", state.squads.regulars("c", 2025))

    def test_new_season_waits_for_first_appearance(self):
        state, _ = m.walk(*with_star())
        self.assertEqual(state.squads.regulars("a", 2026), {})

    def test_same_day_report_and_scores_never_used(self):
        games, sheets = with_star()
        last = games[-1]
        base = m.walk(games, sheets, 2025, {last.day - timedelta(days=1): {}})[1][-1][1]
        today = m.walk(games, sheets, 2025, {last.day - timedelta(days=1): {}, last.day: {"a": {"s": "O"}}})[1][-1][1]
        eve = m.walk(games, sheets, 2025, {last.day - timedelta(days=1): {"a": {"s": "O"}}})[1][-1][1]
        self.assertEqual(base, today)
        self.assertLess(eve, base)
        changed = games[:-1] + [last._replace(hp=60, ap=140)]
        other = {**sheets, (last.day, "a"): {"r": (40., 1.)}}
        self.assertEqual(m.walk(changed, other, 2025, {})[1][-1][1], m.walk(games, sheets, 2025, {})[1][-1][1])

    def test_old_report_ignored(self):
        self.assertEqual(m.known_before({DAY - timedelta(days=4): {"a": {"s": "O"}}}, DAY, "a"), {})
        self.assertEqual(m.known_before({DAY - timedelta(days=2): {"a": {"s": "O"}}}, DAY, "a"), {"s": m.WEIGHTS["O"]})

    def test_team_without_sheet_is_not_punished(self):
        state, _ = m.walk(*with_star())
        self.assertEqual(state.played_without("a", None), {})

    def test_dates_must_increase(self):
        s = m.State()
        s.prepare(2025, DAY)
        s.update(DAY, [], {})
        with self.assertRaises(ValueError):
            s.prepare(2025, DAY)


class NbaExamTests(unittest.TestCase):
    def test_real_skill_passes_and_pure_luck_fails(self):
        with patch.object(x, "SIMULATIONS", 400), patch.object(x, "BLOCK_DRAWS", 300):
            get = lambda skill: x.judge(m.walk([g for y in (2023, 2024, 2025) for g in season(y, skill)], {}, 2025)[1])
            self.assertTrue(get(True)["gates"]["log_loss"])
            self.assertFalse(get(False)["passed"])

    def test_bookmaker_only_before_match(self):
        rows = [(m.Game(2026, date(2026, 12, 20), "1", "2", 110, 100), .5, .55)]
        line = "2026-12-20|2026-12-21T01:00:00+00:00|1|2|-300|250"
        got = x.bookmaker({"rows": [line]}, rows)
        self.assertEqual(got["n"], 1)
        self.assertLess(got["book_log_loss"], got["log_loss"])
        self.assertEqual(x.bookmaker({"rows": [line.replace("2026-12-20|", "2026-12-22|")]}, rows), {"n": 0})

    def store(self, sha="sha"):
        data = {"history/nba/" + k: {} for k in x.SHA}
        order = []

        class Store:
            def read_nba(self, path):
                return (data[path], sha) if path in data else (None, None)

            def write_nba(self, path, value, _):
                order.append(path)
                data[path] = value
        return Store(), data, order

    def run_exam(self, store, retro=1, real=1):
        games = lambda y, _: [m.Game(y, date(2026, 12, 1), "1", "2", 1, 0)] * (y >= x.LAST - 1)
        with patch.dict(x.SHA, {k: "sha" for k in x.SHA}), patch.object(x, "games", games), \
                patch.object(x, "sheets", return_value={}), patch.object(x, "reports", return_value=defaultdict(dict)), \
                patch.object(x, "COUNT", {"retro": retro, "reel": real}), patch.object(x, "bookmaker", return_value={}), \
                patch.object(m, "walk", side_effect=lambda g, *a: (None, [(k, .5, .5) for k in g if k.season == a[1]])), \
                patch.object(x, "judge", side_effect=self.judges):
            x.run(store)

    def test_marker_first_single_run_and_both_parts_needed(self):
        store, data, order = self.store()
        seen = []
        answers = iter([True, False])
        self.judges = lambda rows: (seen.append(NBA_CLAIM in data), {"passed": next(answers)})[1]
        self.run_exam(store)
        self.assertEqual((order, seen), ([NBA_CLAIM, NBA_EXAM], [True, True]))
        self.assertFalse(data[NBA_EXAM]["passed"])
        with self.assertRaises(x.ExamError):
            self.run_exam(store)

    def test_wrong_count_or_changed_data_stop_before_marker(self):
        self.judges = lambda rows: {"passed": True}
        store, data, order = self.store()
        with self.assertRaises(x.ExamError):
            self.run_exam(store, real=2)
        store, _, second = self.store(sha="autre")
        with self.assertRaises(x.ExamError):
            self.run_exam(store)
        self.assertEqual(order + second, [])

    def test_not_authorised(self):
        with patch.dict("os.environ", {"EXAM_AUTHORIZATION": x.AUTH}, clear=True), patch("builtins.print") as out:
            self.assertEqual(x.main(), 1)
        out.assert_called_once_with("Examen non autorisé.")


if __name__ == "__main__":
    unittest.main()
