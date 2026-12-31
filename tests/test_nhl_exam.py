"""Matchs inventés. Aucun réseau, aucune vraie performance."""
from datetime import date, timedelta
import random
import unittest
from unittest.mock import patch

import nhl_exam as x
import nhl_model as m
from private_store import NHL_CLAIM, NHL_EXAM, nhl_path


def season(year, skill=True, days=90):
    rng, out = random.Random(year), []
    for d in range(days):
        order = list(range(32))
        rng.shuffle(order)
        for h, a in zip(order[::2], order[1::2]):
            edge = (a - h) * .09 * skill
            hg, ag = max(0, round(rng.gauss(3.1 + edge / 2, 1.7))), max(0, round(rng.gauss(2.9 - edge / 2, 1.7)))
            out.append(m.Game(year, date(year, 10, 8) + timedelta(days=2 * d), str(h), str(a), hg, ag, hg + .1, ag + .1))
    return out


class NhlTests(unittest.TestCase):
    def test_same_day_scores_never_used(self):
        data = season(2024)
        last = max(g.day for g in data)
        changed = [g if g.day != last else g._replace(hg=9, ag=0, hx=9., ax=0.) for g in data]
        get = lambda rows: [p for _, p, _ in m.walk(rows, (2024,))[1]]
        self.assertEqual(get(data), get(changed))

    def test_home_and_tired(self):
        s, d = m.State(), date(2025, 11, 5)
        self.assertGreater(s.predict(d, "A", "B"), .5)
        s.last["A"] = d - timedelta(days=1)
        self.assertLess(s.predict(d, "A", "B"), .5)

    def test_moved_team_keeps_its_note(self):
        row = "1|2023-11-05|ARI|BOS|3|2|2.5|1.1|30|25|3600|0"
        self.assertEqual(m.games(2023, {"rows": [row]})[0].home, "UTA")

    def test_shootouts_never_judged(self):
        g = m.Game(2025, date(2025, 11, 5), "A", "B", 2, 2, 2., 2.)
        self.assertEqual(x.decided([(g, .6, .5), (g._replace(hg=3), .6, .5)])[0][0].hp, 3)
        self.assertEqual(len(x.decided([(g, .6, .5)])), 0)

    def test_skill_passes_and_luck_fails(self):
        with patch.object(x.common, "SIMULATIONS", 300), patch.object(x.common, "BLOCK_DRAWS", 300):
            get = lambda skill: x.common.judge(x.decided(m.walk([g for y in (2022, 2023, 2024, 2025) for g in season(y, skill)], (2025,))[1]))
            self.assertTrue(get(True)["gates"]["log_loss"])
            self.assertFalse(get(False)["passed"])

    def test_marker_first_single_run_and_changed_data(self):
        order, data = [], {}

        class Store:
            sha = "sha"

            def read_nhl(self, path):
                return (data[path], self.sha) if path in data else (None, None)

            def write_nhl(self, path, value, _):
                order.append(path)
                data[path] = value
        for y in x.SHA:
            data[nhl_path(y)] = {"season": y, "rows": []}
        store = Store()
        with patch.dict(x.SHA, {y: "sha" for y in x.SHA}), patch.object(x, "MINIMUM", 0), \
                patch.object(x.common, "judge", side_effect=lambda rows: {"marker": NHL_CLAIM in data}):
            store.sha = "autre"
            with self.assertRaises(x.ExamError):
                x.run(store)
            self.assertEqual(order, [])
            store.sha = "sha"
            x.run(store)
            self.assertEqual(order, [NHL_CLAIM, NHL_EXAM])
            self.assertTrue(data[NHL_EXAM]["marker"])
            with self.assertRaises(x.ExamError):
                x.run(store)

    def test_not_authorised(self):
        with patch.dict("os.environ", {"EXAM_AUTHORIZATION": x.AUTH}, clear=True), patch("builtins.print") as out:
            self.assertEqual(x.main(), 1)
        out.assert_called_once_with("Examen non autorisé.")


if __name__ == "__main__":
    unittest.main()
