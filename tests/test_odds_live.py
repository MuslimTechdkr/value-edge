"""Matchs inventés. Aucun réseau."""
from datetime import date, datetime, timedelta, timezone
import unittest
from unittest.mock import patch

import odds_exam
import odds_live as live
import odds_model as o
import predict as p
import uk_live as u
from private_store import UK_P1_EXAM, uk_current_path, uk_path
from test_odds_model import HEAD, line, season
from turkey_exam import digest

AT = datetime(2027, 1, 1, 15, tzinfo=timezone.utc)  # vendredi
LINES = season("2026-27", date(2026, 9, 5), rounds=15)
PAST = season("2025-26", date(2025, 9, 5), rounds=15)
REPORT = {"all": {"passed": True}, "model_sha256": odds_exam.MODEL_SHA}


def official():
    rows = [o.read(x) for x in LINES]
    return {"teams": {"fd:" + c: "Club " + c for c in {r.home for r in rows}},
            "results": [{"id": f"r{i}", "kickoff": f"{r.day}T15:00:00+00:00", "teams": ["fd:" + r.home, "fd:" + r.away],
                         "score": [r.hg, r.ag]} for i, r in enumerate(rows)]}


class Data:
    at = AT

    def __init__(self, report=REPORT, read=AT):
        self.files = {UK_P1_EXAM: report, uk_path("PL"): {"rows": PAST},
                      uk_current_path("PL"): {"results": LINES, "read": read.isoformat()}}

    def read(self, path):
        return self.files.get(path), "x"


class ForecastTests(unittest.TestCase):
    def model(self, data=None, **kw):
        with patch.dict(live.SHA, {"PL": digest(PAST)}):
            return p.new_model(Data(**kw), "PL", data or official())

    def test_same_as_the_frozen_model(self):
        day = date(2027, 1, 3)
        got = self.model()([(day, "fd:C1", "fd:C2")])[day, "fd:C1", "fd:C2"]
        rows = [o.read(x) for x in PAST + LINES]
        want = o.walk(rows, [("2026-27", day, "C1", "C2")])["2026-27", day, "C1", "C2"]
        self.assertEqual(got[0], [round(x, 4) for x in want[0]])
        self.assertLessEqual(got[2], day - o.LAG)

    def test_previous_model_takes_over(self):
        self.assertIsNone(self.model(report=None))
        self.assertIsNone(self.model(report={**REPORT, "model_sha256": "x"}))
        self.assertIsNone(self.model(report={**REPORT, "all": {"passed": False}}))
        self.assertIsNone(self.model(read=AT - timedelta(days=15)))
        more = official()
        more["teams"]["fd:X"] = "Club sans résultat"
        self.assertIsNone(self.model(data=more))
        wrong = official()
        for r in wrong["results"]:
            r["score"] = [7, 7]
        self.assertIsNone(self.model(data=wrong))
        self.assertIsNone(p.new_model(Data(), "PL", official()))  # empreinte différente

    def test_recorded_with_the_new_model(self):
        data = official()
        entry = {"state": "Calendrier reçu", "matches": [{"id": "fd:9", "code": "PL", "day": "2027-01-03", "time": "15:00", "status": "Programmé",
                 "teams": [{"id": "fd:C1", "name": "Club C1"}, {"id": "fd:C2", "name": "Club C2"}]}]}
        clubs = {k: k for k in data["teams"]}
        rows, matches = p.played(data, clubs, AT), {}
        p.update_matches(matches, "PL", entry, data, rows, clubs, AT, p1=self.model())
        e = matches["fd:9"]
        self.assertEqual(e["model"], "P1-cotes")
        self.assertNotEqual(e["probs"], e["p0"])
        p.update_matches(matches, "PL", entry, data, rows, clubs, AT, p1=lambda asked: {})
        self.assertEqual((matches["fd:9"]["model"], matches["fd:9"]["probs"]), ("P0", e["p0"]))


class Store:
    def __init__(self):
        self.data = {}

    def read(self, code):
        return self.data.get(code), "x"

    def write(self, code, value, sha):
        self.data[code] = value


def csv(lines):
    out = [HEAD]
    for r in lines:
        x = r.split("|")
        out.append(",".join(["E0", date.fromisoformat(x[1]).strftime("%d/%m/%Y"), *x[2:]]))
    return "\n".join(out)


class CollectTests(unittest.TestCase):
    def test_twice_a_week(self):
        store, calls = Store(), []
        get = lambda path: calls.append(path) or csv(LINES)
        for h in range(7 * 24 + 1):
            u.run(store, AT + timedelta(hours=h), get, lambda s: None)
        self.assertEqual(len(calls), 3 * len(u.CODES))  # premier relevé, puis mardi et vendredi

    def test_failure_keeps_old_results(self):
        store = Store()
        u.run(store, AT, lambda path: csv(LINES), lambda s: None)
        tuesday = AT + timedelta(days=4)
        self.assertEqual(u.run(store, tuesday, lambda path: csv(LINES[:-1]), lambda s: None), ([], list(u.CODES)))
        self.assertEqual(store.data["PL"]["results"], sorted(LINES))
        self.assertEqual(u.run(store, tuesday + timedelta(hours=1), None, None), ([], []))

    def test_first_exam_file_is_accepted(self):
        self.assertFalse(u.due({"read": AT.isoformat(), "results": []}, AT + timedelta(hours=3)))


if __name__ == "__main__":
    unittest.main()
