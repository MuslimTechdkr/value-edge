import base64
import hashlib
import json
import unittest
from datetime import date
from unittest.mock import patch, Mock

import history3a as h

TODAY = date(2026, 12, 31)

def envelope(season, code, rows):
    year = int(season[:4])
    blob = json.dumps({"name": f"{h.LEAGUES[code][1]} {year}/{(year+1)%100:02d}", "matches": rows}).encode()
    return {"source": h.SOURCE, "revision": h.REV, "path": f"{season}/{h.LEAGUES[code][0]}",
            "sha256": hashlib.sha256(blob).hexdigest(),
            "git_blob_sha": hashlib.sha1(b"blob "+str(len(blob)).encode()+b"\0"+blob).hexdigest(),
            "source_bytes_b64": base64.b64encode(blob).decode()}

def row(day="2025-08-01"):
    return {"team1": "Fixture A", "team2": "Fixture B", "date": day, "score": {"ft": [1, 0]}}

class HistoryTests(unittest.TestCase):
    def audit(self, season, rows):
        e = envelope(season, "PL", rows)
        with patch.dict(h.PINNED_BLOBS, {f"{season}:PL": e["git_blob_sha"]}):
            return h.audit_archive("PL", season, e, TODAY)[0]

    def test_roles(self):
        self.assertEqual([h.role(s) for s in ("2018-19","2024-25","2025-26","2026-27")],
                         ["fit","validation","final_holdout","current"])

    def test_holdout_incomplete_no_metrics(self):
        a = self.audit("2025-26", [row()])
        self.assertFalse(a["complete"])
        self.assertNotIn("descriptive_only", a)

    def test_current_excludes_today_and_future(self):
        a = self.audit("2026-27", [row("2026-12-31")])
        self.assertEqual(a["played"], 0)
        self.assertEqual(a["future_or_same_day_scores_excluded"], 1)

    def test_duplicate(self):
        a = self.audit("2025-26", [row(), row()])
        self.assertEqual(a["invalid_or_duplicate"], 1)

    def test_covid_expected(self):
        self.assertEqual(h.expected("FL1","2019-20"), 279)
        self.assertEqual(h.expected("FL1","2025-26"), 306)

    def test_covid_comparison(self):
        s = {"2018-19":{"descriptive_only":{"home_win_rate":0.5}},
             "2019-20":{"descriptive_only":{"home_win_rate":0.25}}}
        self.assertEqual(h.covid_comparison(s)["2019-20"]["home_win_rate"], -0.25)

    def test_exact_candidate_not_confirmed(self):
        latest = {"leagues":{"PL":{"matches":[{"teams":[{"name":"Fixture A","id":"fd:123"}]}]}}}
        result = h.identity_report({"PL":{"Fixture A"},"FL1":set()}, latest, [], TODAY)
        self.assertEqual(result["PL"][0]["exact_candidates"], ["fd:123"])
        self.assertEqual(result["PL"][0]["status"], "unresolved")

    def test_path_rejected(self):
        store = h.HistoryStore("github_pat_example")
        store.verify_private = Mock()
        with self.assertRaises(h.HistoryError):
            store.write("data/latest.json", {}, None)
        store.verify_private.assert_not_called()

    def test_invalid_provenance(self):
        e = envelope("2025-26","PL",[row()])
        with self.assertRaises(h.HistoryError):
            h.audit_archive("PL","2025-26",e,TODAY)

    def test_private_failure_no_details(self):
        with patch.dict("os.environ",{"VALUE_EDGE_DATA_TOKEN":"github_pat_example"}), patch.object(h,"run",side_effect=RuntimeError("PRIVATE")), patch("builtins.print") as printer:
            self.assertEqual(h.main(),1)
            self.assertNotIn("PRIVATE", str(printer.call_args_list))

if __name__ == "__main__":
    unittest.main()


class RegistryTests(unittest.TestCase):
    def test_same_club_twice_in_season_fails(self):
        record = {"league":"PL","club_id":"ve:PL:001","source_names":["Fixture A","Fixture A FC"]}
        with self.assertRaises(h.HistoryError):
            h.validate_registry([record], {("PL","2025-26"):{"Fixture A","Fixture A FC"}})

    def test_same_fd_id_twice_fails(self):
        entries = [{"league":"PL","club_id":f"ve:PL:00{i}","source_names":[f"Fixture {i}"],"fd_id":"fd:1"} for i in (1,2)]
        with self.assertRaises(h.HistoryError):
            h.validate_registry(entries, {})

    def test_aliases_in_distinct_seasons(self):
        record = {"league":"PL","club_id":"ve:PL:001","source_names":["Fixture A","Fixture A FC"],"status":"pending_review"}
        result = h.validate_registry([record], {("PL","2025-26"):{"Fixture A"},("PL","2026-27"):{"Fixture A FC"}})
        self.assertTrue(result["valid_structure"])
        self.assertEqual(result["pending_alias_groups"],1)

    def test_relegated_club_manual_evidence(self):
        a = {"league":"PL","source_name":"Fixture A","confirmed":True,"fd_id":"fd:123",
             "fd_name":"Fixture A FC","source_evidence":"https://github.com/openfootball/football.json/blob/revision/example.json",
             "fd_evidence":"https://api.football-data.org/v4/teams/123","checked_on":"2026-12-30"}
        report = h.identity_report({"PL":{"Fixture A"},"FL1":set()}, {}, [a], TODAY)
        self.assertEqual(report["PL"][0]["status"], "manual_confirmation_recorded")

    def test_current_archive_stale(self):
        e = envelope("2026-27","PL",[row("2026-09-20")])
        with patch.dict(h.PINNED_BLOBS, {"2026-27:PL":e["git_blob_sha"]}):
            status,_ = h.audit_archive("PL","2026-27",e,TODAY)
        self.assertTrue(status["stale"])
        self.assertEqual(status["age_days"],102)
