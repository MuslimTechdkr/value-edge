"""Joueurs inventés. Aucun réseau."""
from copy import deepcopy
from datetime import date, datetime, timezone
import unittest
from unittest.mock import patch

import nba_players as n
from nba_data import NbaError
from private_store import NBA_INJURIES, NBA_ODDS, nba_path, nba_players_path

NAMES = {f"Equipe {i}": str(i) for i in range(30)}


def line(team, player, day="2026-11-05", minutes=30, **stats):
    return {**{k: 0 for k in n.BOX}, "game_date": date.fromisoformat(day), "team_display_name": f"Equipe {team}",
            "team_id": 100 + team, "athlete_id": player, "minutes": minutes, **stats}


def table():
    return [line(t, 1000 + t, points=20) for t in range(30)]


class Store:
    def __init__(self):
        self.data = {nba_path(y): {"teams": {v: k for k, v in NAMES.items()},
                                   "rows": ["1|2026-11-05|0|1|110|100|4|0|"]} for y in n.SEASONS}

    def read_nba(self, path):
        return (deepcopy(self.data[path]), "x") if path in self.data else (None, None)

    def write_nba(self, path, value, sha):
        assert (path in self.data) == (sha is not None)
        self.data[path] = deepcopy(value)


def source(name):
    if "injuries" in name:
        return [{"team_display_name": "Equipe 0", "status": "Out", "as_of_date": date(2026, 11, 5), "athlete_id": 1000}]
    if "odds" in name:
        row = {"status_state": "pre", "home_team_id": 100, "away_team_id": 101, "home_moneyline_close": -150.0,
               "away_moneyline_close": 130.0, "as_of_date": date(2026, 11, 5), "event_date": datetime(2026, 11, 6, tzinfo=timezone.utc)}
        return [row, {**row, "status_state": "post"}, {**row, "home_moneyline_close": float("nan")}]
    return table()


class NbaPlayersTests(unittest.TestCase):
    def test_sheet_keeps_only_players_who_played(self):
        got = n.players(2026, table() + [line(0, 5, minutes=None), line(0, 6, minutes=float("nan"))], NAMES)
        self.assertEqual(got["rows"][0], "2026-11-05|0|1000:30:20.0")

    def test_value(self):
        r = line(0, 1, points=10, rebounds=10, field_goals_attempted=5, field_goals_made=3, turnovers=1)
        self.assertAlmostEqual(n.value(r), 10 + 7 - 1.4 - 1)

    def test_unknown_status_or_team_refused(self):
        ok = source("injuries")[0]
        for bad in ({**ok, "status": "Mystère"}, {**ok, "team_display_name": "Inconnue"}):
            with self.assertRaises(NbaError):
                n.injuries([bad], NAMES)

    def test_run_keeps_old_reports_and_past_seasons(self):
        store, seen = Store(), []

        def get(name):
            seen.append(name)
            return source(name)
        n.run(store, get)
        self.assertEqual(len(store.data[NBA_ODDS]["rows"]), 1)
        store.data[NBA_INJURIES]["rows"].append("2026-10-01|3|77|O")
        first = len(seen)
        n.run(store, get)
        self.assertEqual(len(seen) - first, 3)  # saison en cours, blessés, cotes
        self.assertIn("2026-10-01|3|77|O", store.data[NBA_INJURIES]["rows"])

    def test_missing_sheets_refused_before_writing(self):
        store = Store()
        store.data[nba_path(2019)]["rows"] = ["1|2019-11-05|0|1|110|100|4|0|"]
        with self.assertRaises(NbaError):
            n.run(store, source)
        self.assertNotIn(nba_players_path(2019), store.data)

    def test_no_detail_printed(self):
        with patch.object(n, "run", side_effect=RuntimeError("PRIVE")), patch("builtins.print") as out, \
                patch.dict("os.environ", {"VALUE_EDGE_DATA_TOKEN": "github_pat_x"}):
            self.assertEqual(n.main(), 1)
        self.assertNotIn("PRIVE", str(out.call_args_list))

    def test_last_version_of_a_list_wins(self):
        old = ["2027-01-01|1|7|O", "2027-01-02|1|7|O", "2027-01-02|1|8|D"]
        self.assertEqual(n.merged(NBA_INJURIES, ["2027-01-02|1|7|D"], old), ["2027-01-01|1|7|O", "2027-01-02|1|7|D"])
        odds = ["2027-01-02|t|1|2|-150|130", "2027-01-02|t|3|4|-110|-110"]
        self.assertEqual(n.merged(NBA_ODDS, ["2027-01-02|t|1|2|-200|170"], odds), ["2027-01-02|t|1|2|-200|170", "2027-01-02|t|3|4|-110|-110"])


if __name__ == "__main__":
    unittest.main()
