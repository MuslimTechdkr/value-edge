import json
import tempfile
import unittest
from datetime import timedelta
from pathlib import Path
from unittest.mock import patch

from streamlit.testing.v1 import AppTest
import collect as c


class CalendarTests(unittest.TestCase):
    def test_competitions(self):
        self.assertEqual(list(c.LEAGUES), "PL PD SA BL1 FL1 PPL DED ELC BSA TSL".split())

    def test_dakar(self):
        self.assertEqual(c.stamp("2026-12-31T01:15:00+02:00").isoformat(), "2026-12-30T23:15:00+00:00")
        self.assertIsNone(c.stamp("2026-12-31T01:15:00"))
        self.assertIsNone(c.stamp(None))

    def test_no_secrets_required_for_ui(self):
        with self.assertRaises(c.FeedError):
            c.Client("")
        self.assertNotIn("FOOTBALL_DATA_API_KEY", (c.ROOT / "app.py").read_text())

    def test_no_unconfirmed_turkey(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(c, "ROOT", Path(tmp)):
            folder = Path(tmp) / "data"
            folder.mkdir()
            path = folder / "turkey_confirmed.json"
            for item in [{}, {"confirmed":False}, {"confirmed":True, "source":"https://www.tff.org/"}]:
                path.write_text(json.dumps([item]))
                data = c.turkey(c.now().date())
                self.assertEqual(data["state"], "calendrier non disponible")
                self.assertFalse(data["matches"])

    def test_missing_data(self):
        self.assertIsNone(c.team_key({}))
        self.assertEqual(c.standings({}), {})
        with self.assertRaises(c.FeedError):
            c.window([{}], "PL", c.now().date(), {})

    def test_no_redirect(self):
        self.assertIsNone(c.NoRedirect().redirect_request())

    def test_filters(self):
        at = AppTest.from_file(str(c.ROOT / "app.py"), default_timeout=20).run()
        self.assertFalse(at.exception)
        self.assertEqual(len(at.tabs), 3)
        self.assertGreaterEqual(len(at.selectbox[0].options), 7)
        self.assertEqual(len(at.selectbox[1].options), 11)
        self.assertEqual(len(at.selectbox[2].options), 4)
        at.selectbox[1].select("TSL").run()
        self.assertFalse(at.exception)
        at.selectbox[2].select("Dès 18 h").run()
        self.assertFalse(at.exception)

    def test_expired(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(c, "LATEST", Path(tmp)/"old.json"):
            c.LATEST.write_text(json.dumps({
                "leagues":dict.fromkeys(c.LEAGUES, {}),
                "day":(c.now().date()-timedelta(days=1)).isoformat(),
                "created":(c.now()-timedelta(days=1)).isoformat()}))
            app = AppTest.from_file(str(c.ROOT / "app.py")).run()
            self.assertFalse(app.exception)
            self.assertTrue(any("actualiser" in w.value for w in app.warning))
            self.assertEqual(len(app.button),0)

    def test_private_snapshot(self):
        if not c.LATEST.exists():
            self.skipTest("Première collecte en attente")
        b = json.loads(c.LATEST.read_text())
        self.assertEqual(set(b["leagues"]),set(c.LEAGUES))
        day = c.stamp(b["created"]).date()
        self.assertEqual(day.isoformat(),b["day"])
        self.assertLessEqual(b["requests"],23)
        ids = set()
        for code, league in b["leagues"].items():
            for event in league["matches"]:
                self.assertEqual(code,event["code"])
                self.assertNotIn(event["id"], ids)
                ids.add(event["id"])
                origin = c.stamp(league["read"]).date() if league.get("stale") else day
                self.assertTrue(origin.isoformat() <= event["day"] < (origin+timedelta(days=7)).isoformat())
                self.assertEqual(len(event["teams"]), 2)
                if code == "TSL":
                    self.assertTrue(event["source"].startswith(("https://tff.org/", "https://www.tff.org/")))
                    self.assertTrue(event["time"])
                    self.assertIsNotNone(c.stamp(event["read"]))
                if event["score"] is not None:
                    self.assertEqual(event["status"],"Terminé")
        eligible = [m for code, v in b["leagues"].items() if code != "TSL" and not v.get("stale")
                    for m in v["matches"]]
        if day == c.now().date() and eligible:
            app = AppTest.from_file(str(c.ROOT / "app.py"), default_timeout=20).run()
            if not app.button:
                first = eligible[0]
                app.selectbox[0].select(day.fromisoformat(first["day"])).run()
            self.assertTrue(app.button)
            app.button[0].click().run()
            self.assertFalse(app.exception)


if __name__ == "__main__":
    unittest.main()
