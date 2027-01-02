"""Matchs inventés. Aucun réseau."""
from collections import defaultdict
from copy import deepcopy
from datetime import date, datetime, timedelta, timezone
import unittest
from unittest.mock import patch

import nba_data as d
import nba_live as n
import nba_model as m

AT = datetime(2027, 1, 5, 15, tzinfo=timezone.utc)
TIP = AT + timedelta(hours=9)
REPORTS = {date(2027, 1, 5): {"1": {"77": "O"}}}


def current(*soon, rows=(), late=0):
    return {"late": late, "next": list(soon), "rows": list(rows)}


def upcoming(ident="9", start=TIP, day="2027-01-05"):
    return f"{ident}|{day}|{start.isoformat()}|1|2"


def fresh():
    return {"games": {}, "verdict": None}


def step(ledger, at, data, reports=REPORTS):
    before = deepcopy(ledger["games"])
    n.settle(ledger, data, at)
    n.forecast(ledger, data, m.State(), reports, at)
    n.check_locked(before, ledger["games"], at)
    return ledger


class NbaLiveTests(unittest.TestCase):
    def test_recorded_before_then_frozen_then_settled(self):
        led = step(fresh(), AT, current(upcoming()))
        first = deepcopy(led["games"]["9"])
        self.assertEqual((first["state"], first["report"]), ("avant", "2027-01-05"))
        step(led, TIP + timedelta(hours=1), current(upcoming()))
        self.assertEqual({k: led["games"]["9"][k] for k in n.LOCKED}, {k: first[k] for k in n.LOCKED})
        step(led, TIP + timedelta(hours=8), current(rows=["9|2027-01-05|1|2|110|100|4|0|"]))
        self.assertEqual((led["games"]["9"]["state"], led["games"]["9"]["score"]), ("termine", [110, 100]))

    def test_never_after_tipoff_nor_without_fresh_report_or_scores(self):
        self.assertEqual(step(fresh(), TIP - timedelta(minutes=4), current(upcoming()))["games"], {})
        self.assertEqual(step(fresh(), AT, current(upcoming(), late=1))["games"], {})
        self.assertEqual(step(fresh(), AT, current(upcoming()), {date(2027, 1, 1): {}})["games"], {})
        self.assertEqual(step(fresh(), AT, current(upcoming()), {date(2027, 1, 6): {}})["games"], {})
        self.assertEqual(step(fresh(), AT, current(upcoming(day="2027-01-06")))["games"], {})

    def test_not_before_the_trial_starts(self):
        at = datetime(2026, 12, 30, 15, tzinfo=timezone.utc)
        self.assertEqual(step(fresh(), at, current(upcoming(start=at + timedelta(hours=8), day="2026-12-30")),
                              {date(2026, 12, 30): {}})["games"], {})

    def test_first_evening_is_shown_but_not_counted(self):
        at = datetime(2026, 12, 31, 15, tzinfo=timezone.utc)
        led = step(fresh(), at, current(upcoming(start=at + timedelta(hours=8), day="2026-12-31")), {date(2026, 12, 31): {}})
        led["games"]["9"].update(state="termine", score=[1, 2])
        self.assertEqual((len(led["games"]), n.counted(led)), (1, []))

    def test_cancelled_and_postponed(self):
        led = step(fresh(), AT, current(upcoming()))
        self.assertEqual(step(deepcopy(led), AT + timedelta(hours=3), current())["games"], {})
        step(led, TIP + timedelta(days=3), current(rows=["9|2027-01-07|1|2|110|100|4|0|"]))
        self.assertEqual(led["games"]["9"]["state"], "reporte")
        never = step(fresh(), AT, current(upcoming()))
        step(never, TIP + timedelta(days=15), current())
        self.assertEqual(never["games"]["9"]["state"], "reporte")

    def test_barrier(self):
        led = step(fresh(), AT, current(upcoming()))["games"]
        for change in ({"p": .99}, {"computed": (AT + timedelta(minutes=1)).isoformat()}):
            bad = deepcopy(led)
            bad["9"].update(change)
            with self.assertRaises(n.x.ExamError):
                n.check_locked(led, bad, TIP)
        with self.assertRaises(n.x.ExamError):
            n.check_locked(led, {}, TIP)

    def test_single_verdict_waits_for_target_and_pending_games(self):
        game = {"start": AT.isoformat(), "home": "1", "away": "2", "p": .6, "ref": .5, "state": "termine", "score": [110, 100]}
        led = {"verdict": None, "games": {str(i): {**game, "day": f"2027-01-0{1 + i}"} for i in range(4)}}
        with patch.object(n, "TARGET", 3), patch.object(n.x, "judge", side_effect=lambda r: {"n": len(r)}) as judge:
            led["games"]["1"].update(state="fige", score=None)
            n.verdict(led)
            self.assertIsNone(led["verdict"])
            led["games"]["1"].update(state="termine", score=[100, 110])
            n.verdict(led)
            n.verdict(led)
            self.assertEqual(led["verdict"], {"n": 3})
            judge.assert_called_once()

    def test_validated_model_recorded_then_frozen(self):
        led = fresh()
        state = n.valid_state(led, [], {})
        self.assertEqual(led["valide"]["model_sha256"], n.VALID)
        n.forecast(led, current(upcoming()), m.State(), REPORTS, AT, None, state)
        e = led["games"]["9"]
        self.assertTrue(.5 < e["v"] < .75)
        before = deepcopy(led["games"])
        e["v"] = .9
        with self.assertRaises(Exception):
            n.check_locked(before, led["games"], TIP)

    def test_validated_model_changed_gives_no_figure(self):
        led = fresh()
        with patch.object(n, "VALID", "autre"), patch("builtins.print"):
            self.assertIsNone(n.valid_state(led, [], {}))
        self.assertNotIn("valide", led)

    def test_live_control_once_on_first_300(self):
        led = {**fresh(), "valide": {"verdict": None}}
        for i in range(301):
            led["games"][str(i)] = {"state": "termine", "day": str(date(2027, 1, 3) + timedelta(days=i // 8)), "start": (TIP + timedelta(days=i // 8)).isoformat(),
                                    "computed": "2027-01-02T12:00:00+00:00", "home": "1", "away": "2", "score": [110, 100] if i % 4 else [90, 100], "p": .5, "v": .75, "ref": .5}
        short = deepcopy(led)
        short["games"] = dict(list(led["games"].items())[:299])
        n.followed(short)
        self.assertIsNone(short["valide"]["verdict"])
        n.followed(led)
        self.assertEqual((led["valide"]["verdict"]["n"], led["valide"]["verdict"]["passed"]), (300, True))

    def test_when_to_run(self):
        self.assertTrue(n.due(None, AT))
        self.assertFalse(n.due(None, AT.replace(hour=4)))
        self.assertFalse(n.due({"updated": (AT - timedelta(hours=2)).isoformat(), "shown": "2026-12-31", "valide": {}}, AT))
        self.assertTrue(n.due({"updated": (AT - timedelta(hours=1)).isoformat(), "shown": "2026-12-31"}, AT))  # modèle validé absent
        self.assertTrue(n.due({"updated": (AT - timedelta(hours=3)).isoformat()}, AT))
        self.assertTrue(n.due({"updated": (AT - timedelta(hours=1)).isoformat()}, AT))  # ancien format
        self.assertTrue(n.due({"updated": (AT - timedelta(days=9)).isoformat(), "verdict": {"n": 300}}, AT))

    def test_changed_model_refused(self):
        class Store:
            def read_nba(self, _):
                return {"schema": 1, "model_sha256": "autre"}, "x"
        with self.assertRaises(n.x.ExamError):
            n.run(Store(), AT)

    def test_no_detail_printed(self):
        with patch.dict("os.environ", {"VALUE_EDGE_DATA_TOKEN": "github_pat_x"}), \
                patch.object(n, "run", side_effect=RuntimeError("PRIVE")), patch("builtins.print") as out:
            self.assertEqual(n.main([]), 1)
        self.assertNotIn("PRIVE", str(out.call_args_list))


class NextGamesTests(unittest.TestCase):
    def game(self, i, day, **change):
        team = lambda k: {"id": k, "full_name": f"E{k}"}
        return {"id": i, "season": 2026, "date": day, "status": "7:00 pm ET", "period": 0, "postponed": False,
                "postseason": False, "home_team_score": 0, "visitor_team_score": 0, "datetime": day + "T23:30:00.000Z",
                "home_team": team(1), "visitor_team": team(2), **change}

    def test_next_and_late_games(self):
        got = d.snapshot(2026, [self.game(1, "2027-01-05"), self.game(2, "2027-01-04"), self.game(3, "2027-01-03", postponed=True),
                                self.game(4, "2027-01-20"), self.game(5, "2027-01-06", datetime=None)], AT)
        self.assertEqual(got["next"], ["1|2027-01-05|2027-01-05T23:30:00+00:00|1|2"])
        self.assertEqual((got["late"], got["not_final"]), (1, 5))

    def test_american_day_after_midnight_in_dakar(self):
        got = d.snapshot(2026, [self.game(1, "2027-01-05", datetime="2027-01-06T03:00:00.000Z")], AT.replace(day=6, hour=2))
        self.assertEqual((len(got["next"]), got["late"]), (1, 0))


if __name__ == "__main__":
    unittest.main()
