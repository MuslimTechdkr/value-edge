"""Départs planifiés répétés : aucun appel ni écriture inutile. Aucun réseau."""
import os
import tempfile
import unittest
from datetime import datetime, timedelta
from unittest.mock import Mock, patch

import collect as c

AT = datetime(2026, 12, 31, 15, 0, tzinfo=c.DAKAR)


def batch(minutes, state="Calendrier reçu"):
    t = (AT - timedelta(minutes=minutes)).isoformat()
    return {"created": t, "leagues": {k: {"state": state, "read": t, "matches": []} for k in c.LEAGUES}}


class ScheduleTests(unittest.TestCase):
    def test_when_to_skip(self):
        self.assertFalse(c.nothing_to_do(None, AT))
        self.assertTrue(c.nothing_to_do(batch(60), AT))
        self.assertFalse(c.nothing_to_do(batch(91), AT))
        # Panne partielle : on réessaie, mais pas avant 25 minutes.
        self.assertTrue(c.nothing_to_do(batch(10, "Indisponible"), AT))
        self.assertFalse(c.nothing_to_do(batch(26, "Indisponible"), AT))

    def test_new_day_always_collects(self):
        night = AT.replace(hour=0, minute=5)
        old = batch(0)
        old["created"] = (night - timedelta(minutes=10)).isoformat()
        self.assertFalse(c.nothing_to_do(old, night))

    def launch(self, event):
        store = Mock()
        store.read_latest.return_value = (batch(30), "x")
        store.read_turkey.return_value = None
        with tempfile.NamedTemporaryFile("r") as out, patch.dict(os.environ, {
                "VALUE_EDGE_DATA_TOKEN": "t", "FOOTBALL_DATA_API_KEY": "k", "GITHUB_EVENT_NAME": event,
                "GITHUB_OUTPUT": out.name}), patch.object(c, "PrivateStore", return_value=store), \
                patch.object(c, "validate_snapshot", side_effect=lambda x: x), patch.object(c, "now", return_value=AT), \
                patch.object(c, "Client"), patch.object(c, "collect", side_effect=c.FeedError("stop")) as work, \
                patch("builtins.print", wraps=print):
            try:
                c.main()
            except c.FeedError:
                pass
            return work.called, store.write_latest.called, out.read()

    def test_schedule_skips_but_manual_run_does_not(self):
        self.assertEqual(self.launch("schedule"), (False, False, "skipped=true\n"))
        self.assertTrue(self.launch("workflow_dispatch")[0])


if __name__ == "__main__":
    unittest.main()
