import unittest
from datetime import date
from unittest.mock import Mock
import model3b as m
import validation3b as v

def match(s,d,h,a,hg,ag):
    return m.Match(s,date.fromisoformat(d),h,a,hg,ag)

class ModelTests(unittest.TestCase):
    def test_final_archive_rejected_before_read(self):
        read=Mock()
        for season in ("2025-26","2026-27","../2025-26"):
            with self.assertRaises(m.ValidationError):
                m.load_archive(read,"PL",season,[])
        read.assert_not_called()

    def test_private_reader_blocks_final_and_current(self):
        store=v.ValidationStore("github_pat_example")
        store._request=Mock()
        for season in ("2025-26","2026-27"):
            with self.assertRaises(m.ValidationError):
                store.read(f"history/openfootball/{season}/PL.json")
            with self.assertRaises(m.ValidationError):
                store.read_season(f"history/football-data.org/{season}/PL.json")
        store._request.assert_not_called()

    def test_same_day_and_future_no_leak(self):
        fit=match("2022-23","2023-05-10","a","b",1,0)
        first=match("2023-24","2023-08-12","a","b",0,1)
        other=match("2023-24","2023-08-12","c","d",4,0)
        following=match("2023-24","2023-08-13","a","c",0,0)
        base,_=m.walk([fit,first,other,following])
        alter,_=m.walk([fit,match(first.season,str(first.day),"a","b",9,9),
                        match(other.season,str(other.day),"c","d",0,4),
                        match(following.season,str(following.day),"a","c",8,8)])
        self.assertEqual([p for _,p in base[:2]],[p for _,p in alter[:2]])
        self.assertNotEqual(base[2][1],alter[2][1])

    def test_training_order_refuses_final(self):
        with self.assertRaises(m.ValidationError):
            m.walk([match("2025-26","2025-08-01","a","b",2,1)])

    def test_future_date_in_mislabeled_season_rejected(self):
        with self.assertRaises(m.ValidationError):
            m.walk([match("2024-25","2025-08-01","a","b",2,1)])

    def test_state_rejects_repeated_day(self):
        s=m.State()
        day=date(2024,8,1)
        row=m.Match("2024-25",day,"a","b",1,2)
        s.prepare_day(row.season,day,{"a","b"})
        p,_=s.predict(row,0.)
        s.update_day([row],[p["elo"]])
        with self.assertRaises(m.ValidationError):
            s.prepare_day(row.season,day,{"a","b"})

    def test_dc_zero_equals_poisson(self):
        self.assertEqual(m.score_probs(1.5,1.1),m.score_probs(1.5,1.1,0.))
        for rho in (-.2,.2):
            p=m.score_probs(5.,5.,rho)
            self.assertTrue(all(0<=x<=1 for x in p))
            self.assertAlmostEqual(sum(p),1.)

    def test_promoted_new_club_shrunk(self):
        s=m.State()
        d=date(2023,5,1)
        s.prepare_day("2022-23",d,{"a","b"})
        row=m.Match("2022-23",d,"a","b",2,1)
        p,_=s.predict(row,0.)
        s.update_day([row],[p["elo"]])
        s.prepare_day("2023-24",date(2023,8,1),{"a","c"})
        self.assertIn("c",s.promoted)
        self.assertEqual(s.elo["c"],1450.)

    def test_duplicate_alias_rejected(self):
        registry=[{"league":"PL","club_id":"ve:PL:001","source_names":["X","Y"],"status":"pending_review"}]
        with self.assertRaises(m.ValidationError):
            m.source_names(registry,"PL")

    def test_metric_definition(self):
        b,l=m.losses((.5,.25,.25),0)
        self.assertAlmostEqual(b,.375)
        self.assertAlmostEqual(l,.6931471805599453)
