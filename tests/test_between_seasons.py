from datetime import date
import unittest
from unittest.mock import Mock

import collect as c


class BetweenSeasonsTests(unittest.TestCase):
    def read(self, code, day, start, matches=()):
        client = Mock()
        client.read.return_value = {"matches": list(matches)}
        info = {"plan": "TIER_ONE", "currentSeason": {"startDate": start, "endDate": "2027-12-02"}}
        return c.read_league(client, code, info, day, {}, [])

    def test_announced_season_without_fixtures_is_not_a_failure(self):
        for code, start in (("BSA", "2027-01-01"), ("PL", "2027-08-14")):
            self.assertEqual(self.read(code, date(2027, 1, 1), start)["state"], "Intersaison")

    def test_empty_calendar_during_a_season_is_a_failure(self):
        for code, day in (("PL", date(2027, 1, 1)), ("BSA", date(2027, 5, 1))):
            with self.assertRaises(c.FeedError):
                self.read(code, day, "2026-08-14")


if __name__ == "__main__":
    unittest.main()
