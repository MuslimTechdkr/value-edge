import unittest
from datetime import date
from unittest.mock import Mock
import model3b as b
import final_tour3b as t


def match(season,day,home,away,hg,ag):
    return b.Match(season,date.fromisoformat(day),home,away,hg,ag)


class LastRoundTests(unittest.TestCase):
    def test_protocol_variants_fixed(self):
        self.assertEqual(t.CONTENDERS,("P1","M25","M50","M75"))
        self.assertEqual(t.WEIGHTS,{"M25":.25,"M50":.5,"M75":.75})
        self.assertEqual(t.DRAWS,10000)

    def test_adjustment_uses_adversary_pre_match_rating(self):
        s=t.OpponentState()
        m=match("2023-24","2023-08-01","a","b",2,1)
        s.prepare_day(m.season,m.day,{"a","b"})
        s.elo["b"]=1700
        pre=t.strength(1700)
        p=s.elo_probs(m)
        s.update_day([m],[p])
        self.assertAlmostEqual(s.stats["a"][0],2*pre)
        self.assertAlmostEqual(s.stats["a"][1],1/pre)
        self.assertEqual(s.stats["a"][2],1)
        self.assertAlmostEqual(s.league[0],8*1.4+2)
        self.assertNotEqual(s.elo["b"],1700)

    def test_mix_weight_and_normalization(self):
        self.assertEqual(t.mix((.4,.2,.4),(.2,.4,.4),.5),(.30000000000000004,.30000000000000004,.4))

    def test_same_day_and_future_do_not_change_predictions(self):
        fit=match("2022-23","2023-05-01","a","b",1,0)
        first=match("2023-24","2023-08-01","a","b",0,1)
        other=match("2023-24","2023-08-01","c","d",3,0)
        later=match("2023-24","2023-08-02","a","c",0,0)
        x=t.walk([fit,first,other,later])
        y=t.walk([fit,match(first.season,str(first.day),"a","b",9,9),
                  match(other.season,str(other.day),"c","d",0,4),
                  match(later.season,str(later.day),"a","c",8,8)])
        self.assertEqual([p for _,p in x[:2]],[p for _,p in y[:2]])
        self.assertNotEqual(x[2][1],y[2][1])

    def test_p0_same_as_previous(self):
        rows=[match("2022-23","2023-05-01","a","b",1,0),
              match("2023-24","2023-08-01","a","b",0,1)]
        old,_=b.walk(rows)
        new=t.walk(rows)
        self.assertEqual(old[0][1]["poisson"],new[0][1]["P0"])

    def test_reject_final_and_current(self):
        read=Mock()
        for season in ("2025-26","2026-27"):
            with self.assertRaises(b.ValidationError):
                b.load_archive(read,"PL",season,[])
            with self.assertRaises(b.ValidationError):
                t.walk([match(season,"2025-08-01","a","b",2,0)])
        read.assert_not_called()

    def test_no_switch_without_credible_gain(self):
        z={"adjusted_upper_brier":.01,"adjusted_upper_log_loss":.01,"ece":.02,"log_loss":1.}
        data={c:{name:dict(z) for name in t.MODELS} for c in ("PL","FL1")}
        data["PL"]["M25"].update(adjusted_upper_brier=-.01,adjusted_upper_log_loss=-.02,log_loss=.8)
        self.assertEqual(t.select(data)[0],"P0")
        data["FL1"]["M25"].update(adjusted_upper_brier=-.01,adjusted_upper_log_loss=-.02,log_loss=.8)
        self.assertEqual(t.select(data)[0],"M25")
        data["FL1"]["M25"]["ece"]=.04
        self.assertEqual(t.select(data)[0],"P0")
