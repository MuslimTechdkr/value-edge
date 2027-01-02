"""Clubs, scores et dépôt fictifs. Aucun réseau, aucune donnée réelle."""
from copy import deepcopy
from datetime import date, datetime, timedelta, timezone
import unittest
from unittest.mock import Mock, patch

import streamlit as st
from streamlit.testing.v1 import AppTest

import collect as c
import model3b as b
import performance as perf
import predict as p

AT = datetime(2026, 12, 31, 6, 0, tzinfo=timezone.utc)
CLUBS = {"fd:1": "A", "fd:2": "B", "fd:3": "C", "fd:4": "D"}
PAST = [b.Match("2025-26", date(2026, 5, 1), "A", "B", 2, 0),
        b.Match("2025-26", date(2026, 5, 1), "C", "D", 1, 1),
        b.Match(p.CURRENT, date(2026, 12, 20), "A", "C", 3, 1),
        b.Match(p.CURRENT, date(2026, 12, 20), "B", "D", 0, 1)]


def game(ident, kick, home="fd:1", away="fd:2", status="Programmé"):
    return {"id": ident, "code": "PL", "day": kick.date().isoformat(), "time": kick.strftime("%H:%M"),
            "status": status, "teams": [{"id": home, "name": "Club " + CLUBS[home]},
                                        {"id": away, "name": "Club " + CLUBS[away]}]}


def calendar(*games, **extra):
    return {"state": "Calendrier reçu", "matches": list(games), **extra}


def result(ident, kick, score, home="fd:1", away="fd:2"):
    return {"id": ident, "teams": [home, away], "kickoff": kick.isoformat(), "score": score}


def step(ledger, at, cal, results=(), rows=PAST):
    before = deepcopy(ledger)
    p.update_matches(ledger, "PL", cal, {"results": list(results)}, rows, CLUBS, at)
    p.check_locked(before, ledger, at)
    return ledger


class RulesTests(unittest.TestCase):
    def test_updates_before_kickoff_then_never(self):
        kick = AT + timedelta(days=1)
        led = step({}, AT, calendar(game("fd:9", kick)))
        first = deepcopy(led["fd:9"])
        self.assertAlmostEqual(sum(first["probs"]), 1, places=3)
        more = PAST + [b.Match(p.CURRENT, date(2026, 12, 31), "A", "D", 0, 5)]
        step(led, AT + timedelta(hours=20), calendar(game("fd:9", kick)), rows=more)
        self.assertNotEqual(led["fd:9"]["probs"], first["probs"])
        self.assertEqual(led["fd:9"]["first"], first["first"])
        locked = deepcopy(led["fd:9"])
        step(led, kick + timedelta(hours=3), calendar(game("fd:9", kick, status="Terminé")),
             [result("fd:9", kick, [0, 4])], more + [b.Match(p.CURRENT, kick.date(), "A", "B", 0, 4)])
        self.assertEqual({k: led["fd:9"][k] for k in p.LOCKED}, {k: locked[k] for k in p.LOCKED})
        self.assertEqual((led["fd:9"]["state"], led["fd:9"]["result"]), ("termine", [0, 4]))

    def test_never_added_after_kickoff_or_in_margin(self):
        for delay in (timedelta(hours=-1), timedelta(0), timedelta(minutes=5)):
            self.assertEqual(step({}, AT, calendar(game("fd:9", AT + delay))), {})

    def test_same_day_results_ignored(self):
        kick = AT + timedelta(hours=10)
        a = step({}, AT, calendar(game("fd:9", kick)))
        same_day = PAST + [b.Match(p.CURRENT, AT.date(), "A", "D", 0, 9)]
        z = step({}, AT, calendar(game("fd:9", kick)), rows=same_day)
        self.assertEqual(a, z)

    def test_same_day_matches_do_not_influence_each_other(self):
        kick = AT + timedelta(days=2)
        alone = step({}, AT, calendar(game("fd:9", kick)))
        both = step({}, AT, calendar(game("fd:9", kick), game("fd:8", kick, "fd:3", "fd:4")))
        self.assertEqual(alone["fd:9"], both["fd:9"])

    def test_same_method_as_final_exam(self):
        import final_exam as f
        history = [b.Match("2024-25", date(2025, 5, 1), "A", "B", 2, 1), b.Match("2024-25", date(2025, 5, 1), "C", "D", 0, 0)]
        final = [b.Match("2025-26", date(2025, 8, 1), "A", "C", 1, 0), b.Match("2025-26", date(2025, 8, 9), "B", "A", 2, 2)]
        expected = f.replay(history, final)[-1][1]
        with patch.object(p, "CURRENT", "2025-26"):
            got = p.analyse(p.state_after(history + final[:1]), date(2025, 8, 9), [("B", "A")])["B", "A"]
        for x, y in zip(got["probs"] + got["ref"], expected["poisson"] + expected["frequences"]):
            self.assertAlmostEqual(x, y, places=4)

    def test_analyse_does_not_change_state(self):
        s = p.state_after(PAST)
        one = p.analyse(s, date(2027, 1, 5), [("A", "B")])
        p.analyse(s, date(2027, 1, 2), [("C", "D")])
        self.assertEqual(one, p.analyse(s, date(2027, 1, 5), [("A", "B")]))

    def test_postponed_before_and_after_kickoff(self):
        kick, later = AT + timedelta(days=1), AT + timedelta(days=9)
        led = step({}, AT, calendar(game("fd:9", kick)))
        gone = step(deepcopy(led), AT, calendar(game("fd:9", kick, status="Reporté")))
        self.assertEqual(gone, {})
        frozen = step(led, kick + timedelta(hours=1), calendar(game("fd:9", later)))
        self.assertEqual(frozen[f"fd:9@{kick.date()}"]["state"], "reporte")
        self.assertEqual(frozen["fd:9"]["day"], later.date().isoformat())

    def test_postponed_result_not_counted_for_old_date(self):
        kick = AT + timedelta(days=1)
        led = step({}, AT, calendar(game("fd:9", kick)))
        step(led, kick + timedelta(days=30), calendar(), [result("fd:9", kick + timedelta(days=20), [1, 0])])
        self.assertEqual(led["fd:9"]["state"], "reporte")
        self.assertEqual(perf.live({"matches": led})["n"], 0)

    def test_old_calendar_changes_nothing(self):
        kick = AT + timedelta(days=1)
        led = step({}, AT, calendar(game("fd:9", kick)))
        copy = deepcopy(led)
        step(led, AT + timedelta(hours=2), calendar(stale=True))
        self.assertEqual(led, copy)

    def test_lock_barrier(self):
        kick = AT + timedelta(hours=1)
        led = step({}, AT, calendar(game("fd:9", kick)))
        after = AT + timedelta(hours=2)
        for change in ({"probs": [1, 0, 0]}, {"goals": [9, 9]}, {"computed": (AT + timedelta(minutes=1)).isoformat()}):
            bad = deepcopy(led)
            bad["fd:9"].update(change)
            with self.assertRaises(p.PredictionError):
                p.check_locked(led, bad, after)
        with self.assertRaises(p.PredictionError):
            p.check_locked(led, {}, after)

    def test_failed_league_stays_closed(self):
        report = {"model": "P0", "model_sha256": p.f.MODEL_SHA,
                  "leagues": {"PL": {"passed": True}, "FL1": {"passed": False}}}
        self.assertEqual(p.passed_leagues(report), ["PL"])
        for bad in (None, {**report, "model_sha256": "x"}, {**report, "model": "P1"}):
            with self.assertRaises(p.PredictionError):
                p.passed_leagues(bad)

    def second_exam(self, **change):
        r = {"season": "2025-26", "n": 10, "hits": 5, "ref_hits": 4, "passed": True,
             "P0": {"log_loss": 1.0}, "baseline": {"log_loss": 1.1}}
        return {"model": "P0", "model_sha256": p.f.MODEL_SHA, "inputs": dict(p.x.SHA),
                "leagues": {c: {**r, "passed": c != "ELC"} for c in p.x.SEASONS}, **change}

    def test_second_exam_must_match_frozen_data(self):
        self.assertEqual(p.league_results(None), {})
        self.assertEqual(len(p.league_results(self.second_exam())), 7)
        for bad in ({"inputs": {}}, {"model_sha256": "x"}, {"leagues": {}}):
            with self.assertRaises(p.PredictionError):
                p.league_results(self.second_exam(**bad))

    def run_leagues(self, broken=()):
        kept = {"id": "fd:5", "code": "SA", "day": "2027-01-02", "kickoff": "2027-01-02T12:00:00+00:00", "state": "avant",
                "computed": "2026-12-30T00:00:00+00:00", "result": None, "probs": [.5, .3, .2], "home": "A", "away": "B"}
        store = Mock()
        store.read.side_effect = lambda path: {
            p.f.REPORT: ({"model": "P0", "model_sha256": p.f.MODEL_SHA,
                          "leagues": {c: {"passed": False} for c in p.f.COUNTS}}, "x"),
            p.x.REPORT: (self.second_exam(), "x"), p.LATEST_PATH: ({"leagues": {}}, "x"),
            p.PREDICTIONS_PATH: ({"schema": 1, "season": p.CURRENT, "matches": {"fd:5": kept}}, "x")}.get(path, (None, None))
        opened = []

        def one(_, code, latest, matches, at):
            opened.append(code)
            if code in broken:
                matches.clear()
                raise p.PredictionError("x")
            return {"open": True}
        with patch.object(p.f, "preflight", return_value=({}, {}, {})), patch.object(p, "exam_summary", return_value={}), \
                patch.object(p, "more_league", one):
            trouble = p.run(store, AT)
        return trouble, opened, store.write_ledger.call_args[0][0]

    def test_only_passed_leagues_open(self):
        trouble, opened, book = self.run_leagues()
        self.assertEqual((trouble, sorted(opened)), ([], ["BL1", "DED", "ELC", "PD", "PPL", "SA"]))
        self.assertEqual(book["leagues"]["ELC"], {"open": False, "trial": True, "exam": "rate"})
        self.assertEqual(book["leagues"]["BSA"], {"open": False, "exam": "reussi"})
        self.assertIn("avant ce match", perf.why_missing(book, {"code": "ELC"}))
        self.assertFalse(book["exam"]["ELC"]["passed"])

    def test_trial_league_is_kept_apart(self):
        e = {"id": "fd:7", "code": "ELC", "day": "2027-01-02", "state": "termine", "result": [1, 0], "probs": [.9, .05, .05], "ref": [.4, .3, .3],
             "home": "A", "away": "B", "kickoff": "2027-01-02T12:00:00+00:00"}
        book = {"leagues": {"ELC": {"open": False, "trial": True}}, "matches": {"fd:7": e}}
        self.assertEqual((perf.live(book)["n"], perf.live(book, "ELC")["n"]), (0, 1))
        self.assertIs(perf.find(book, e), e)
        waiting = {**e, "state": "avant", "result": None}
        book["matches"] = {k: {**waiting, "id": k} for k in "abc"}
        p.combos.update(book, AT)
        self.assertEqual(book["combos"], {})

    def test_unconfirmed_time_only_for_trial_and_locked_early(self):
        def entry(code):
            return {"matches": [{"id": "fd:7", "code": code, "day": "2027-01-02", "time": None, "status": "Horaire à confirmer",
                                 "teams": [{"id": 1, "name": "A"}, {"id": 2, "name": "B"}]}]}
        morning = p.instant("2027-01-02T10:54:00+00:00")
        self.assertEqual(p.fixtures(entry("PL"), "PL", morning), {})
        self.assertEqual(p.fixtures(entry("ELC"), "ELC", morning)["fd:7"][0].hour, 11)
        self.assertEqual(p.fixtures(entry("ELC"), "ELC", morning + timedelta(minutes=1)), {})

    def test_one_broken_league_does_not_touch_the_rest(self):
        trouble, _, book = self.run_leagues(broken=("SA",))
        self.assertEqual(trouble, ["SA"])
        self.assertIn("fd:5", book["matches"])
        self.assertTrue(book["leagues"]["PD"]["open"])

    def test_unknown_or_swapped_club_refused(self):
        names = {f"fd:{i}": f"N{i}" for i in range(20)}
        registry = [{"league": "PL", "club_id": f"id{i}", "source_names": [f"N{i}"], "status": "approved"} for i in range(20)]
        manifest = {"leagues": {"PL": {"teams": [{"fd_id": "fd:0", "club_id": "id0"}]}}}
        self.assertEqual(len(p.club_ids("PL", {"teams": names}, manifest, registry)), 20)
        for bad in ({**names, "fd:1": "Inconnu"}, {**names, "fd:0": "N1", "fd:1": "N0"}, {**names, "fd:1": "N2"}):
            with self.assertRaises(p.PredictionError):
                p.club_ids("PL", {"teams": bad}, manifest, registry)

    def test_store_limits(self):
        s = p.PredictionStore("github_pat_fake")
        s._request = Mock()
        with self.assertRaises(p.PredictionError):
            s.read("history/club_registry2.json")
        with self.assertRaises(p.PredictionError):
            s.create(p.f.REPORT, {})
        s._request.assert_not_called()

    def test_errors_never_show_private_content(self):
        with patch.dict("os.environ", {"VALUE_EDGE_DATA_TOKEN": "github_pat_fake"}), \
                patch.object(p, "run", side_effect=RuntimeError("PRIVE")), patch("builtins.print") as out:
            self.assertEqual(p.main(), 1)
            self.assertNotIn("PRIVE", str(out.call_args_list))


def ledger(matches):
    return {"schema": 1, "season": p.CURRENT, "updated": c.now().isoformat(), "matches": matches,
            "leagues": {"PL": {"open": True}, "FL1": {"open": False}},
            "exam": {"PL": {"season": "2025-26", "n": 10, "passed": True, "hits": 5, "ref_hits": 4}}}


class DisplayTests(unittest.TestCase):
    def setUp(self):
        st.cache_data.clear()
        self.addCleanup(st.cache_data.clear)

    def test_percents_always_100(self):
        for probs in ([1/3]*3, [.335, .335, .33], [.7884, .1327, .0788], [1, 0, 0], [.005, .005, .99]):
            self.assertEqual(sum(perf.percents(probs)), 100)

    def test_damaged_ledger_refused(self):
        kick = AT + timedelta(days=1)
        good = step({}, AT, calendar(game("fd:9", kick)))
        self.assertTrue(perf.checked(ledger(good)))
        for change in ({"probs": [.5, .5, .5]}, {"computed": (kick + timedelta(1)).isoformat()}, {"result": [1, 0]}):
            bad = deepcopy(good)
            bad["fd:9"].update(change)
            with self.assertRaises(ValueError):
                perf.checked(ledger(bad))

    def test_live_counts_failures(self):
        kick = AT + timedelta(days=1)
        led = step({}, AT, calendar(game("fd:9", kick), game("fd:8", kick, "fd:3", "fd:4")))
        best = perf.pick(led["fd:9"]["probs"])
        led["fd:9"].update(state="termine", result=[[1, 0], [1, 1], [0, 1]][best])
        other = (perf.pick(led["fd:8"]["probs"]) + 1) % 3
        led["fd:8"].update(state="termine", result=[[1, 0], [1, 1], [0, 1]][other])
        live = perf.live(ledger(led))
        self.assertEqual((live["n"], live["hits"]), (2, 1))
        self.assertEqual(len([x for x in live["last"] if x[0].startswith("✗")]), 1)

    def page(self, matches, book):
        at = c.now()
        batch = {"day": at.date().isoformat(), "created": at.isoformat(), "warnings": [], "requests": 0,
                 "leagues": {k: {"state": "Calendrier reçu", "read": at.isoformat(), "matches": []} for k in c.LEAGUES}}
        batch["leagues"]["PL"]["matches"] = matches
        kwargs = {"side_effect": book} if isinstance(book, Exception) else {"return_value": book}
        with patch("private_store.read_for_app", return_value=batch), \
                patch("private_store.read_predictions_for_app", **kwargs):
            return AppTest.from_file(str(c.ROOT / "app.py"), default_timeout=20).run()

    def item(self, kick):
        m = game("fd:9", kick)
        m.update(score=None, updated=None, referee=None, matchday=1)
        for t in m["teams"]:
            t["rank"] = {}
        return m

    def text(self, app):
        return " ".join(x.proto.body for x in app.get("html"))

    def test_page_with_analysis(self):
        at = c.now()
        kick = at.replace(hour=23, minute=59)
        entry = {"id": "fd:9", "code": "PL", "day": at.date().isoformat(), "kickoff": kick.isoformat(),
                 "home": "Club <A>", "away": "Club B", "probs": [.6, .25, .15], "ref": [.4, .3, .3], "goals": [1.8, .9],
                 "promoted": [True, False], "computed": (kick - timedelta(hours=30)).isoformat(),
                 "first": (kick - timedelta(hours=30)).isoformat(), "results_until": "2026-12-30",
                 "state": "avant", "result": None}
        app = self.page([self.item(kick)], ledger({"fd:9": entry}))
        self.assertFalse(app.exception)
        html = self.text(app)
        self.assertNotIn("Club <A>", html)
        self.assertIn("Club A – Club B", app.button[0].label)
        for word in ("Club A</strong>", "1 · 60\u00a0%", "N · 25\u00a0%", "2 · 15\u00a0%", "Club A ou nul</span><b class=q-net>85\u00a0%"):
            self.assertIn(word, html)
        app.button[0].click().run()
        self.assertFalse(app.exception)
        html = self.text(app)
        self.assertIn("Cotes du marché non disponibles", html)  # aucune cote inventée
        self.assertNotIn("Écart</th>", html)

    def test_combos_are_the_first_thing_shown(self):
        day = c.now().date() + timedelta(days=2)
        leg = {"id": "fd:1", "code": "PL", "kickoff": f"{day}T15:00:00+00:00", "home": "Club <A>", "away": "Club B", "pick": 0, "p": .7}
        combo = {"legs": [leg, {**leg, "id": "fd:2", "home": "Club C", "pick": 2}], "p": .49, "start": leg["kickoff"],
                 "computed": c.now().isoformat(), "state": "avant"}
        old = (c.now().date() - timedelta(days=1)).isoformat()
        app = self.page([self.item(c.now().replace(hour=23, minute=59))],
                        {**ledger({}), "combos": {old: {"jour": {**combo, "p": .34}}, day.isoformat(): {"jour": combo, "cascadeur": {**combo, "p": .0076}}}})
        self.assertFalse(app.exception)
        html = self.text(app)
        self.assertIn("49\u00a0%", html)
        self.assertNotIn("34\u00a0%", html.split("Test sur")[0])
        self.assertIn('<span>Club &lt;A&gt; <b>70</b></span><span>Club B <b>70</b></span>', html)
        self.assertIn("2 équipes, cote juste 2,04", html)
        self.assertNotIn("Club <A>", html)
        self.assertLess(html.index("Cascadeur"), html.index("q-teams"))  # avant tout match

    def test_new_token_is_used_immediately(self):
        seen = []
        with patch("private_store.read_for_app", side_effect=lambda t: seen.append(t)), \
                patch("private_store.read_predictions_for_app", return_value=None):
            for token in ("", "github_pat_nouveau", "github_pat_nouveau"):
                with patch.dict("os.environ", {"VALUE_EDGE_READ_TOKEN": token}):
                    self.assertFalse(AppTest.from_file(str(c.ROOT / "app.py"), default_timeout=20).run().exception)
        self.assertEqual(seen, ["", "github_pat_nouveau"])

    def test_calendar_survives_missing_or_broken_analyses(self):
        kick = c.now().replace(hour=23, minute=59)
        for book in (None, {"schema": 1, "matches": {"x": {}}}, OSError("panne")):
            st.cache_data.clear()
            app = self.page([self.item(kick)], book)
            self.assertFalse(app.exception)
            self.assertEqual(len(app.button), 1)
            self.assertIn("Pas d'analyse fiable", self.text(app))


if __name__ == "__main__":
    unittest.main()
