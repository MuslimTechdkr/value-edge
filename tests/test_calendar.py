import unittest
from datetime import timedelta
from unittest.mock import patch

import streamlit as st
from streamlit.testing.v1 import AppTest
import collect as c


class CalendarTests(unittest.TestCase):
    def setUp(self):
        st.cache_data.clear()
        self.addCleanup(st.cache_data.clear)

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
        for item in [{}, {"confirmed":False}, {"confirmed":True, "source":"https://www.tff.org/"}]:
            data = c.turkey(c.now().date(), [item])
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
        self.assertEqual(len(at.tabs), 22)  # cinq pages ; trois sports deux fois, six marchés, cinq bilans
        self.assertGreaterEqual(len(at.selectbox[0].options), 7)
        self.assertEqual(len(at.selectbox[1].options), 11)
        self.assertEqual(len(at.selectbox[2].options), 4)
        at.selectbox[1].select("TSL").run()
        self.assertFalse(at.exception)
        at.selectbox[2].select("Dès 18 h").run()
        self.assertFalse(at.exception)

    def test_expired(self):
        batch = {"leagues": {code: {"matches": []} for code in c.LEAGUES},
                 "day": (c.now().date()-timedelta(days=1)).isoformat(),
                 "created": (c.now()-timedelta(days=1)).isoformat()}
        with patch("private_store.read_for_app", return_value=batch):
            app = AppTest.from_file(str(c.ROOT / "app.py")).run()
            self.assertFalse(app.exception)
            self.assertTrue(any("actualiser" in w.value for w in app.warning))
            self.assertEqual(len(app.button),0)

    def test_snapshot_contract(self):
        at = c.now()
        batch = {"leagues": {code: {"read": None, "matches": []} for code in c.LEAGUES},
                 "day": at.date().isoformat(), "created": at.isoformat(),
                 "requests": 0, "warnings": []}
        self.assertIs(c.validate_snapshot(batch), batch)
        batch["requests"] = 24
        with self.assertRaises(c.FeedError):
            c.validate_snapshot(batch)


if __name__ == "__main__":
    unittest.main()
