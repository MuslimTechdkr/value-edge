"""Matchs inventés. Aucun réseau."""
from copy import deepcopy
from datetime import date, datetime, timedelta, timezone
import unittest
from unittest.mock import patch

import odds_live
import stats_data as d
import stats_live as s
import stats_model as m

HEAD = "Date,HomeTeam,AwayTeam,HF,AF,HS,AS,HC,AC,HY,AY,HR,AR\n"
AT = datetime(2027, 1, 2, 9, tzinfo=timezone.utc)


def rows(n=40, rough=20):
    """A fait beaucoup de fautes, B peu."""
    return [m.Row(date(2026, 8, 1) + timedelta(days=3 * i), "AB"[i % 2], "CD"[i % 2],
                  {"fautes": (rough if i % 2 == 0 else 8, 12), "tirs": (12, 12), "cartons": (2, 2)}) for i in range(n)]


class ModelTests(unittest.TestCase):
    def test_habits_and_delay(self):
        day = date(2026, 12, 20)
        got = m.forecast(rows(), {(day, "A", "C"), (day, "B", "D")})
        self.assertGreater(got[day, "A", "C"]["fautes"], got[day, "B", "D"]["fautes"])
        late = [*rows(), m.Row(day - timedelta(days=4), "A", "C", {"fautes": (60, 60), "tirs": (1, 1), "cartons": (9, 9)})]
        self.assertEqual(m.forecast(late, {(day, "A", "C")})[day, "A", "C"], got[day, "A", "C"])

    def test_over(self):
        for name, x in m.STATS.items():
            p = [m.over(name, x.main, line) for line in x.lines]
            self.assertTrue(1 > p[0] > p[1] > p[2] > 0)
            self.assertGreater(m.over(name, x.main * 1.3, x.main), m.over(name, x.main, x.main))


class DataTests(unittest.TestCase):
    def test_lines(self):
        text = HEAD + "2026-08-15,A,B,10,12,9,8,1,1,2,3,0,1\n2026-08-16,C,D,,12,9,8,1,1,2,3,0,1\n16/08/2026,E,F,1,2,3,4,0,0,0,0,0,0\n"
        self.assertEqual(d.lines(text, "2026-27"), ["2026-27|2026-08-15|A|B|10|12|9|8|2|4", "2026-27|2026-08-16|E|F|1|2|3|4|0|0"])
        with self.assertRaises(d.StatsError):
            d.lines(HEAD + "2026-08-15,A|,B,10,12,9,8,1,1,2,3,0,1\n", "2026-27")

    def test_saved_once(self):
        class Store(dict):
            read = dict.get
            create = dict.__setitem__
        clubs = [f"K{i}" for i in range(18)]
        text = HEAD + "".join(f"2026-08-15,{a},{b},10,12,9,8,1,1,2,3,0,1\n" for a in clubs for b in clubs if a != b)
        store = Store()
        self.assertEqual(d.run(store, AT, lambda c, y: text), list(m.LEAGUES))
        self.assertEqual(d.run(store, AT, None), [])


class LiveTests(unittest.TestCase):
    def store(self, state="avant", real=()):
        test = self
        lines = ["|".join(map(str, ("2026-27", r.day.isoformat(), r.home, r.away, *(v for x in r.values.values() for v in x)))) for r in rows()]

        class Store:
            saved, entry = None, {"id": "fd:1", "code": "PL", "state": state, "kickoff": "2027-01-02T15:00:00+00:00", "home": "Club A", "away": "Club D"}

            def read(self, path):
                return {s.PREDICTIONS_PATH: {"matches": {"fd:1": self.entry}}, s.stats_path("PL"): {"rows": lines},
                        s.uk_current_path("PL"): {"stats": list(real)}}.get(path, {})

            def book(self):
                return deepcopy(self.saved), self.saved and "a" * 40

            def write(self, value, sha):
                test.assertEqual(sha, self.saved and "a" * 40)
                self.saved = deepcopy(value)
        return Store()

    def go(self, store, at):
        with patch.object(s.m, "LEAGUES", ("PL",)), patch.object(odds_live, "rows_of", return_value=[]), \
                patch.object(s, "clubs", return_value={"Club A": "A", "Club D": "D"}):
            return s.run(store, at)

    def test_frozen_then_compared(self):
        store = self.store()
        self.assertEqual(self.go(store, AT), [])
        mean = store.saved["games"]["fd:1"]["mean"]
        self.assertEqual(list(s.coming(store.saved, AT)), ["2027-01-02"])
        self.assertEqual(s.coming(store.saved, AT + timedelta(hours=7)), {})
        after = self.store("termine", ["2026-27|2027-01-02|A|D|30|20|5|5|1|1"])
        after.saved = store.saved
        self.go(after, AT + timedelta(days=4))
        game = after.saved["games"]["fd:1"]
        self.assertEqual((game["mean"], game["real"]), (mean, {"fautes": 50, "tirs": 10, "cartons": 2}))
        self.assertEqual(set(s.record(after.saved)), set(m.STATS))
        bad = deepcopy(after.saved["games"])
        bad["fd:1"]["mean"]["tirs"] = 1
        with self.assertRaises(ValueError):
            s.check(after.saved["games"], bad, AT + timedelta(days=4))

    def test_trouble_keeps_the_book(self):
        store = self.store()
        self.go(store, AT)
        before = deepcopy(store.saved)
        with patch.object(s, "league", side_effect=KeyError):
            self.assertEqual(self.go(store, AT), ["PL"])
        self.assertEqual(store.saved, before)


if __name__ == "__main__":
    unittest.main()
