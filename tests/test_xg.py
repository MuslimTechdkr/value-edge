"""Matchs et xG inventés. Aucun réseau."""
from copy import deepcopy
from datetime import date, datetime, timedelta, timezone
import random
import unittest
from unittest.mock import patch

import model3b as b
import predict as p
import xg_data as d
import xg_model as x

AT = datetime(2026, 12, 31, 18, tzinfo=timezone.utc)


def rows(seasons=("2023-24", "2024-25", "2025-26"), n=6):
    rng, out = random.Random(3), []
    for s in seasons:
        day = date(int(s[:4]), 8, 1)
        for h in range(n):
            for a in range(n):
                if h != a:
                    out.append(b.Match(s, day, f"c{h}", f"c{a}", rng.randrange(4), rng.randrange(3)))
                    day += timedelta(days=3)
    return out


def goals_as_xg(games, shift=0.):
    return {(m.season, m.home, m.away): (m.hg + shift, float(m.ag)) for m in games}


def source(games):
    return [(m.day, "X" + m.home, "X" + m.away, (m.hg, m.ag), (1.5, .5)) for m in games]


class XgModelTests(unittest.TestCase):
    def predict(self, state, day=date(2026, 7, 20)):
        return p.analyse(state, day, [("c0", "c1")])["c0", "c1"]["probs"]

    def test_same_as_p0_when_every_change_is_off(self):
        games = rows()
        with patch.multiple(x, HALF=365, PRIOR=8, SHARE=0.):
            for one, two in zip(self.predict(p.state_after(games)), self.predict(p.state_after(games, goals_as_xg(games, 2.)))):
                self.assertAlmostEqual(one, two, places=4)

    def test_xg_equal_to_goals_changes_nothing(self):
        games = rows()
        self.assertEqual(self.predict(p.state_after(games, goals_as_xg(games))), self.predict(p.state_after(games, {})))

    def test_recent_xg_ignored(self):
        games = rows()
        last = games[-1]
        only = {(last.season, last.home, last.away): (9., 0.)}
        soon, later = last.day + timedelta(days=x.LAG), last.day + timedelta(days=x.LAG + 1)
        with patch.object(p, "CURRENT", last.season):
            self.assertEqual(self.predict(p.state_after(games, only), soon), self.predict(p.state_after(games, {}), soon))
            self.assertNotEqual(self.predict(p.state_after(games, only), later), self.predict(p.state_after(games, {}), later))

    def test_link_needs_same_score_and_date(self):
        games = rows()
        good = source(games)
        self.assertEqual(len(x.link(games, good)), len(games))
        day, home, away, score, xg = good[5]
        for bad in ((day, home, away, (score[0] + 1, score[1]), xg), (day + timedelta(days=9), home, away, score, xg)):
            self.assertEqual(len(x.link(games, good[:5] + [bad] + good[6:])), len(games) - 1)
        self.assertEqual(x.coverage(games, x.link(games, good)), 1)

    def test_falls_back_to_p0(self):
        games = rows()

        class Store:
            answer = None

            def read(self, _):
                if isinstance(self.answer, Exception):
                    raise self.answer
                return self.answer, "x"
        store = Store()
        lines = [f"{day}|{h}|{a}|{s[0]}|{s[1]}|{g[0]}|{g[1]}" for day, h, a, s, g in source(games)]
        self.assertIsNone(p.expected_goals(store, "PL", games))
        for answer in ({"rows": lines[:40]}, {"rows": ["abîmé"]}, p.StorageError("x")):
            store.answer = answer
            self.assertIsNone(p.expected_goals(store, "PL", games))
        store.answer = {"rows": lines}
        self.assertEqual(len(p.expected_goals(store, "PL", games)), len(games))
        self.assertIsNone(p.expected_goals(store, "ELC", games))

    def test_both_models_recorded_and_locked(self):
        games = rows()
        clubs = {f"fd:{i}": f"c{i}" for i in range(6)}
        kick = AT + timedelta(days=2)
        item = {"id": "fd:9", "code": "PL", "day": kick.date().isoformat(), "time": kick.strftime("%H:%M"), "status": "Programmé",
                "teams": [{"id": "fd:0", "name": "A"}, {"id": "fd:1", "name": "B"}]}
        cal = {"state": "Calendrier reçu", "matches": [item]}
        plain, mixed = {}, {}
        p.update_matches(plain, "PL", cal, {"results": []}, games, clubs, AT)
        p.update_matches(mixed, "PL", cal, {"results": []}, games, clubs, AT, goals_as_xg(games, 1.))
        self.assertEqual((plain["fd:9"]["model"], mixed["fd:9"]["model"]), ("P0", x.NAME))
        self.assertEqual(plain["fd:9"]["probs"], mixed["fd:9"]["p0"])
        self.assertNotEqual(mixed["fd:9"]["probs"], mixed["fd:9"]["p0"])
        for change in ({"p0": [1, 0, 0]}, {"model": "P0"}):
            bad = deepcopy(mixed)
            bad["fd:9"].update(change)
            with self.assertRaises(p.PredictionError):
                p.check_locked(mixed, bad, kick)

    def test_older_entries_without_the_new_fields_stay_valid(self):
        old = {"fd:1": {"id": "fd:1", "day": "2026-12-30", "kickoff": "2026-12-30T12:00:00+00:00", "result": None,
                        "computed": "2026-12-30T10:00:00+00:00", **{k: 1 for k in ("home", "away", "probs", "ref", "goals", "results_until")}}}
        p.check_locked(old, deepcopy(old), AT)


class XgDataTests(unittest.TestCase):
    def text(self, count=800, **change):
        head = "match_date,country,league,home_team,away_team,home_score,away_score,xg_home,xg_away"
        out = [head]
        for country, league in d.XG_LEAGUES.values():
            out += [f"2025-01-01,{country},{league},H{i},A,1,0,{change.get('xg', 1.2)},0.4" for i in range(count)]
        return "\n".join(out + ["2025-01-01,Chine,Autre,H,A,1,0,1,1", f"2022-01-01,England,Premier League,H,A,1,0,1,1"])

    def test_only_our_leagues_and_seasons(self):
        got = d.split(self.text())
        self.assertEqual({k: len(v) for k, v in got.items()}, {k: 800 for k in d.XG_LEAGUES})
        self.assertEqual(d.read({"rows": got["PL"][:1]})[0][3:], ((1, 0), (1.2, .4)))

    def test_bad_or_short_file_refused(self):
        for text in (self.text(count=10), self.text(xg=99), self.text(xg="nan"), "a,b\n1,2"):
            with self.assertRaises(d.XgError):
                d.split(text)

    def test_once_a_day(self):
        class Store:
            data = {}

            def read_xg(self, path):
                return (deepcopy(self.data[path]), "x") if path in self.data else (None, None)

            def write_xg(self, path, value, sha):
                self.data[path] = value
        store, calls = Store(), []
        get = lambda: (calls.append(1), self.text())[1]
        self.assertTrue(d.run(store, AT, get))
        self.assertFalse(d.run(store, AT + timedelta(hours=5), get))
        self.assertTrue(d.run(store, AT + timedelta(hours=21), get))
        self.assertEqual(len(calls), 2)


if __name__ == "__main__":
    unittest.main()
