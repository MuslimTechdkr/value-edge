"""Only generated scores, fake store and deterministic probabilities."""
import unittest
from datetime import date, timedelta
from unittest.mock import Mock, patch

import final_exam as f
import model3b as b


def generated(code):
    n = f.TEAMS[code]
    fdids = [f"fd:{1000+i}" for i in range(n)]
    if code == "FL1":
        fdids[:2] = f.EXCLUSION
    names = {x: f"Club fictif {i}" for i,x in enumerate(fdids)}
    identity = {"teams": [{"fd_id": x, "fd_name": name, "club_id": f"fake:{i}",
                           "status": "verified_roster_and_registry"}
                          for i,(x,name) in enumerate(names.items())]}
    registry = [{"club_id": r["club_id"], "league": code,
                 "source_names": [r["fd_name"]], "status": "approved"}
                for r in identity["teams"]]
    results = []
    for h in fdids:
        for a in fdids:
            if h == a or (code == "FL1" and (h,a) == f.EXCLUSION):
                continue
            results.append({"id": f"fd:{2000+len(results)}", "teams": [h,a],
                            "score": [1,0], "source": "football-data.org",
                            "kickoff": "2025-08-01T12:00:00Z"})
    data = {"source":"football-data.org","season": f.SEASON,"league":code,
            "scheduled_count": n*(n-1),"teams": names,"results": results}
    return data,identity,registry


class FinalTests(unittest.TestCase):
    def test_full_counts(self):
        for c in f.COUNTS:
            rows, ids = f.final_rows(c,*generated(c))
            self.assertEqual(len(rows), f.COUNTS[c])
            self.assertEqual(len(ids), f.COUNTS[c])

    def test_missing_duplicate_wrong_source_or_identity(self):
        for kind in ("missing","duplicate","id","source","identity","date","schedule","score"):
            with self.subTest(kind=kind):
                d,i,r = generated("PL")
                if kind == "missing": d["results"].pop()
                if kind == "duplicate": d["results"][1]["teams"] = d["results"][0]["teams"]
                if kind == "id": d["results"][1]["id"] = d["results"][0]["id"]
                if kind == "source": d["results"][0]["source"] = "unknown"
                if kind == "identity": i["teams"][1]["club_id"] = i["teams"][0]["club_id"]
                if kind == "date": d["results"][0]["kickoff"] = "2026-08-01T00:00:00Z"
                if kind == "schedule": d["scheduled_count"] -= 1
                if kind == "score": d["results"][0]["score"] = [None,0]
                with self.assertRaises(f.ExamError): f.final_rows("PL",d,i,r)

    def test_exclusion(self):
        d,i,r = generated("FL1")
        d["results"].append({"id":"fd:9999","teams":list(f.EXCLUSION),"score":[0,0],
                             "source":"football-data.org","kickoff":"2026-05-17T12:00:00Z"})
        self.assertEqual(len(f.final_rows("FL1",d,i,r)[0]),305)
        d["results"][-1]["kickoff"] = "2026-05-18T12:00:00Z"
        with self.assertRaises(f.ExamError): f.final_rows("FL1",d,i,r)

    def test_calibration_fixed_seed_and_max(self):
        p = [(0.5,0.25,0.25)]*80
        y = [0]*80
        a = f.calibration(p,y,"PL")
        self.assertEqual(a,f.calibration(p,y,"PL"))
        self.assertAlmostEqual(a["max_ece"],.5)
        self.assertFalse(a["pass"])
        perfect = f.calibration([(1.,0.,0.)]*10,[0]*10,"FL1")
        self.assertEqual(perfect["limit_95"],0)
        self.assertTrue(perfect["pass"])
        self.assertTrue(f.calibration(p,[0]*40+[1]*20+[2]*20,"FL1")["pass"])

    def test_gate_strict(self):
        m = {"delta_brier":-.01,"delta_log_loss":-.01,
             "delta_brier_ci95":[-.02,-.001],"delta_log_loss_ci95":[-.02,-.001]}
        self.assertTrue(f.verdict(m,{"pass":True})[1])
        self.assertFalse(f.verdict(m,{"pass":False})[1])
        m["delta_brier_ci95"][1] = 0
        self.assertFalse(f.verdict(m,{"pass":True})[1])

    def test_no_same_day_or_future_leak(self):
        before = [b.Match("2024-25",date(2025,5,1),"a","b",1,0)]
        day = date(2025,8,1)
        m1 = b.Match(f.SEASON,day,"a","b",1,0)
        m2 = b.Match(f.SEASON,day,"c","d",0,0)
        m3 = b.Match(f.SEASON,date(2025,8,2),"b","a",1,1)
        alter = b.Match(f.SEASON,day,"a","b",9,0)
        a = f.replay(before,[m1,m2,m3])
        z = f.replay(before,[alter,m2,m3])
        self.assertEqual([p for _,p in a[:2]],[p for _,p in z[:2]])
        self.assertNotEqual(a[2][1],z[2][1])

    def test_model_exact(self):
        import hashlib
        from pathlib import Path
        self.assertEqual(hashlib.sha256(Path(b.__file__).read_bytes()).hexdigest(),f.MODEL_SHA)

    def test_existing_claim_or_report_blocks_before_data(self):
        for path in (f.CLAIM,f.REPORT):
            s = Mock()
            s.read.side_effect = lambda p: ({}, "exists") if p == path else (None,None)
            with patch.object(f,"preflight") as pre:
                with self.assertRaises(f.ExamError): f.run(s)
                pre.assert_not_called()
                s.create.assert_not_called()

    def test_preflight_failure_no_claim_or_evaluation(self):
        s = Mock()
        s.read.return_value = (None,None)
        with patch.object(f,"preflight",side_effect=f.ExamError("missing")), patch.object(f,"evaluate") as ev:
            with self.assertRaises(f.ExamError): f.run(s)
            s.create.assert_not_called()
            ev.assert_not_called()

    def test_claim_before_evaluation_and_never_again(self):
        saved = {}
        s = Mock()
        s.read.side_effect = lambda p: (saved[p],"sha") if p in saved else (None,None)
        def create(p,v):
            if p in saved: raise f.ExamError("exists")
            saved[p]=v
        s.create.side_effect = create
        for fail in (True,False):
            saved.clear()
            def evaluate(*args):
                self.assertIn(f.CLAIM,saved)
                if fail: raise RuntimeError("synthetic failure")
                return {"synthetic":True}
            with patch.object(f,"preflight",return_value=({}, {}, {})), patch.object(f,"evaluate",side_effect=evaluate) as ev:
                if fail:
                    with self.assertRaises(RuntimeError): f.run(s)
                    self.assertNotIn(f.REPORT,saved)
                else:
                    f.run(s)
                    self.assertIn(f.REPORT,saved)
                with self.assertRaises(f.ExamError): f.run(s)
                self.assertEqual(ev.call_count,1)

    def test_claim_collision_never_evaluates(self):
        s = Mock()
        s.read.return_value=(None,None)
        s.create.side_effect=f.ExamError("collision")
        with patch.object(f,"preflight",return_value=({}, {}, {})), patch.object(f,"evaluate") as ev:
            with self.assertRaises(f.ExamError): f.run(s)
            ev.assert_not_called()

    def test_preflight_all_leagues_and_pins(self):
        d1,i1,r1 = generated("PL")
        d2,i2,r2 = generated("FL1")
        # Separate fictitious ID namespaces, except approved exclusion constants.
        remap = {k: (k if k in f.EXCLUSION else "fd:"+str(int(k[3:])+10000))
                 for k in d2["teams"]}
        d2["teams"] = {remap[k]:v for k,v in d2["teams"].items()}
        for t in i2["teams"]:
            t["fd_id"] = remap[t["fd_id"]]
        for m in d2["results"]:
            m["id"] = "fd:"+str(int(m["id"][3:])+10000)
            m["teams"] = [remap[k] for k in m["teams"]]
        i1["archive_blob_sha"] = "pl-sha"
        i2["archive_blob_sha"] = "fl-sha"
        manifest = {"schema":1,"season":f.SEASON,"registry_sha":"reg-sha",
                    "leagues":{"PL":i1,"FL1":i2}}
        files = {f.IDENTITIES:(manifest,f.IDENTITY_SHA),f.REGISTRY:(r1+r2,"reg-sha"),
                 f.FINAL_PATHS["PL"]:(d1,"pl-sha"),f.FINAL_PATHS["FL1"]:(d2,"fl-sha")}
        for c in f.COUNTS:
            for season in b.ALLOWED:
                files[b.archive_path(c,season)] = ({"synthetic":True},"hist-sha")
        store = Mock()
        store.read.side_effect = files.__getitem__
        with patch.object(b,"load_archive",return_value=([],[])) as loader:
            history, finals, hashes = f.preflight(store)
            self.assertEqual(loader.call_count,14)
            self.assertEqual([len(finals[c]) for c in ("PL","FL1")],[380,305])
            self.assertEqual(len(hashes),18)
            # Source modified or incomplete: fail before historical replay.
            loader.reset_mock()
            files[f.FINAL_PATHS["FL1"]] = (d2,"altered")
            with self.assertRaises(f.ExamError): f.preflight(store)
            loader.assert_not_called()
            files[f.FINAL_PATHS["FL1"]] = (d2,"fl-sha")
            d2["results"].pop()
            with self.assertRaises(f.ExamError): f.preflight(store)
            loader.assert_not_called()

    def test_evaluation_integration_synthetic(self):
        history, finals = {}, {}
        for c in f.COUNTS:
            history[c] = [b.Match("2024-25",date(2025,5,1),"a","b",1,0)]
            finals[c] = [b.Match(f.SEASON,date(2025,8,1)+timedelta(days=i*7),"a","b",i%3,1)
                         for i in range(8)]
        report = f.evaluate(history,finals)
        self.assertEqual(set(report),set(f.COUNTS))
        for r in report.values():
            self.assertEqual(r["n"],8)
            self.assertIn("delta_log_loss_ci95",r["P0"])
            self.assertIn("limit_95",r["calibration_test"])
            self.assertEqual(r["passed"],all(r["gates"].values()))

    def test_store_creation_does_not_send_replacement_sha(self):
        s = f.ExamStore("github_pat_fake")
        with patch.object(s,"read",return_value=(None,None)), patch.object(s,"verify_private"), patch.object(s,"_request") as request:
            s.create(f.CLAIM,{"synthetic":True})
            args = request.call_args.args
            self.assertEqual(args[1],"PUT")
            self.assertNotIn("sha",args[2])
            with self.assertRaises(f.ExamError): s.create("data/latest.json",{})

    def test_no_workflow_authorization(self):
        with patch.dict("os.environ",{},clear=True), patch.object(f,"ExamStore") as storage:
            self.assertEqual(f.main(),1)
            storage.assert_not_called()


if __name__ == "__main__":
    unittest.main()
