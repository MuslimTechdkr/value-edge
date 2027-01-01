"""Matchs inventés. Aucun réseau, aucun résultat réel."""
from datetime import date, timedelta
import random
import unittest
from unittest.mock import patch

import odds_exam as e
import odds_model as o
import turkey_exam as t
from private_store import UK_LEAGUES, UK_LIVE, UK_P1_CLAIM, UK_P1_EXAM, uk_path

HEAD = "Div,Date,Time,HomeTeam,AwayTeam,FTHG,FTAG,HS,AS,HST,AST,AvgH,AvgD,AvgA,AvgCH,AvgCD,AvgCA"


def line(season, day, home, away, hg=1, ag=0, odds=("2.05", "3.4", "3.6")):
    return "|".join([season, day.isoformat(), "15:00", home, away, str(hg), str(ag), "10", "8", "4", "3", "2.1", "3.3", "3.5", *odds])


def season(name, start, rounds=12, n=10, rng=random.Random(5)):
    """Aller puis retour, sans affiche en double."""
    out = []
    for k in range(rounds):
        order = [0] + [1 + (i + k) % (n - 1) for i in range(n - 1)]
        for i in range(n // 2):
            pair = (order[i], order[n - 1 - i])
            home, away = pair if k < n - 1 else pair[::-1]
            out.append(line(name, start + timedelta(days=7 * k), f"C{home}", f"C{away}", rng.randint(0, 3), rng.randint(0, 2)))
    return out


class ModelTests(unittest.TestCase):
    def test_odds_are_inverted(self):
        for odds in ((2.0, 3.5, 4.0), (1.1, 11.0, 23.0), (9.0, 5.5, 1.35)):
            inverse = [1 / x for x in odds]
            found = o.probs(*(o.math.exp(x) for x in o.expected(odds)))
            for p, q in zip(found, inverse):
                self.assertAlmostEqual(p, q / sum(inverse), places=3)
        self.assertIsNone(o.expected(None))
        self.assertIsNone(o.expected((1.0, 3.0, 4.0)))

    def test_never_uses_the_match_itself_or_the_last_five_days(self):
        rows = [o.read(x) for x in season("2026-27", date(2026, 8, 15))]
        last = rows[-1]
        ask = (last.season, last.day, last.home, last.away)
        base = o.walk(rows, [ask])[ask]
        for r in rows:
            changed = [x._replace(odds=(1.05, 15.0, 30.0), hg=9) if x == r else x for x in rows]
            got = o.walk(changed, [ask])[ask]
            self.assertEqual(got == base, r.day > last.day - o.LAG, r)

    def test_future_match_and_new_club(self):
        rows = [o.read(x) for x in season("2025-26", date(2025, 8, 15)) + season("2026-27", date(2026, 8, 15))]
        ask = ("2026-27", date(2027, 1, 2), "C1", "Nouveau")
        p, rates = o.walk(rows, [ask])[ask]
        self.assertAlmostEqual(sum(p), 1)
        self.assertGreater(rates[0], rates[1])

    def test_strong_odds_make_a_strong_club(self):
        day = date(2026, 8, 15)
        rows = [o.read(line("2026-27", day + timedelta(days=7 * i), "A", f"B{i}", 0, 0, ("1.2", "7", "15"))) for i in range(6)]
        ask = ("2026-27", day + timedelta(days=60), "A", "B1")
        self.assertGreater(o.walk(rows, [ask])[ask][0][0], .7)


class Store:
    def __init__(self):
        past = {c: season("2024-25", date(2024, 8, 10)) + season("2025-26", date(2025, 8, 10)) for c in UK_LEAGUES}
        self.data = {uk_path(c): {"rows": x} for c, x in past.items()}
        self.data[UK_LIVE] = {"results": season("2026-27", date(2026, 8, 15))}
        self.order = []

    def read(self, path):
        return (self.data[path], "x") if path in self.data else (None, None)

    def create(self, path, value):
        assert path not in self.data
        self.order.append(path)
        self.data[path] = value


def download(path):
    rows = season("2026-27", date(2026, 8, 15)) + [line("2026-27", date(2027, 1, 2), "C0", "X")]
    out = [HEAD]
    for r in rows:
        x = r.split("|")
        out.append(",".join(["E0", date.fromisoformat(x[1]).strftime("%d/%m/%Y"), *x[2:]]))
    return "\n".join(out)


class ExamTests(unittest.TestCase):
    def test_full_run_once(self):
        store = Store()
        sha = {c: t.digest(store.data[uk_path(c)]["rows"]) for c in UK_LEAGUES}
        with patch.object(t, "SHA", sha), patch.object(e.f, "DRAWS", 50), patch.object(e.b, "BOOTSTRAP", 50):
            e.run(store, download, lambda s: None)
            self.assertEqual(store.order[-2:], [UK_P1_CLAIM, UK_P1_EXAM])
            self.assertEqual(len(store.order), len(UK_LEAGUES) + 1)
            report = store.data[UK_P1_EXAM]
            self.assertEqual(report["all"]["n"], 60 * len(UK_LEAGUES))  # le match de janvier n'est pas compté
            self.assertEqual(set(report["leagues"]), set(UK_LEAGUES))
            with self.assertRaises(e.ExamError):
                e.run(store, download, lambda s: None)

    def test_changed_model_refused(self):
        with patch.object(e, "MODEL_SHA", "x"), self.assertRaises(e.ExamError):
            e.run(Store(), download, lambda s: None)


if __name__ == "__main__":
    unittest.main()
