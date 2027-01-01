"""Analyses inventées. Aucun réseau."""
from copy import deepcopy
from datetime import datetime, timedelta, timezone
import unittest

import combos as c

AT = datetime(2027, 1, 2, 9, tzinfo=timezone.utc)


def entry(i, p, hours=6, code="PL", **change):
    kick = AT + timedelta(hours=hours)
    return {"id": f"fd:{i}", "code": code, "day": kick.date().isoformat(), "kickoff": kick.isoformat(), "home": f"A{i}",
            "away": f"B{i}", "probs": [p, (1 - p) / 2, (1 - p) / 2], "state": "avant", "result": None, **change}


def book(*entries):
    return {"leagues": {"PL": {"open": True}, "ELC": {"open": False}}, "matches": {e["id"]: e for e in entries}}


class CombosTests(unittest.TestCase):
    def test_daily_and_long_shot(self):
        led = book(*(entry(i, p) for i, p in enumerate((.79, .74, .71, .6, .55, .5, .5, .5, .5, .5, .5))))
        c.update(led, AT)
        day = led["combos"]["2027-01-02"]
        self.assertTrue(c.LOW <= day["jour"]["p"] <= c.HIGH)
        self.assertIn(len(day["jour"]["legs"]), (2, 3))
        self.assertLessEqual(day["cascadeur"]["p"], .01)
        self.assertEqual(len({x["id"] for x in day["cascadeur"]["legs"]}), len(day["cascadeur"]["legs"]))

    def test_nothing_when_too_few_matches_or_closed_league(self):
        led = book(entry(1, .6), *(entry(i, .7, code="ELC") for i in range(2, 20)))
        c.update(led, AT)
        self.assertEqual(led["combos"], {})

    def test_rebuilt_before_then_frozen(self):
        led = book(entry(1, .7), entry(2, .65), entry(3, .6, hours=9))
        c.update(led, AT)
        self.assertEqual([x["id"] for x in led["combos"]["2027-01-02"]["jour"]["legs"]], ["fd:1", "fd:2"])
        led["matches"]["fd:3"]["probs"] = [.68, .2, .12]
        c.update(led, AT + timedelta(hours=1))
        first = deepcopy(led["combos"]["2027-01-02"]["jour"])
        led["matches"]["fd:3"]["probs"] = [.5, .3, .2]
        c.update(led, AT + timedelta(hours=5, minutes=56))
        later = led["combos"]["2027-01-02"]["jour"]
        self.assertEqual([first[k] for k in c.LOCKED], [later[k] for k in c.LOCKED])

    def settled(self, *results):
        led = book(entry(1, .7), entry(2, .65))
        c.update(led, AT)
        for e, r in zip(led["matches"].values(), results):
            e.update(state="termine" if r else "fige", result=r)
        c.update(led, AT + timedelta(hours=9))
        return led

    def test_results(self):
        for results, state in ((([1, 0], [2, 0]), "gagne"), (([1, 0], [0, 0]), "perdu"), (([0, 1], None), "perdu"), (([1, 0], None), "fige")):
            self.assertEqual(self.settled(*results)["combos"]["2027-01-02"]["jour"]["state"], state)
        self.assertEqual(c.record(self.settled([1, 0], [2, 0]), "jour"), (1, 1))
        self.assertEqual(c.record(None, "jour"), (0, 0))

    def test_postponed_match_cancels(self):
        led = book(entry(1, .7), entry(2, .65))
        c.update(led, AT)
        gone = led["matches"].pop("fd:2")
        led["matches"]["fd:2@2027-01-02"] = {**gone, "state": "reporte"}
        led["matches"]["fd:2"] = entry(2, .65, hours=200)
        led["matches"]["fd:1"].update(state="termine", result=[1, 0])
        c.update(led, AT + timedelta(hours=9))
        self.assertEqual(led["combos"]["2027-01-02"]["jour"]["state"], "annule")
        self.assertEqual(c.record(led, "jour"), (0, 0))

    def test_order_of_news_never_changes_the_result(self):
        for first in (0, 1):  # le match reporté est connu avant, puis après, le match raté
            led = book(entry(1, .7), entry(2, .65))
            c.update(led, AT)
            news = [lambda: led["matches"]["fd:2"].update(state="reporte"), lambda: led["matches"]["fd:1"].update(state="termine", result=[0, 1])]
            led["matches"]["fd:1"]["state"] = led["matches"]["fd:2"]["state"] = "fige"
            for i, k in enumerate((first, 1 - first)):
                news[k]()
                c.update(led, AT + timedelta(hours=9 + i))
            self.assertEqual(led["combos"]["2027-01-02"]["jour"]["state"], "perdu")

    def test_missing_match_waits_before_cancelling(self):
        led = book(entry(1, .7), entry(2, .65))
        c.update(led, AT)
        del led["matches"]["fd:2"]
        led["matches"]["fd:1"].update(state="termine", result=[1, 0])
        for hours, state in ((9, "fige"), (90, "annule")):
            c.update(led, AT + timedelta(hours=hours))
            self.assertEqual(led["combos"]["2027-01-02"]["jour"]["state"], state)

    def test_hockey_joins_football(self):
        kick = (AT + timedelta(hours=14)).isoformat()
        game = {"day": "2027-01-02", "start": kick, "home": "OTT", "away": "PIT", "p": .3, "state": "avant", "score": None}
        for score, state in (([1, 2], "gagne"), ([2, 1], "perdu"), ([2, 2], "perdu"), (None, "fige")):
            led, nhl = book(entry(1, .7)), {"9": dict(game)}
            c.update(led, AT, nhl, {"OTT": "Ottawa", "PIT": "Pittsburgh"})
            legs = led["combos"]["2027-01-02"]["jour"]["legs"]
            self.assertEqual([(x["code"], x["pick"]) for x in legs], [("PL", 0), ("NHL", 2)])
            self.assertEqual(legs[1]["p"], round(.7 * (1 - c.SHOOTOUT), 4))
            led["matches"]["fd:1"].update(state="termine", result=[1, 0])
            nhl["9"].update(state="termine" if score else "fige", score=score)
            c.update(led, AT + timedelta(hours=20), nhl, {"OTT": "Ottawa", "PIT": "Pittsburgh"})
            self.assertEqual(led["combos"]["2027-01-02"]["jour"]["state"], state)

    def test_barrier(self):
        led = book(entry(1, .7), entry(2, .65))
        c.update(led, AT)
        for change in ({"p": .9}, {"legs": []}):
            bad = deepcopy(led["combos"])
            bad["2027-01-02"]["jour"].update(change)
            with self.assertRaises(ValueError):
                c.check(led["combos"], bad, AT + timedelta(hours=7))

    def test_words(self):
        self.assertEqual((c.chance(.4512), c.chance(.0076), c.odds(.45), c.odds(.0076)), ("45\u00a0%", "0,8\u00a0%", "2,22", "132"))


if __name__ == "__main__":
    unittest.main()
