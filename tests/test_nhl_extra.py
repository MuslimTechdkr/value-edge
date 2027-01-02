"""Complément NHL à l'essai. Joueurs et matchs inventés, aucun réseau."""
from datetime import date, timedelta
import json
import unittest

import nhl_extra as x
import nhl_live as n
import nhl_squad as z
import sports
from private_store import NHL_LIVE, nhl_goalies_path
from tests.test_nhl_live import AT, Store, hurt, odds

TEAM = [(i, f"J. Nom{chr(97 + i % 100)}", "D" if i % 100 >= 12 else "C") for i in range(18)]


def sheet(base=0, star=5.):
    return [(base + i, name, pos, star if i == 0 else 1.) for i, name, pos in TEAM]


def box(day, code, base, game):
    return [{"game_date": day, "game_id": game, "team_abbrev": code, "player_id": base + i, "player_name": name, "position": pos, "toi": "15:00",
             "goals": 3 if i == 0 else 0, "assists": 0, "shots_on_goal": 2, "blocked_shots": 0, "giveaways": 0, "takeaways": None} for i, name, pos in TEAM]


TABLE = [r for k in range(14) for c, b in (("OTT", 0), ("PIT", 100)) for r in box(f"2026-12-{k + 17}", c, b, k)]


def answer(status="confirmed", ident=7):
    return {"data": {"games": [{"home": {"team": "OTT", "goalie": {"name": "Gardien Un", "status": status, "player_id": ident}}, "away": {"team": "PIT", "goalie": None}}]}}


class SquadTests(unittest.TestCase):
    def squads(self):
        s = z.Squads()
        for _ in range(14):
            s.add("OTT", sheet())
        return s

    def test_names(self):
        self.assertEqual(z.key("Maveric Lamoureux"), z.key("M. Lamoureux"))
        self.assertEqual(z.key("Tim Stützle"), z.key("T. Stutzle"))
        self.assertNotEqual(z.key("Elias Lindholm"), z.key("Hampus Lindholm"))

    def test_missing_star_costs_more(self):
        s = self.squads()
        full, star, other = s.gap("OTT", ()), s.gap("OTT", {0}), s.gap("OTT", {1})
        self.assertAlmostEqual(full, 0)
        self.assertLess(star, other)
        self.assertLess(other, full)
        self.assertAlmostEqual(s.gap("OTT", (), {0}), z.DOUBT * star)
        self.assertIsNone(s.gap("PIT", ()))

    def test_same_name_same_line_only(self):
        s = self.squads()
        self.assertEqual(s.find("OTT", "Jean Noma", "LW"), {0})
        self.assertEqual(s.find("OTT", "Jean Noma", "D"), set())
        self.assertEqual(s.find("PIT", "Jean Noma", "C"), set())

    def test_goalies_and_direction(self):
        net = z.Nets()
        for k in range(20):
            net.add("OTT", [("bon", 3600, 3., 1)] if k % 2 else [("faible", 3600, 3., 5), ("bon", 60, 0., 0)])
        self.assertGreater(net.gap("OTT", "bon"), 0)
        self.assertLess(net.gap("OTT", "faible"), 0)
        self.assertGreater(z.adjust(.5, 1), .5)
        self.assertGreater(z.adjust(.5, 0, 1), .5)
        self.assertAlmostEqual(z.adjust(.6, 0), .6)


class ExtraTests(unittest.TestCase):
    def go(self, injuries=(), key="", call=None, at=AT, table=TABLE, store=None):
        store = store or Store()
        store.data.update({nhl_goalies_path(y): {"rows": []} for y in range(2018, 2027)})
        tables = {n.SOURCES["odds"]: [odds()], n.SOURCES["injuries"]: list(injuries), **{b: [] for b in x.BOXES}, x.BOXES[-1]: table}

        def broken(url):
            raise OSError
        note = n.run(store, at, get=tables.__getitem__, results=lambda *a: None,
                     extra=lambda *a: x.add(*a, key, at.hour, download=broken, call=call))
        return store.data[NHL_LIVE]["games"]["50"], note, store

    def test_absent_star_lowers_the_chance(self):
        whole, _, _ = self.go()
        hurt_, _, _ = self.go([hurt("Jean Noma")])
        self.assertLess(hurt_["plus"]["p"], whole["plus"]["p"])
        self.assertEqual(hurt_["p"], whole["p"])  # le modèle validé ne bouge jamais
        self.assertEqual(whole["plus"]["gardiens"], [None, None])

    def test_goalies_called_only_when_useful(self):
        asked = []

        def call(key, day):
            asked.append((key, day))
            return answer()
        e, note, _ = self.go(key="fictive", call=call)
        self.assertEqual(asked, [("fictive", date(2026, 12, 31))])
        self.assertEqual(e["plus"]["gardiens"], [["Gardien Un", "confirmé"], None])
        self.assertNotIn("fictive", note + json.dumps(e))
        self.go(key="fictive", call=call, at=AT.replace(hour=12))
        self.go(key="", call=call)
        self.assertEqual(len(asked), 1)

    def test_failures_never_touch_the_validated_model(self):
        def call(key, day):
            raise RuntimeError(key)
        e, note, _ = self.go(key="fictive", call=call)
        self.assertIn("non relevés", note)
        self.assertNotIn("fictive", note)
        self.assertIn("plus", e)
        for table in ([], [dict(r, game_date="2026-10-01") for r in TABLE], [{"game_date": "2026-12-20"}]):
            e, note, _ = self.go(table=table)
            self.assertNotIn("plus", e)
            self.assertTrue(0 < e["p"] < 1)

    def test_unknown_status_ignored(self):
        self.assertEqual(x.starters(answer("unknown")), {("OTT", "PIT"): [None, None]})
        self.assertEqual(x.starters(answer("expected", None))[("OTT", "PIT")][0], ["Gardien Un", "attendu", None])

    def test_locked_and_counted(self):
        e, _, store = self.go()
        with self.assertRaises(n.NhlLiveError):
            n.check_locked({"50": e}, {"50": {**e, "plus": {**e["plus"], "p": .9}}}, AT + timedelta(hours=20))
        done = {"games": {"1": {**e, "state": "termine", "score": [3, 1], "p": .4, "plus": {**e["plus"], "p": .6}}, "2": {**e, "state": "termine", "score": [2, 2]}}}
        self.assertEqual(sports.hockey_trial(done), (1, 1, 0))
        self.assertEqual(sports.hockey_trial(None), (0, 0, 0))

    def test_trial_stops_if_the_model_changes(self):
        store = Store()
        store.data[NHL_LIVE] = {"schema": 1, "games": {}, "essai": {"sha": "autre", "debut": AT.isoformat()}}
        e, note, _ = self.go(store=store)
        self.assertNotIn("plus", e)
        self.assertIn("arrêté", note)


if __name__ == "__main__":
    unittest.main()
