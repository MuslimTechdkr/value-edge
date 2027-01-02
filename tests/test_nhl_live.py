"""Matchs inventés. Aucun réseau."""
from contextlib import contextmanager
from copy import deepcopy
from datetime import date, datetime, timedelta, timezone
import io
import unittest
from unittest.mock import patch

import streamlit as st
from streamlit.testing.v1 import AppTest

import nhl_data
import nhl_live as n
import sports
from private_store import NHL_EXAM, NHL_LIVE, nhl_path

AT = datetime(2026, 12, 31, 18, tzinfo=timezone.utc)
PAST = ["1|2026-12-29|OTT|PIT|3|2|2.5|2.0|30|25|60|0", "2|2026-12-30|DET|CAR|1|4|1.9|3.0|22|33|60|0"]


def odds(ident="50", home="14", away="16", start="2027-01-01T00:00Z", state="pre", seen="2026-12-31", h=-150, a=130):
    return {"event_id": ident, "home_team_id": home, "away_team_id": away, "event_date": start, "status_state": state,
            "as_of_date": seen, "home_moneyline_close": h, "away_moneyline_close": a}


def hurt(name="Joueur Un", team="14", status="Out", seen="2026-12-31"):
    return {"as_of_date": seen, "team_id": team, "status": status, "athlete_display_name": name, "athlete_position": "C"}


class Store:
    def __init__(self, rows=PAST, **exam):
        self.data = {nhl_path(y): {"rows": []} for y in range(2018, 2026)}
        self.data[nhl_path(2026)] = {"rows": list(rows)}
        self.data[NHL_EXAM] = {"passed": True, "model_sha256": n.model_sha(), "n": 10, "hits": 6, "ref_hits": 5, **exam}

    def read_nhl(self, path):
        return deepcopy(self.data.get(path)), "a" * 40

    def write_nhl(self, path, value, sha):
        self.data[path] = deepcopy(value)


def go(store, at=AT, table=None, injuries=()):
    tables = {n.SOURCES["odds"]: [odds()] if table is None else table, n.SOURCES["injuries"]: list(injuries)}
    n.run(store, at, get=tables.__getitem__, results=lambda *a: None)
    return store.data[NHL_LIVE]


class LiveTests(unittest.TestCase):
    def test_analysis_before_the_game(self):
        e = go(Store(), injuries=[hurt()])["games"]["50"]
        self.assertEqual((e["day"], e["home"], e["away"], e["state"]), ("2026-12-31", "OTT", "PIT", "avant"))
        self.assertTrue(0 < e["p"] < 1)
        self.assertAlmostEqual(e["book"], .5798, places=3)
        self.assertEqual(e["absent"], [[["Joueur Un", "C", "forfait"]], []])

    def test_exam_required(self):
        for change in ({"passed": False}, {"model_sha256": "x"}):
            with self.assertRaises(n.NhlLiveError):
                go(Store(**change))

    def test_nothing_near_or_after_the_start(self):
        for minutes in (4, 0, -30):
            self.assertEqual(go(Store(), at=datetime(2027, 1, 1, tzinfo=timezone.utc) - timedelta(minutes=minutes))["games"], {})

    def test_locked_then_settled(self):
        store = Store()
        first = go(store)["games"]["50"]
        later = go(store, at=AT + timedelta(hours=7), table=[odds(h=200, a=-250)])["games"]["50"]
        self.assertEqual(later["state"], "fige")
        self.assertEqual([first[k] for k in n.LOCKED], [later[k] for k in n.LOCKED])
        store.data[nhl_path(2026)]["rows"].append("3|2026-12-31|OTT|PIT|2|5|2.0|3.0|20|30|60|0")
        done = go(store, at=AT + timedelta(hours=20), table=[])["games"]["50"]
        self.assertEqual((done["state"], done["score"]), ("termine", [2, 5]))
        with self.assertRaises(n.NhlLiveError):
            n.check_locked({"50": done}, {"50": {**done, "p": .9}}, AT + timedelta(hours=20))

    def test_waits_for_last_night(self):
        store = Store()
        store.data[NHL_LIVE] = {"schema": 1, "games": {}}
        go(store)
        self.assertEqual(set(go(store, at=AT + timedelta(days=1), table=[odds("51", start="2027-01-02T00:00Z")])["games"]), {"50"})

    def test_cancelled_game_removed_before_the_start(self):
        store = Store()
        go(store)
        self.assertEqual(go(store, at=AT + timedelta(hours=3), table=[])["games"], {})

    def test_schedule_and_absences(self):
        games = n.schedule([odds(seen="2026-12-31", h=-200, a=170), odds(seen="2026-12-30"), odds("51", state="post"), odds("52", home="999")])
        self.assertEqual(list(games), ["50"])
        self.assertGreater(games["50"]["book"], .6)
        self.assertIsNone(n.book(None, 120))
        self.assertIsNone(n.book(float("nan"), 120))
        self.assertEqual(n.absences([hurt(seen="2026-12-20")], date(2026, 12, 31)), {})
        self.assertEqual(n.absences([hurt("Ancien", seen="2026-12-30"), hurt("Actif", status="Active")], date(2026, 12, 31)), {})

    def test_due(self):
        led = {"updated": AT.isoformat()}
        self.assertTrue(n.due(None, AT))
        self.assertFalse(n.due(None, AT.replace(hour=3)))
        self.assertFalse(n.due(led, AT + timedelta(hours=2)))
        self.assertTrue(n.due(led, AT + timedelta(hours=3)))


class CurrentTests(unittest.TestCase):
    def test_reuse_and_missing_results(self):
        store = Store()

        @contextmanager
        def get(url):
            yield io.BytesIO(b"")
        with patch.object(nhl_data, "games", return_value={2026: {"1": PAST[0]}}), self.assertRaises(nhl_data.NhlError):
            nhl_data.run_current(store, AT, get)
        with patch.object(nhl_data, "games", return_value={2026: dict(enumerate(PAST))}):
            nhl_data.run_current(store, AT, get)
        self.assertEqual(store.data[nhl_path(2026)]["rows"], PAST)
        nhl_data.run_current(store, AT + timedelta(hours=4), get=None)  # récent : aucun téléchargement


class PageTests(unittest.TestCase):
    def setUp(self):
        st.cache_data.clear()
        self.addCleanup(st.cache_data.clear)

    def page(self, hockey, basket):
        kw = lambda v: {"side_effect": v} if isinstance(v, Exception) else {"return_value": v}
        with patch("private_store.read_hockey_for_app", **kw(hockey)), patch("private_store.read_basket_for_app", **kw(basket)):
            app = AppTest.from_file(str(nhl_data.__file__).replace("nhl_data.py", "app.py"), default_timeout=20).run()
            self.assertFalse(app.exception)
            pages = [self.read(app)]
            for i, button in enumerate(app.button):
                if "Ottawa" in button.label or "Boston" in button.label:
                    app.button[i].click().run()
                    self.assertFalse(app.exception)
                    pages.append(self.read(app))
        return " ".join(pages)

    def read(self, app):
        return " ".join(str(x.proto.body) for x in app.get("html")) + " ".join(x.value for x in app.caption)

    def test_both_sports_shown(self):
        now = datetime.now(timezone.utc).replace(microsecond=0)
        store = Store(rows=["1|2020-01-01|OTT|PIT|3|2|2.5|2.0|30|25|60|0"])
        ledger = go(store)
        ledger["games"]["50"].update(start=(now + timedelta(hours=1)).isoformat(), computed=now.isoformat(), p=.65,
                                     absent=[[["<b>x</b>", "C", "forfait"]], []])
        ledger["games"]["51"] = {**ledger["games"]["50"], "state": "termine", "score": [2, 2], "start": (now - timedelta(hours=9)).isoformat(),
                                 "computed": (now - timedelta(hours=10)).isoformat()}
        season = {"teams": {"1": "Boston Celtics", "2": "Miami Heat"}, "retrieved_at": now.isoformat(),
                  "next": [f"9|{now.date()}|{(now + timedelta(hours=2)).isoformat()}|1|2"], "rows": ["8|2026-12-30|2|1|99|101|5|0|0"]}
        trial = {"computed": "2026-12-30T10:00:00+00:00", "start": "2026-12-30T20:00:00+00:00"}
        games = {"9": {**trial, "p": .4, "v": .72, "state": "avant", "score": None}, "7": {**trial, "p": .9, "state": "termine", "score": [90, 80]}, "8": {**trial, "p": .4, "v": .6, "state": "termine", "score": [99, 101]}}
        text = self.page(ledger, {"season": season, "games": games, "target": 300, "updated": None})
        for word in ("Ottawa",  "1 · 65\u00a0%", "<span class=q-on>Ottawa <b>65</b></span>", "<span class=q-on>Boston <b>72</b></span>", "Tirs au but, non compté", "&lt;b&gt;x", "1 · 72\u00a0%",
                     "99–101</span><span class=\"q-badge q-rouge\">Échec", "Après prolongation", "0 / 1", "Mesuré", "1 bons résultats sur 1", "examen réussi le 2 janvier", "gagne de 7 ou plus", "Écart</th>", "MoneyPuck", "CC BY 4.0"):
            self.assertIn(word, text)

    def test_failure_does_not_break_the_site(self):
        for bad in (None, ValueError("x"), {"schema": 9}, {"season": None, "games": {}, "target": 300}):
            self.assertIn("Analyses NHL en attente", self.page(bad, bad))

    def test_record_without_shootouts(self):
        base = {"state": "termine", "p": .6, "book": .4, "start": AT.isoformat(), "home": "OTT"}
        games = {str(i): {**base, "score": s} for i, s in enumerate(([3, 1], [1, 3], [2, 2]))}
        self.assertEqual(sports.hockey_record({"games": games}), {"n": 2, "hits": 1, "both": 2, "same": 1, "book": 1})


if __name__ == "__main__":
    unittest.main()
