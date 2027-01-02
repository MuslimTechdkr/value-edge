"""Deuxième examen NBA. Joueurs et matchs inventés, aucun réseau."""
from datetime import date, datetime
import json
from pathlib import Path
import tempfile
import unittest

import nba_exam as x
import nba_exam2 as e

DAY = date(2026, 1, 10)


def row(hour, status, name="Exemple Jr., Jean", team="LA Clippers", day=DAY, when=None):
    return {"team": team, "game_date": day, "report_datetime": when or datetime(2026, 1, 10, hour), "report_player_name": name, "current_status": status}


class ListTests(unittest.TestCase):
    def test_names(self):
        self.assertEqual(e.key("Exemple Jr., Jean"), e.key("Jean Exemple"))
        self.assertEqual(e.key("Dončić, Luka"), e.key("Luka Doncic"))

    def test_only_lists_known_in_time(self):
        names = e.players([{"athlete_id": 7, "athlete_display_name": "Jean Exemple"}])
        table = [row(9, "Questionable"), row(13, "Out"), row(14, "Available")]
        for team in ("LA Clippers", "Los Angeles Clippers"):
            self.assertEqual(e.lists(table, {"1": team}, names), {(DAY, "1"): {"7": "Out"}})
        self.assertEqual(e.lists([row(14, "Out")], {"1": "LA Clippers"}, names), {})

    def test_ambiguous_name_ignored(self):
        names = e.players([{"athlete_id": i, "athlete_display_name": "Jean Exemple"} for i in (7, 8)])
        self.assertEqual(e.lists([row(9, "Out")], {"1": "LA Clippers"}, names), {(DAY, "1"): {}})

    def test_previous_list_two_days_at_most(self):
        official = {(date(2026, 1, 8), "1"): {"7": "Out"}}
        self.assertEqual(e.known(official, {"1": date(2026, 1, 8)}, DAY, "1"), {"7": "Out"})
        self.assertEqual(e.known(official, {"1": date(2026, 1, 8)}, date(2026, 1, 11), "1"), {})
        self.assertEqual(e.known(official, {}, DAY, "1"), {})

    def test_never_twice(self):
        with tempfile.TemporaryDirectory() as folder:
            report = Path(folder) / "rapport.json"
            report.write_text("{}")
            with self.assertRaises(x.ExamError):
                e.main(folder, report)

    def test_changed_data_refused_before_the_claim(self):
        with tempfile.TemporaryDirectory() as folder:
            for name in json.loads((Path(e.__file__).parent / "nba_exam2_inputs.json").read_text()):
                (Path(folder) / name).write_bytes(b"x")
            with self.assertRaises(x.ExamError):
                e.main(folder, Path(folder) / "rapport.json")
            self.assertFalse((Path(folder) / "rapport.json").exists())


if __name__ == "__main__":
    unittest.main()
