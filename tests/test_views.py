"""Blocs du design « Obsidian Quantum ». Données fictives, aucun réseau."""
from pathlib import Path
import re
import unittest

import views as v

ROOT = Path(v.__file__).parent


class ViewsTests(unittest.TestCase):
    def test_names_are_escaped_everywhere(self):
        bad = "<script>x</script>"
        for html in (v.match(bad, bad, [bad, bad], [50, 30, 20], 0), v.combo(bad, "gagne", bad, bad, [(.5, bad)]), v.line(bad, [bad, bad], 0, 1),
                     v.results([(bad, bad, True, bad)]), v.outcomes([bad, bad], [60, 40], 0), v.row(bad, bad), v.section(bad), v.double(bad, 80, True),
                     v.versus([bad, bad], [60, 40], [55, 45]), v.calibration([(bad, .5, .5)]), v.columns([(bad, 1, 2)]), v.block(bad, "")):
            self.assertNotIn("<script", html)

    def test_initials_instead_of_logos(self):
        for name, wanted in (("Marseille", "MAR"), ("Man. City", "MCI"), ("Man. United", "MUN"), ("Göztepe", "GOZ"), ("AZ", "AZ"), ("", "?")):
            self.assertEqual(v.initials(name), wanted)

    def test_most_likely_outcome_is_green(self):
        self.assertIn('q-fav" style="flex-grow:60"', v.bar([20, 20, 60], 2))
        html = v.match("Liga", "15:00", ["A", "B"], [20, 20, 60], 2)
        self.assertIn("<strong class=q-strong>B</strong>", html)
        self.assertIn("<span class=q-on>2 · 60", html)
        self.assertNotIn("q-strong", v.match("Liga", "15:00", ["A", "B"], [30, 40, 30], 1))  # nul favori : aucune équipe en avant

    def test_weak_favourite_is_not_green(self):
        for parts, green in (([50, 30, 20], True), ([49, 30, 21], False), ([36, 31, 33], False)):
            html = v.match("Liga", "15:00", ["A", "B"], parts, 0) + v.outcomes(["A", "Nul", "B"], parts, 0) + v.line("15:00", ["A"], 0, parts[0])
            self.assertEqual(("q-fav" in html, "q-on" in html, "q-mince" in html, "q-tete" in html), (green, green, not green, not green))

    def test_gap_with_the_market(self):
        html = v.versus(["A", "B"], [64, 36], [60, 40])
        self.assertIn("<td class=q-on>+4 pp</td><td>−4 pp</td>", html)

    def test_green_cells_follow_the_threshold(self):
        row = [("", "A", (.70, .30, .50))]
        self.assertEqual(v.grid("abc", row, (65,) * 3).count("q-net"), 1)
        self.assertEqual(v.grid("abc", row, (65,) * 3, True).count("q-net"), 2)

    def test_success_rate(self):
        self.assertIn("68,4\u00a0%", v.performance(171, 250, "Saison"))
        self.assertNotIn("100,0", v.performance(1, 1, "Saison"))  # un seul match : pas de pourcentage
        self.assertEqual(v.columns([]), "")

    def test_every_class_is_styled(self):
        css = (ROOT / "style.css").read_text(encoding="utf-8")
        used = set(re.findall(r"\bq-[a-z0-9]+\b", (ROOT / "views.py").read_text(encoding="utf-8") + (ROOT / "app.py").read_text(encoding="utf-8")))
        styled = set(re.findall(r"\bq-[a-z0-9]+\b", css))
        self.assertFalse(used - styled - {"q-n"})  # q-n2, q-n3 : nombre de cases
        for old in ("t-pitch", "t-foot", "t-basket", "t-hockey", "Overpass"):
            self.assertNotIn(old, css)


if __name__ == "__main__":
    unittest.main()
