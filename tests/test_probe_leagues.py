"""Saisons fictives. Aucun réseau."""
import unittest
from datetime import datetime, timezone
from unittest.mock import Mock, patch

import collect as c
import private_store as ps
import probe_leagues as p
import season_store as s

AT = datetime(2026, 12, 31, tzinfo=timezone.utc)


def payload(code, year, when, stage="REGULAR_SEASON"):
    def game(i, home, away, stage):
        return {"id": i, "stage": stage, "competition": {"code": code}, "season": {"startDate": f"{year}-04-01"},
                "utcDate": when, "status": "FINISHED", "score": {"fullTime": {"home": 1, "away": 0}},
                "homeTeam": {"id": home, "name": f"F{home}"}, "awayTeam": {"id": away, "name": f"F{away}"}}
    return {"matches": [game(1, 1, 2, stage), game(2, 2, 1, stage), game(3, 1, 2, "PLAYOFFS")]}


class ProbeTests(unittest.TestCase):
    def test_exam_files_are_never_rewritten(self):
        self.assertFalse({("PL", "2025-26"), ("FL1", "2025-26")} & set(s.BACKFILL))

    def test_only_listed_seasons_have_a_path(self):
        self.assertIn(s.season_path("BSA", "2024"), ps.SEASON_PATHS)
        for code, season in (("BSA", "2022"), ("PD", "2024-25"), ("TSL", "2025-26"), ("PL", "2024-25")):
            with self.assertRaises(s.SeasonError):
                s.season_path(code, season)

    @patch.dict(s.OTHER_CLUBS, {"BSA": 2})
    def test_calendar_year_and_playoffs(self):
        got = s.snapshot("BSA", "2025", payload("BSA", 2025, "2025-04-10T12:00:00Z"), AT)
        self.assertEqual((len(got["results"]), got["scheduled_count"]), (2, 2))
        with self.assertRaises(s.SeasonError):
            s.snapshot("BSA", "2025", payload("BSA", 2025, "2024-04-10T12:00:00Z"), AT)

    def test_calls_stay_under_the_limit_and_are_allowed(self):
        self.assertLessEqual(len(s.BACKFILL), 23)
        client = c.Client("cle123")
        with patch("time.sleep"), patch.object(client, "opener") as opener:
            opener.open.side_effect = OSError
            for code, season in s.BACKFILL[:1]:
                with self.assertRaises(c.FeedError) as e:
                    client.read(f"/{code}/matches?season={season[:4]}")
                self.assertNotIn("non autorisée", str(e.exception))
        with self.assertRaises(c.FeedError):
            c.Client("cle123").read("/BSA/matches?season=2019")

    def test_stops_on_quota_and_reports_every_season(self):
        client, store = Mock(), Mock()
        client.read.side_effect = c.FeedError("Service (429)")
        store.read_season.return_value = (None, None)
        report = p.run(store, client, "cle")
        self.assertEqual(client.read.call_count, 1)
        self.assertEqual(len(report["seasons"]), len(s.BACKFILL))

    def test_no_private_detail_in_output(self):
        with patch.dict("os.environ", {"FOOTBALL_DATA_API_KEY": "cle", "VALUE_EDGE_DATA_TOKEN": "github_pat_x"}), \
                patch.object(p, "run", side_effect=RuntimeError("PRIVE")), patch("builtins.print") as out:
            self.assertEqual(p.main(), 1)
        self.assertNotIn("PRIVE", str(out.call_args_list))


if __name__ == "__main__":
    unittest.main()
