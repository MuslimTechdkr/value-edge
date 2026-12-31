"""Matchs inventés. Aucun réseau."""
from copy import deepcopy
import io
import unittest
from unittest.mock import patch
import zipfile

import nhl_data as n
from private_store import NHL_REPORT, nhl_goalies_path, nhl_path


def sheet(rows):
    keys = list(rows[0])
    return "\n".join([",".join(keys)] + [",".join(str(r[k]) for k in keys) for r in rows])


def game(season=2025, i=1, **change):
    return {"team": "S.J", "opposingTeam": "BOS", "season": season, "gameId": f"{season}02{i:04d}",
            "gameDate": f"{season}1105", "home_or_away": "HOME", "situation": "all", "iceTime": 3600.0, "xGoalsFor": 2.512,
            "xGoalsAgainst": 1.1, "goalsFor": 3.0, "goalsAgainst": 2.0, "shotsOnGoalFor": 30.0, "shotsOnGoalAgainst": 25.0,
            "playoffGame": 0, **change}


def net(season=2025, **change):
    return {"playerId": 847, "season": season, "gameId": f"{season}020001", "playerTeam": "S.J", "situation": "all",
            "icetime": 3600.0, "xGoals": 1.1, "goals": 2.0, **change}


def source(url):
    if url == n.TEAMS_URL:
        return io.BytesIO(sheet([game(s) for s in n.SEASONS]).encode())
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        z.writestr("g.csv", sheet([net(int(url[-8:-4]))]))
    out.seek(0)
    return out


class Store:
    def __init__(self):
        self.data, self.writes = {}, []

    def read_nhl(self, path):
        return (deepcopy(self.data[path]), "x") if path in self.data else (None, None)

    def write_nhl(self, path, value, sha):
        assert (path in self.data) == (sha is not None)
        self.writes.append(path)
        self.data[path] = deepcopy(value)


class NhlDataTests(unittest.TestCase):
    def test_one_home_row_per_game(self):
        got = n.games(io.StringIO(sheet([game(), game(home_or_away="AWAY"), game(situation="5on5"), game(season=2001)])))[2025]
        self.assertEqual(list(got.values()), ["2025020001|2025-11-05|SJS|BOS|3|2|2.51|1.10|30|25|3600|0"])

    def test_duplicate_or_missing_column_refused(self):
        with self.assertRaises(n.NhlError):
            n.games(io.StringIO(sheet([game(), game()])))
        bad = game()
        del bad["xGoalsFor"]
        with self.assertRaisesRegex(n.NhlError, "xGoalsFor"):
            n.games(io.StringIO(sheet([bad])))

    def test_goalies(self):
        rows = n.goalies(io.StringIO(sheet([net(), net(playerId=9, icetime=0.0), net(situation="5on5")])), 2025)
        self.assertEqual(rows, ["2025020001|SJS|847|3600|1.10|2"])

    def test_run_never_rewrites_past_seasons(self):
        store = Store()
        report = n.run(store, source)
        self.assertEqual(report["seasons"]["2025"]["without_goalie"], 0)
        self.assertIn(nhl_goalies_path(2018), store.data)
        store.data[nhl_path(2020)]["rows"] = ["gardé"]
        store.writes.clear()
        n.run(store, source)
        self.assertEqual(store.writes, [NHL_REPORT])
        self.assertEqual(store.data[nhl_path(2020)]["rows"], ["gardé"])

    def test_no_detail_printed(self):
        with patch.object(n, "run", side_effect=RuntimeError("PRIVE")), patch("builtins.print") as out, \
                patch.dict("os.environ", {"VALUE_EDGE_DATA_TOKEN": "github_pat_x"}):
            self.assertEqual(n.main(), 1)
        self.assertNotIn("PRIVE", str(out.call_args_list))


if __name__ == "__main__":
    unittest.main()
