"""Joueurs inventés. Aucun réseau."""
from copy import deepcopy
from datetime import datetime, timedelta, timezone
import unittest

import scorers as s
from collect import FeedError

AT = datetime(2027, 1, 2, 9, tzinfo=timezone.utc)


def payload(goals=14, played=17):
    return {"scorers": [{"player": {"id": 7, "name": "Joueur Un"}, "team": {"id": 1}, "goals": goals, "playedMatches": played},
                        {"player": {"id": 8, "name": "Joueur Deux"}, "team": {"id": 2}, "goals": 3, "playedMatches": played}]}


class Client:
    def __init__(self, data):
        self.data, self.calls = data, 0

    def read(self, suffix):
        self.calls += 1
        if isinstance(self.data, Exception):
            raise self.data
        return self.data


class Store:
    def __init__(self, n=17, state="avant"):
        self.saved, self.sha, self.n = None, None, n
        self.entry = {"id": "fd:9", "code": "PL", "state": state, "kickoff": "2027-01-02T15:00:00+00:00", "home": "Un", "away": "Deux",
                      "goals": [2.4, .8], "model": "P1-cotes"}

    def read(self, path):
        if path == s.PREDICTIONS_PATH:
            return {"matches": {"fd:9": self.entry}}
        return {"teams": {"fd:1": "Un", "fd:2": "Deux"}, "results": [{"teams": ["fd:1", "fd:2"], "score": [2, 1]}] * self.n}

    def book(self):
        return deepcopy(self.saved), self.sha

    def write(self, value, sha):
        self.saved, self.sha = deepcopy(value), "x"


class ScorersTests(unittest.TestCase):
    def test_only_strong_names(self):
        store = Store()
        self.assertEqual(s.run(store, Client(payload()), AT), [])
        players = store.saved["games"]["fd:9"]["players"]
        self.assertEqual([x["name"] for x in players], ["Joueur Un"])
        self.assertTrue(s.SHOWN <= players[0]["p"] < .7)
        self.assertEqual(list(s.coming(store.saved, AT)), ["2027-01-02"])

    def test_read_once_a_day(self):
        store, client = Store(), Client(payload())
        s.run(store, client, AT)
        s.run(store, client, AT + timedelta(hours=1))
        self.assertEqual(client.calls, len(s.CODES))

    def test_frozen_then_settled(self):
        for goals, n, want in ((15, 18, True), (14, 18, False), (15, 19, None)):
            store = Store()
            s.run(store, Client(payload()), AT)
            first = store.saved["games"]["fd:9"]["players"][0]["p"]
            store.n, store.entry["state"] = n, "termine"
            s.run(store, Client(payload(goals)), AT + timedelta(days=1))
            got = store.saved["games"]["fd:9"]["players"][0]
            self.assertEqual((got["p"], got["scored"]), (first, want))
        self.assertEqual(s.record(store.saved), (0, 0))

    def test_locked(self):
        store = Store()
        s.run(store, Client(payload()), AT)
        bad = deepcopy(store.saved["games"])
        bad["fd:9"]["players"][0]["p"] = .9
        with self.assertRaises(ValueError):
            s.check(store.saved["games"], bad, AT + timedelta(days=1))

    def test_source_refused(self):
        store, client = Store(), Client(FeedError("Limite fournisseur atteinte (429)"))
        self.assertEqual(s.run(store, client, AT), ["PL"])
        self.assertEqual((client.calls, store.saved["games"]), (1, {}))
        with self.assertRaises(FeedError):
            s.table({"scorers": []})


if __name__ == "__main__":
    unittest.main()
