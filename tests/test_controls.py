"""Contrôles isolés, sans accès réseau, sans clé réelle et sans écriture dans le dépôt."""
from contextlib import redirect_stdout
from copy import deepcopy
from datetime import timedelta
from io import StringIO
import secrets
import unittest
from unittest.mock import Mock, patch
from urllib.error import HTTPError

import streamlit as st
from streamlit.testing.v1 import AppTest
import collect as c

# Sous-ensemble du match historique de la documentation officielle du fournisseur.
# https://docs.football-data.org/general/v4/match.html
# Jamais importé dans l'application ou enregistré dans le dépôt comme calendrier.
PAST = dict(id=330299, utcDate="2022-02-27T16:05:00Z", status="FINISHED",
            lastUpdated="2022-06-06T08:20:24Z", competition={"code":"FL1"},
            homeTeam={"id":531, "name":"ES Troyes AC"},
            awayTeam={"id":516, "name":"Olympique de Marseille"},
            score={"fullTime":{"home":1, "away":1}})
BASE = c.stamp(PAST["utcDate"])
AT = BASE + timedelta(hours=1)


def sample():
    rows = c.window([PAST], "FL1", BASE.date(), {})
    league = dict(read=AT.isoformat(), state="Calendrier reçu", matches=rows)
    return dict(day=AT.date().isoformat(), created=AT.isoformat(), warnings=[],
                requests=0, leagues={"FL1":league})


class Controls(unittest.TestCase):
    def setUp(self):
        st.cache_data.clear()
        self.addCleanup(st.cache_data.clear)
        ctx = patch.object(c, "LEAGUES", {"FL1":"Ligue 1"})
        ctx.start()
        self.addCleanup(ctx.stop)

    def test_clock_and_limit_including_retries(self):
        client = c.Client(secrets.token_hex())
        clock, sent = [0.0], []
        def sleeper(delay):
            clock[0] += delay
        def send(request, timeout):
            sent.append(clock[0])
            if len(sent) in {1, 5, 9}:
                raise HTTPError(request.full_url, 500, "server", {}, None)
            from io import BytesIO
            return BytesIO(b"{}")
        client.next_at = 8
        client.opener.open = send
        with patch.object(c.time,"sleep",sleeper), patch.object(c.time,"monotonic",lambda:clock[0]):
            for _ in range(20):
                client.read("")
            with self.assertRaises(c.FeedError):
                client.read("")
        self.assertEqual(len(sent),23)
        self.assertTrue(all(sum(start <= x < start+60 for x in sent) <= 8 for start in sent))

    def test_no_secret_on_rejected_connection(self):
        key = secrets.token_hex()
        client = c.Client(key)
        client.opener.open = Mock(side_effect=HTTPError("",401,key,{},None))
        with patch.object(c.time,"sleep"), self.assertRaises(c.FeedError) as err:
            client.read("")
        self.assertNotIn(key, str(err.exception))
        self.assertEqual(client.calls,1)

    def test_secret_not_logged_or_stored(self):
        key = secrets.token_hex()
        token = "github_pat_" + secrets.token_hex()
        out = StringIO()
        store = Mock()
        store.read_latest.return_value = (None, None)
        store.read_turkey.return_value = None
        with patch.dict(c.os.environ, {"FOOTBALL_DATA_API_KEY":key, "VALUE_EDGE_DATA_TOKEN":token},clear=True), \
                patch.object(c,"PrivateStore",return_value=store), \
                patch.object(c,"collect",return_value=sample()), redirect_stdout(out):
            c.main()
        store.write_latest.assert_called_once_with(sample(), None)
        for secret in (key, token):
            self.assertNotIn(secret, out.getvalue()+str(store.write_latest.call_args))

    def test_cache_and_repeat_run(self):
        batch = sample()
        client = Mock(calls=0)
        with patch.object(c, "now",return_value=AT+timedelta(minutes=10)):
            for _ in range(3):
                batch = c.collect(client, batch["leagues"])
        client.read.assert_not_called()
        self.assertEqual(batch["leagues"], sample()["leagues"])

    def test_new_date_or_thirty_minutes_expires(self):
        old = sample()["leagues"]["FL1"]
        self.assertTrue(c.fresh(old, AT+timedelta(minutes=29)))
        self.assertFalse(c.fresh(old, AT+timedelta(minutes=30)))
        self.assertFalse(c.fresh(old, AT+timedelta(days=1)))
        self.assertFalse(c.fresh(dict(old,stale=True),AT))

    def test_bad_payload_keeps_archive_and_original_date(self):
        client = Mock(calls=2)
        client.read.side_effect = [{"competitions":[{"code":"FL1"}]}, {"matches":[{}]}, {}]
        old = sample()["leagues"]
        with patch.object(c,"now",return_value=AT+timedelta(days=1)):
            b = c.collect(client,old)
        archived = b["leagues"]["FL1"]
        self.assertTrue(archived["stale"])
        self.assertEqual(archived["read"],old["FL1"]["read"])
        self.assertEqual(archived["matches"],old["FL1"]["matches"])
        self.assertTrue(b["warnings"])
        self.assertFalse(c.upcoming(b, AT))

    def test_total_failure_never_replaces_snapshot(self):
        store = Mock()
        store.read_latest.return_value = (sample(), "a"*40)
        store.read_turkey.return_value = None
        with patch.object(c,"PrivateStore",return_value=store), \
                patch.object(c.Client,"read",side_effect=c.FeedError("429")), \
                patch.dict(c.os.environ,{"FOOTBALL_DATA_API_KEY":secrets.token_hex()}), \
                self.assertRaises(c.FeedError):
            c.main()
        store.write_latest.assert_not_called()

    def test_fallback_is_visible_with_original_date(self):
        with patch("private_store.read_for_app", side_effect=lambda _: sample()), \
                patch.object(c, "now",return_value=AT+timedelta(days=2)):
            at = AppTest.from_file(str(c.ROOT/"app.py")).run()
            self.assertFalse(at.exception)
            self.assertTrue(any("27/02/2022" in x.value for x in at.warning))
            at.selectbox[0].select(BASE.date()).run()
            self.assertEqual(len(at.button),1)
            at.button[0].click().run()
            self.assertFalse(at.exception)
            self.assertEqual(len(at.get("dialog")),1)

    def test_rank_failure_preserves_previous_rank_timestamp(self):
        old = sample()["leagues"]["FL1"]
        old["rank_read"] = AT.isoformat()
        client = Mock()
        client.read.side_effect = [{"matches":[PAST]}, c.FeedError("indisponible")]
        warnings = []
        entry = c.read_league(client,"FL1",{"code":"FL1"},AT.date(),old,warnings)
        self.assertTrue(entry["rank_error"])
        self.assertTrue(warnings)
        self.assertEqual(entry["rank_read"],AT.isoformat())

    def test_repeats_and_conflicts(self):
        rows = c.window([PAST, PAST],"FL1",BASE.date(),{})
        self.assertEqual(len(c.unique_events(rows+rows)),1)
        self.assertEqual(rows[0]["time"],"16:05")
        self.assertEqual(rows[0]["score"],[1,1])
        other = deepcopy(rows[0])
        other["time"] = None
        with self.assertRaises(c.FeedError):
            c.unique_events([*rows,other])

    def test_confirmation_control_at_display_time(self):
        self.assertFalse(c.trusted_tff("https://www.tff.org.evil.invalid/path",AT,AT))
        self.assertFalse(c.trusted_tff("https://tff.org/",AT,AT))
        self.assertFalse(c.trusted_tff("https://tff.org/fixture",AT,AT+timedelta(hours=25)))
        self.assertFalse(c.trusted_tff("https://tff.org/fixture",AT,AT-timedelta(minutes=1)))
        self.assertEqual(c.visible_turkey([{"confirmed":False}], AT), [])

    def test_no_finished_games_in_next_five(self):
        self.assertFalse(c.upcoming(sample(), BASE-timedelta(minutes=1)))
        self.assertNotIn(PAST["homeTeam"]["name"], c.report(sample(), AT))
        self.assertNotIn(PAST["awayTeam"]["name"], c.report(sample(), AT))
        self.assertNotIn("16:05", c.report(sample(), AT))
