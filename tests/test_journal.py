"""Titres du journal. Analyses fictives, aucun réseau."""
import unittest

import journal as j


def entry(probs, **extra):
    return {"id": "fd:1", "home": "Arsenal FC", "away": "Ipswich Town FC", "probs": probs,
            "promoted": [False, True], "state": "avant", "result": None, **extra}


class JournalTests(unittest.TestCase):
    def test_headline_follows_the_likeliest_outcome(self):
        self.assertEqual(j.headline(entry([.79, .13, .08])), "Arsenal à 79\u00a0% contre Ipswich")
        self.assertEqual(j.headline(entry([.2, .2, .6])), "Ipswich à 60\u00a0% contre Arsenal")
        self.assertEqual(j.headline(entry([.3, .4, .3])), "Match nul à 40\u00a0% entre Arsenal et Ipswich")

    def test_finished_match_says_good_or_missed(self):
        good = entry([.79, .13, .08], state="termine", result=[2, 1])
        self.assertEqual(j.headline(good), "Arsenal 2\u2060–\u20601 Ipswich")
        self.assertIn("Bon résultat.", j.standfirst(good))
        self.assertIn("Raté.", j.standfirst({**good, "result": [1, 1]}))

    def test_open_match_is_not_oversold(self):
        text = j.standfirst(entry([.37, .28, .35]))
        self.assertIn("aucune issue", text)
        self.assertNotIn("net", text.replace("nette", ""))
        self.assertIn("Ipswich est promu", text)
        self.assertIn("victoire d'Ipswich", text)

    def test_red_follows_displayed_number(self):
        self.assertTrue(j.strong(entry([.496, .26, .244])))
        self.assertFalse(j.strong(entry([.484, .262, .254])))

    def test_lead_prefers_upcoming(self):
        done = entry([.9, .05, .05], state="termine", result=[1, 0], id="fd:2")
        self.assertEqual(j.lead([done, entry([.5, .3, .2])])["id"], "fd:1")
        self.assertEqual(j.lead([done])["id"], "fd:2")
        self.assertIsNone(j.lead([]))

    def test_names(self):
        for name, wanted in (("Arsenal FC", "Arsenal"), ("AFC Bournemouth", "Bournemouth"), ("AS Monaco FC", "Monaco"),
                             ("AC Milan", "AC Milan"), ("Bologna FC 1909", "Bologne"), ("SS Lazio", "Lazio"), ("Paris FC", "Paris FC")):
            self.assertEqual(j.short(name), wanted)
        self.assertEqual(j.plain("A*B [x](y) :red"), r"A\*B \[x\]\(y\) \:red")


if __name__ == "__main__":
    unittest.main()
