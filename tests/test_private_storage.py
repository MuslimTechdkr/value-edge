"""Contre-épreuves du stockage sans réseau, sans calendrier réel, sans jeton réel."""
import base64
import json
import secrets
import unittest
from unittest.mock import Mock, patch
from urllib.error import HTTPError

import collect as c
from private_store import PrivateStore, StorageError, REPOSITORY, BASE, NoRedirect


class PrivateStorageTests(unittest.TestCase):
    def setUp(self):
        self.store = PrivateStore("github_pat_" + secrets.token_hex())
        self.meta = {"full_name": REPOSITORY, "private": True, "visibility": "private",
                     "default_branch": "main"}
        self.branch = {"name": "main"}

    def mock(self, *responses):
        self.store._request = Mock(side_effect=responses)

    def test_public_repository_refused_before_reads_or_writes(self):
        for action in (self.store.read_latest, lambda: self.store.write_latest({}, None)):
            self.mock(dict(self.meta, private=False, visibility="public"))
            with self.assertRaises(StorageError):
                action()
            self.store._request.assert_called_once_with("")

    def test_wrong_repository_and_branch_refused(self):
        for change in ({"full_name": "MuslimTechdkr/value-edge"}, {"default_branch": "other"},
                       {"visibility": "internal"}):
            self.mock(dict(self.meta, **change))
            with self.assertRaises(StorageError):
                self.store.read_latest()

    def test_initial_read_and_atomic_update_sha(self):
        self.mock(self.meta, self.branch, None)
        self.assertEqual(self.store.read_latest(), (None, None))
        raw = base64.b64encode(b'{"synthetic":true}').decode()
        self.mock(self.meta, self.branch, {"type":"file","path":"data/latest.json","encoding":"base64",
                                           "sha":"a"*40,"content":raw})
        batch, sha = self.store.read_latest()
        self.assertEqual(batch, {"synthetic":True})
        self.assertEqual(sha, "a"*40)
        self.mock(self.meta, self.branch, {})
        self.store.write_latest(batch, sha)
        args = self.store._request.call_args.args
        self.assertEqual(args[:2], ("/contents/data/latest.json","PUT"))
        self.assertEqual(args[2]["sha"], sha)
        self.assertEqual(json.loads(base64.b64decode(args[2]["content"])), batch)
        self.assertEqual(args[2]["branch"], "main")
        self.assertIn("value-edge-data", BASE)

    def test_missing_or_malformed_token(self):
        for token in ("", "ghp_invalid"):
            with self.assertRaises(StorageError):
                PrivateStore(token)

    def test_redirect_and_http_error_body_not_exposed(self):
        self.assertIsNone(NoRedirect().redirect_request())
        sentinel = secrets.token_hex()
        self.store._opener.open = Mock(side_effect=HTTPError("", 403, sentinel, {}, None))
        with self.assertRaises(StorageError) as caught:
            self.store.read_latest()
        self.assertNotIn(sentinel, str(caught.exception))
        self.assertIn("403", str(caught.exception))

    def test_conflict_refuses_overwrite(self):
        self.mock(self.meta, self.branch, StorageError("conflit"))
        with self.assertRaises(StorageError):
            self.store.write_latest({}, "a"*40)
        self.assertEqual(self.store._request.call_count, 3)

    def test_cache_corruption_refuses_write(self):
        self.mock(self.meta, self.branch, {"type":"file", "path":"data/latest.json",
                                          "encoding":"base64", "sha":"a"*40, "content":"@@@"})
        with self.assertRaises(StorageError):
            self.store.read_latest()

    def test_token_never_written(self):
        self.mock()
        with self.assertRaises(StorageError):
            self.store.write_latest({"bad":self.store._token}, None)
        self.store._request.assert_not_called()

    def test_public_summary_ignores_untrusted_content(self):
        secret = secrets.token_hex()
        batch = {"leagues":{"PL":{"state":secret, "matches":[{"teams":[secret]}]}},
                 "warnings":["PL · " + secret]}
        rendered = c.report(batch, c.now())
        self.assertNotIn(secret, rendered)
        self.assertIn("erreur de collecte", rendered)

    def test_workflows_are_independent_and_branch_restricted(self):
        collect = (c.ROOT / ".github/workflows/calendar.yml").read_text()
        tests = (c.ROOT / ".github/workflows/tests.yml").read_text()
        self.assertNotIn("pull_request", collect)
        self.assertIn("refs/heads/main", collect)
        self.assertIn("environment: collecte-privee", collect)
        self.assertIn("vars.VALUE_EDGE_COLLECTION_ENABLED == 'true'", collect)
        self.assertNotIn("git push", collect)
        self.assertNotIn("contents: write", collect)
        self.assertNotIn("secrets.", tests)
        self.assertIn("pull_request:", tests)
        self.assertNotIn("environment:", tests)
        self.assertNotIn("private_store", tests)
