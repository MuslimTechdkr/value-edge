"""Fausses alertes : un historique refusé une fois ne fait échouer la collecte qu'après douze heures. Données fictives."""
from datetime import timedelta
import unittest
from unittest.mock import patch

import collect as c
from private_store import StorageError


class Store:
    def __init__(self, age, broken=None):
        self.old = None if age is None else {"retrieved_at": (c.now() - timedelta(hours=age)).isoformat()}
        self.broken, self.written = broken, 0

    def read_season(self, path):
        if self.broken == "read":
            raise StorageError("fictif")
        return self.old, "s"

    def write_season(self, path, value, sha):
        if self.broken == "write":
            raise StorageError("fictif")
        self.written += 1


GOOD = {"results": [], "x": "ok"}


class GraceTests(unittest.TestCase):
    def save(self, store, new=None, secrets=("cle-fictive",)):
        bad = new is None
        with patch.object(c, "snapshot", side_effect=c.SeasonError("fictif") if bad else None, return_value=dict(new or {})), \
                patch.object(c, "ensure_no_loss"), patch.object(c, "season_status", return_value={"stale": False}):
            return c.history_saver(store, secrets)("PPL", {})

    def test_recent_history_is_kept_quietly(self):
        for store, new, kept in ((Store(1), None, c.KEPT[0]), (Store(11), None, c.KEPT[0]), (Store(1, "write"), GOOD, c.KEPT[1])):
            self.assertEqual(self.save(store, new), kept)
            self.assertEqual(store.written, 0)  # l'ancien relevé n'est jamais écrasé
            self.assertEqual(c.blocking_warnings([f"PPL · historique privé · {kept}"]), [])

    def test_old_or_missing_history_still_alerts(self):
        for store, new, error in ((Store(12), None, c.SeasonError), (Store(None), None, c.SeasonError), (Store(-1), None, c.SeasonError),
                                  (Store(13, "write"), GOOD, StorageError), (Store(1, "read"), GOOD, StorageError)):
            with self.assertRaises(error):
                self.save(store, new)

    def test_secret_is_never_tolerated(self):
        store = Store(1)
        with self.assertRaises(c.SeasonError):
            self.save(store, {"x": "cle-fictive"})
        self.assertEqual(store.written, 0)

    def test_normal_save(self):
        store = Store(1)
        self.assertIs(self.save(store, GOOD), False)
        self.assertEqual(store.written, 1)

    def test_real_failures_still_block(self):
        for w in ("PPL · historique privé · ancien relevé conservé", "PPL · Fournisseur indisponible · ancien relevé conservé",
                  f"XXX · historique privé · {c.KEPT[0]}", f"PPL · autre · {c.KEPT[0]}"):
            self.assertEqual(c.blocking_warnings([w]), [w])


if __name__ == "__main__":
    unittest.main()
