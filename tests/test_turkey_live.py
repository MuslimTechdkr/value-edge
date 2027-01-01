"""Matchs inventés. Aucun réseau."""
from datetime import date, datetime, timedelta, timezone
import unittest
from unittest.mock import patch

import collect as c
import performance as perf
import predict as p
import turkey_exam
import turkey_live as t
from private_store import UK_EXAM, UK_LIVE, uk_path

FRIDAY = datetime(2027, 1, 15, 15, tzinfo=timezone.utc)
HEAD = "Div,Date,Time,HomeTeam,AwayTeam,FTHG,FTAG,HS,AS,HST,AST,AvgH,AvgD,AvgA\n"
CLUBS = [f"C{i}" for i in range(18)]


def played(extra=""):
    return HEAD + "".join(f"T1,{19 + i // 9}/12/2026,17:00,C{i},C{(i + 1) % 18},1,0,9,8,4,3,2,3,4\n" for i in range(18)) + extra


NEXT = "Div,Date,Time,HomeTeam,AwayTeam\nE0,16/01/2027,15:00,X,Y\nT1,16/01/2027,17:00,C0,C5\nT1,17/01/2027,,C1,C6\n"


class Store:
    def __init__(self, live=None):
        self.live, self.writes = live, 0

    def read(self):
        return self.live, "x"

    def write(self, value, sha):
        self.live, self.writes = value, self.writes + 1


def go(store, at, season=None, fixtures=NEXT):
    asked = []

    def get(path):
        asked.append(path)
        text = (season or played()) if "T1" in path else fixtures
        if isinstance(text, Exception):
            raise text
        return text
    return t.run(store, at, get), asked


class LiveTests(unittest.TestCase):
    def test_twice_a_week_only(self):
        store = Store()
        self.assertEqual(go(store, FRIDAY)[0], "saison")
        asked, at = 0, FRIDAY
        for _ in range(7 * 24):
            at += timedelta(hours=1)
            asked += sum("T1" in x for x in go(store, at)[1])
        self.assertEqual(asked, 2)  # mardi et vendredi suivants

    def test_friday_evening_reads_only_the_small_file(self):
        store = Store()
        go(store, FRIDAY, fixtures="Div,Date,Time,HomeTeam,AwayTeam\n")
        self.assertEqual(go(store, FRIDAY + timedelta(hours=2))[1], [])
        self.assertEqual(go(store, FRIDAY + timedelta(hours=3)), ("matchs", ["/fixtures.csv"]))
        self.assertEqual(go(store, FRIDAY + timedelta(hours=4))[1], [])
        self.assertEqual(len(store.live["fixtures"]), 1)

    def test_failure_keeps_data_and_waits(self):
        store = Store()
        go(store, FRIDAY)
        before, tuesday = store.live, FRIDAY + timedelta(days=4)
        for bad in (t.UkError("Source injoignable."), HEAD + "T1,19/12/2026,17:00,C0,C1,1,0,9,8,4,3,2,3,4\n"):
            store.live = before
            with self.assertRaises(t.UkError):
                go(store, tuesday, season=bad)
            self.assertEqual(store.live["results"], before["results"])
            self.assertEqual(go(store, tuesday + timedelta(hours=1))[1], [])
            self.assertEqual(go(store, tuesday + timedelta(hours=6))[0], "saison")

    def test_london_time(self):
        self.assertEqual(t.kickoff(date(2026, 8, 20), "19:45").hour, 18)
        self.assertEqual(t.kickoff(date(2027, 1, 16), "17:00").hour, 17)

    def test_calendar_entry(self):
        store = Store()
        go(store, FRIDAY)
        at = c.now().replace(year=2027, month=1, day=15, hour=16, minute=0, second=0)
        entry = t.entry(store.live, at.date(), at)
        self.assertEqual([(m["id"], m["time"], m["status"]) for m in entry["matches"]], [("uk:C0-C5", "17:00", "Programmé")])
        self.assertEqual(len(c.visible_turkey(entry["matches"], at)), 1)
        self.assertEqual(c.visible_turkey(entry["matches"], at + timedelta(days=6)), [])
        self.assertEqual(c.visible_turkey([{**entry["matches"][0], "source": "https://autre.invalid"}], at), [])
        self.assertIsNone(t.entry(store.live, at.date(), at + timedelta(days=6)))
        go(store, FRIDAY + timedelta(days=4), season=played("T1,16/01/2027,17:00,C0,C5,2,2,9,8,4,3,2,3,4\n"), fixtures="Div\n")
        later = t.entry(store.live, date(2027, 1, 16), FRIDAY + timedelta(days=4, hours=1))["matches"][0]
        self.assertEqual((later["status"], later["score"]), ("Terminé", [2, 2]))

    def test_awarded_score_is_not_a_result(self):
        live = {"results": t.parse("TSL", t.SEASON, HEAD + "T1,19/12/2026,17:00,A,B,3,0,,,,,,,\n", least=1)}
        self.assertEqual(t.season(live)["results"], [])


class LeagueTests(unittest.TestCase):
    def league(self, passed=True, live=True, inputs=None):
        store = Store()
        go(store, FRIDAY)
        report = {"model": "P0", "model_sha256": p.f.MODEL_SHA, "inputs": inputs or turkey_exam.SHA, "turkey": {"passed": passed}}
        history = [(p.b.Match(turkey_exam.EXAM, date(2025, 8, 10) + timedelta(days=i), CLUBS[i], CLUBS[17 - i], 1, 0), None, None) for i in range(18)]

        class Data:
            def read(self, path):
                return {UK_LIVE: store.live if live else None, uk_path("TSL"): {}}.get(path), "x"
        latest, matches = {"leagues": {"TSL": t.entry(store.live, FRIDAY.date(), FRIDAY)}}, {}
        with patch.object(turkey_exam, "load", return_value=history):
            return p.turkish_league(Data(), report, latest, matches, FRIDAY), matches

    def test_open_after_the_exam(self):
        state, matches = self.league()
        self.assertEqual((state["open"], state["results"]), (True, 18))
        e = matches["uk:C0-C5"]
        self.assertEqual((e["home"], e["state"], e["model"], e["results_until"]), ("C0", "avant", "P0", "2026-12-20"))
        self.assertIs(perf.find({"leagues": {"TSL": state}, "matches": matches}, {"id": "uk:C0-C5", "code": "TSL", "day": "2027-01-16"}), e)

    def test_closed_or_waiting(self):
        self.assertEqual(self.league(passed=False), ({"open": False, "exam": "rate"}, {}))
        self.assertEqual(self.league(live=False), ({"open": True, "waiting": True}, {}))
        with self.assertRaises(p.PredictionError):
            self.league(inputs={"TSL": "x"})


if __name__ == "__main__":
    unittest.main()
