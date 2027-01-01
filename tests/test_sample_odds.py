"""Matchs inventés. Aucun réseau."""
from datetime import datetime, timezone
import io
import unittest
import zipfile

import sample_odds as s

AT = datetime(2027, 1, 1, tzinfo=timezone.utc)
HEAD = "event_id,league,kickoff_utc,home_team,away_team,home_score,away_score,result,bookmaker,market,line,price_home,price_draw,price_away,price_over,price_under"


def archive(rows, name="d/odds.csv"):
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        z.writestr("lisezmoi.csv", "a,b\n1,2\n")
        z.writestr(name, "\n".join([HEAD, *rows]))
    return out.getvalue()


def row(i, league="NBA", book="X", line="", home="1.5", draw="", away="3.0", score="100"):
    return f"{i},{league},2026-01-01T00:00:00Z,A{i},B{i},{score},90,H,{book},ML,{line},{home},{draw},{away},,"


class Store:
    data = None

    def read(self):
        return self.data

    def create(self, value):
        assert self.data is None
        self.data = value


class SampleTests(unittest.TestCase):
    def test_median_without_margin(self):
        rows = s.table(archive([row(1), row(1, book="Y", home="1.25", away="5"), row(1, book="Z", home="2", away="2"),
                                row(1, book="W", line="-3.5", home="1.9", away="1.9"), row(1, book="V", draw="9"), row(2, league="Premier League")]))
        self.assertEqual(s.games(rows), ["NBA|2026-01-01T00:00:00Z|A1|B1|100|90|0.6667|3"])

    def test_saved_once(self):
        raw = archive([row(i, league=x) for x in ("USA - NBA", "NHL") for i in (range(301) if "NBA" in x else range(400, 701))])
        store = Store()
        self.assertTrue(s.run(store, AT, lambda: raw))
        self.assertEqual(store.data["count"], {"NBA": 301, "NHL": 301})
        self.assertFalse(s.run(store, AT, None))

    def test_bad_archives_refused(self):
        for raw in (b"x", archive([row(1)]), archive([], "d/x.txt"), archive([row(1, score="")])):
            with self.assertRaises(s.SampleError):
                s.run(Store(), AT, lambda: raw)


if __name__ == "__main__":
    unittest.main()
