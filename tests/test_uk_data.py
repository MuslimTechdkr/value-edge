"""Saisons inventées. Aucun réseau."""
from datetime import date, datetime, timedelta, timezone
import unittest

import uk_data as u
from private_store import UK_LEAGUES, UK_REPORT, uk_path

AT = datetime(2027, 1, 1, 14, tzinfo=timezone.utc)
HEAD = "Div,Date,Time,HomeTeam,AwayTeam,FTHG,FTAG,HS,AS,HST,AST,AvgH,AvgD,AvgA,AvgCH,AvgCD,AvgCA"


def season_csv(season="2024-25", n=16, drop=0):
    start, lines = date(int(season[:4]), 8, 10), [HEAD]
    pairs = [(h, a) for h in range(n) for a in range(n) if h != a]
    for i, (h, a) in enumerate(pairs[drop:]):
        day = (start + timedelta(days=i % 250)).strftime("%d/%m/%Y")
        lines.append(f"T1,{day},17:00,C{h},C{a},1,0,10,8,4,3,2.1,3.3,3.5,2.05,3.4,3.6")
    return "\n".join(lines + [",,,,,,,,,,,,,,,,"])


class Store:
    def __init__(self, **data):
        self.data = data

    def read(self, path):
        return self.data.get(path), "a" * 40 if path in self.data else None

    def write(self, path, value, sha):
        assert path == UK_REPORT or sha is None and path not in self.data
        self.data[path] = value


class UkTests(unittest.TestCase):
    def test_parse(self):
        rows = u.parse("TSL", "2024-25", season_csv())
        self.assertEqual(len(rows), 240)
        self.assertEqual(len(rows[0].split("|")), len(u.FIELDS))
        self.assertTrue(rows[0].endswith("|1|0|10|8|4|3|2.1|3.3|3.5|2.05|3.4|3.6"))

    def test_old_odds_names_and_missing_values(self):
        text = season_csv().replace("AvgH,AvgD,AvgA,AvgCH,AvgCD,AvgCA", "BbAvH,BbAvD,BbAvA,X,Y,Z")
        self.assertTrue(u.parse("TSL", "2024-25", text)[0].endswith("|2.1|3.3|3.5|||"))
        self.assertEqual(u.odds({"a": "2", "b": "", "c": "3"}, "abc"), ["", "", ""])

    def test_bad_files_refused(self):
        good = season_csv()
        line = good.split("\n")[1]
        for bad in (good + "\n" + line, good.replace(",1,0,", ",,0,", 1), good.replace("/2024,", "/2019,", 1),
                    good.replace(",C0,", ",A|B,", 1), HEAD):
            with self.assertRaises(u.UkError):
                u.parse("TSL", "2024-25", bad)

    def test_known_leagues_need_every_match(self):
        found = {"2024-25": {"clubs": ["x"] * 18, "matchs": 306}}
        u.check("BL1", found)
        found["2024-25"]["matchs"] = 305
        with self.assertRaises(u.UkError):
            u.check("BL1", found)

    def test_saved_once_then_never_asked_again(self):
        calls = []

        def get(code, season):
            calls.append(code)
            if code != "TSL":
                raise u.UkError("Source indisponible (503).")
            return season_csv(season)
        store = Store()
        self.assertEqual(u.run(store, AT, get, lambda s: None), [c for c in UK_LEAGUES if c != "TSL"])
        self.assertEqual(calls.count("TSL"), len(u.SEASONS))
        self.assertEqual(store.data[UK_REPORT]["leagues"]["TSL"]["2024-25"]["matchs"], 240)
        calls.clear()
        u.run(store, AT, get, lambda s: None)
        self.assertNotIn("TSL", calls)
        self.assertEqual(len(store.data[uk_path("TSL")]["rows"]), 240 * len(u.SEASONS))


if __name__ == "__main__":
    unittest.main()
