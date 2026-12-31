import unittest
import collect as c
from unittest.mock import patch
from datetime import datetime, timezone

class AdvisoryTests(unittest.TestCase):
    def test_freshness_only_is_not_blocking(self):
        warning = "FL1 · historique privé · saison trop ancienne"
        self.assertEqual(c.blocking_warnings([warning]), [])
        with patch.object(c,"LEAGUES",{"FL1":"Ligue 1"}):
            output = c.report({"leagues":{"FL1":{"state":"Calendrier reçu"}},"warnings":[warning]}, datetime.now(timezone.utc))
        self.assertIn("avertissement",output)
        self.assertNotIn("Couverture partielle",output)

    def test_other_error_still_blocks(self):
        warning = "FL1 · historique privé · saison trop ancienne"
        failure = "FL1 · historique privé · ancien relevé conservé"
        self.assertEqual(c.blocking_warnings([warning,failure]),[failure])

    def test_unrecognized_warning_not_suppressed(self):
        self.assertTrue(c.blocking_warnings(["FL1 · autre erreur · saison trop ancienne"]))
