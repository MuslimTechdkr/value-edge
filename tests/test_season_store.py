import unittest
from datetime import datetime, timezone, date
from unittest.mock import patch, Mock
from copy import deepcopy
import season_store as s
import collect as c

AT = datetime(2026,12,31,tzinfo=timezone.utc)

def payload():
    def game(i, home, away, status):
        return {"id":i,"competition":{"code":"PL"},"season":{"startDate":"2026-08-01"},
                "utcDate":"2026-08-10T12:00:00Z" if status=="FINISHED" else "2027-01-10T12:00:00Z",
                "homeTeam":{"id":home,"name":f"Fixture {home}"},
                "awayTeam":{"id":away,"name":f"Fixture {away}"},
                "status":status,"score":{"fullTime":{"home":2,"away":1}}}
    return {"matches":[game(1,1,2,"FINISHED"),game(2,2,1,"TIMED")]}

class SeasonTests(unittest.TestCase):
    @patch.dict(s.CODES,{"PL":2})
    def test_finished_only_and_provenance(self):
        got=s.snapshot("PL",s.CURRENT,payload(),AT)
        self.assertEqual(len(got["results"]),1)
        self.assertEqual(got["results"][0]["source"],"football-data.org")
        self.assertEqual(got["scheduled_count"],2)
        self.assertTrue(s.season_status(got,AT.date())["stale"])

    @patch.dict(s.CODES,{"PL":2})
    def test_duplicate_fixture_fails(self):
        p=payload()
        p["matches"].append(deepcopy(p["matches"][0]))
        with self.assertRaises(s.SeasonError):
            s.snapshot("PL",s.CURRENT,p,AT)

    @patch.dict(s.CODES,{"PL":2})
    def test_wrong_season_fails(self):
        with self.assertRaises(s.SeasonError):
            s.snapshot("PL",s.PRIOR,payload(),AT)

    @patch.dict(s.CODES,{"PL":2})
    def test_missing_previous_result_fails(self):
        old=s.snapshot("PL",s.CURRENT,payload(),AT)
        new=deepcopy(old)
        new["results"]=[]
        with self.assertRaises(s.SeasonError):
            s.ensure_no_loss(old,new)

    def test_no_extra_provider_request(self):
        client=Mock()
        client.read.side_effect=[payload(),{}]
        save=Mock()
        warnings=[]
        with patch.object(c,"now",return_value=AT):
            c.read_league(client,"PL",{"code":"PL"},AT.date(),{},warnings,save)
        self.assertEqual(client.read.call_count,2)
        save.assert_called_once_with("PL",payload())

    def test_absent_stale(self):
        self.assertTrue(s.season_status(None,date(2026,12,31))["stale"])
