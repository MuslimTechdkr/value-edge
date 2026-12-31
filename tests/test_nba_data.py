"""Matchs inventés. Aucun réseau."""
from copy import deepcopy
from datetime import datetime, timedelta, timezone
import io
import json
import unittest
from unittest.mock import Mock, patch
from urllib.error import HTTPError

import nba_data as n
import private_store as ps

AT = datetime(2026, 12, 31, 16, tzinfo=timezone.utc)


def game(i, season=2025, **change):
    team = lambda k: {"id": k, "full_name": f"Equipe {k}"}
    return {"id": i, "season": season, "date": f"{season}-11-05", "status": "Final", "period": 4, "postseason": False,
            "postponed": False, "home_team_score": 110, "visitor_team_score": 100, "ist_stage": None,
            "home_team": team(1), "visitor_team": team(2), **change}


class Store:
    def __init__(self):
        self.data = {}

    def read_nba(self, path):
        return (deepcopy(self.data[path]), "x") if path in self.data else (None, None)

    def write_nba(self, path, value, sha):
        assert (path in self.data) == (sha is not None)
        self.data[path] = deepcopy(value)


class NbaDataTests(unittest.TestCase):
    def test_only_finished_games_kept(self):
        got = n.snapshot(2025, [game(2), game(1, status="7:00 pm ET", home_team_score=0, visitor_team_score=0),
                                game(3, postponed=True)], AT)
        self.assertEqual((len(got["rows"]), got["not_final"]), (1, 2))
        self.assertEqual(got["rows"][0], "2|2025-11-05|1|2|110|100|4|0|")

    def test_bad_games_refused(self):
        for bad in (game(1, season=2024), game(1, home_team_score=100), game(1, home_team_score=None),
                    game(1, date="2025-01-01"), game(1, visitor_team={"id": 1, "full_name": "Equipe 1"})):
            with self.assertRaises(n.NbaError):
                n.snapshot(2025, [bad], AT)
        with self.assertRaises(n.NbaError):
            n.snapshot(2025, [game(1), game(1)], AT)

    def test_pagination_and_key_never_in_url(self):
        client, seen = n.Client("cle-secrete"), []

        def answer(req, timeout):
            seen.append(req.full_url)
            self.assertEqual(req.headers["Authorization"], "cle-secrete")
            meta = {} if "cursor" in req.full_url else {"next_cursor": 7}
            return io.BytesIO(json.dumps({"data": [game(len(seen))], "meta": meta}).encode())
        client.opener = Mock()
        client.opener.open.side_effect = answer
        with patch("time.sleep"):
            self.assertEqual(len(client.season(2025)), 2)
        self.assertNotIn("cle-secrete", "".join(seen))

    def test_refused_key_stops_at_once(self):
        client = n.Client("cle-secrete")
        client.opener = Mock()
        client.opener.open.side_effect = HTTPError("u", 401, "PRIVE", {}, None)
        store = Store()
        with patch("time.sleep"):
            failed = n.run(store, client, "cle-secrete", AT)
        self.assertEqual(client.calls, 1)
        self.assertIn("401", failed)
        self.assertNotIn("PRIVE", json.dumps(store.data))

    def test_past_seasons_never_rewritten(self):
        store, client = Store(), Mock()
        client.season.side_effect = lambda s, dates=(): [game(s, season=s)]
        self.assertIsNone(n.run(store, client, "cle", AT))
        self.assertEqual(client.season.call_count, len(n.SEASONS))
        self.assertIsNone(n.run(store, client, "cle", AT))
        self.assertEqual(client.season.call_count, len(n.SEASONS) + 1)
        client.season.side_effect = lambda s, dates=(): []
        self.assertIn("ancien relevé", n.run(store, client, "cle", AT + timedelta(hours=21)))
        self.assertEqual(len(store.data[ps.nba_path(2026)]["rows"]), 1)

    def test_short_window_keeps_old_results_and_full_read_daily(self):
        store, seen = Store(), []
        client = Mock()

        def games(season, dates=()):
            seen.append(dates)
            return [game(1, season=season)] + [game(2, season=season, date=f"{season}-12-28")] * (season == 2026)
        client.season.side_effect = games
        n.run(store, client, "cle", AT)
        client.season.side_effect = lambda season, dates=(): (seen.append(dates), [
            game(2, season=season, date="2026-12-28"), game(3, season=season, date="2026-12-30")])[1]
        self.assertIsNone(n.run(store, client, "cle", AT + timedelta(hours=3)))
        self.assertEqual([k for k, _ in seen[-1]], ["start_date", "end_date"])
        self.assertEqual([r.split("|")[0] for r in store.data[ps.nba_path(2026)]["rows"]], ["1", "2", "3"])
        client.season.side_effect = lambda season, dates=(): (seen.append(dates), [])[1]
        self.assertIn("ancien relevé", n.run(store, client, "cle", AT + timedelta(hours=6)))
        self.assertEqual(len(store.data[ps.nba_path(2026)]["rows"]), 3)
        client.season.side_effect = games
        n.run(store, client, "cle", AT + timedelta(hours=21))
        self.assertEqual(seen[-1], ())

    def test_paths_closed(self):
        store = ps.PrivateStore("github_pat_x")
        for path in ("data/latest.json", "history/nba/2017.json"):
            with self.assertRaises(ps.StorageError):
                store.write_nba(path, {}, None)

    def test_no_detail_printed(self):
        with patch.dict("os.environ", {"BALLDONTLIE_API_KEY": "cle-secrete", "VALUE_EDGE_DATA_TOKEN": "github_pat_x"}), \
                patch.object(n, "run", side_effect=RuntimeError("PRIVE")), patch("builtins.print") as out:
            self.assertEqual(n.main(), 1)
        self.assertNotIn("PRIVE", str(out.call_args_list))


if __name__ == "__main__":
    unittest.main()
