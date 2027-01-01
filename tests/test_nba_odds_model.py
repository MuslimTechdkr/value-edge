"""Matchs inventés. Aucun réseau."""
from copy import deepcopy
from datetime import date, datetime, timedelta, timezone
import unittest
from unittest.mock import patch

import nba_live as n
import nba_model as m
import nba_odds_model as o

DAY = date(2027, 1, 4)
AT = datetime(2027, 1, 5, 15, tzinfo=timezone.utc)
GAME = m.Game(2026, DAY, "1", "2", 110, 100)


class NbaOddsModelTests(unittest.TestCase):
    def after(self, odds):
        return o.replay([GAME], {}, odds).notes

    def test_without_odds_same_as_shown_model(self):
        self.assertEqual(self.after({}), m.walk([GAME], {})[0].notes)

    def test_learns_from_past_odds_in_their_direction(self):
        low, high = self.after({(DAY, "1", "2"): .3}), self.after({(DAY, "1", "2"): .9})
        self.assertLess(low["1"], high["1"])
        self.assertAlmostEqual(high["1"] + high["2"], 2 * m.BASE)

    def test_readers(self):
        rows = ["NBA|2027-01-05T00:30:00Z|A|B|110|100|0.6|5", "NBA|2027-01-05T00:30:00Z|B|A|1|2|0.6|2", "NHL|2027-01-05T00:30:00Z|A|B|1|2|0.6|9"]
        self.assertEqual(o.sample({"rows": rows}, {"1": "A", "2": "B"}), {(DAY, "1", "2"): .6})
        late = "2027-01-05|2027-01-05T00:30:00+00:00|1|2|-900|600"
        got = o.collected({"rows": ["2027-01-04|2027-01-05T00:30:00+00:00|1|2|-110|-110", late]})
        self.assertEqual(got, {(DAY, "1", "2"): .5})


class SilentTests(unittest.TestCase):
    def test_recorded_and_locked(self):
        tip = AT + timedelta(hours=9)
        data = {"late": 0, "rows": [], "next": [f"9|2027-01-05|{tip.isoformat()}|1|2"]}
        led = {"games": {}}
        n.forecast(led, data, m.State(), {date(2027, 1, 5): {}}, AT, o.State())
        self.assertEqual(led["games"]["9"]["q"], led["games"]["9"]["p"])
        bad = deepcopy(led["games"])
        bad["9"]["q"] = .99
        with self.assertRaises(n.x.ExamError):
            n.check_locked(led["games"], bad, tip)

    def test_failure_never_stops_the_shown_model(self):
        with patch("builtins.print") as out:
            self.assertIsNone(n.silent_state(None, {}, [], {}, {}))
            self.assertIsNone(n.silent_state(None, {"duel": {"model_sha256": "autre", "verdict": None}}, [], {}, {}))
        self.assertIn("Aucun détail privé", str(out.call_args))

    def test_duel_once_on_games_with_both_forecasts(self):
        game = {"start": AT.isoformat(), "home": "1", "away": "2", "ref": .5, "state": "termine", "score": [110, 100], "p": .6}
        for q, good in ((.7, True), (.55, False)):
            led = {"duel": {"verdict": None}, "games": {str(i): {**game, "q": q, "day": f"2027-01-0{1 + i}"} for i in range(3)}}
            del led["games"]["0"]["q"]
            with patch.object(n, "TARGET", 3):
                n.duel(led)
                self.assertIsNone(led["duel"]["verdict"])
            with patch.object(n, "TARGET", 2), patch.object(n.x, "calibration", return_value={"pass": True}):
                n.duel(led)
                n.duel(led)
            self.assertEqual((led["duel"]["verdict"]["n"], led["duel"]["verdict"]["passed"]), (2, good))


if __name__ == "__main__":
    unittest.main()
