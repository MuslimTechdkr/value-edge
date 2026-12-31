"""Noms courts. Analyses fictives, aucun réseau."""
import unittest

import journal as j


def entry(probs, **extra):
    return {"id": "fd:1", "home": "Arsenal FC", "away": "Ipswich Town FC", "probs": probs,
            "promoted": [False, True], "state": "avant", "result": None, **extra}


class JournalTests(unittest.TestCase):
    def test_yellow_follows_displayed_number(self):
        self.assertTrue(j.strong(entry([.496, .26, .244])))
        self.assertFalse(j.strong(entry([.484, .262, .254])))

    def test_names(self):
        for name, wanted in (("Arsenal FC", "Arsenal"), ("AFC Bournemouth", "Bournemouth"), ("AS Monaco FC", "Monaco"),
                             ("AC Milan", "AC Milan"), ("Bologna FC 1909", "Bologne"), ("SS Lazio", "Lazio"), ("Paris FC", "Paris FC")):
            self.assertEqual(j.short(name), wanted)
        self.assertEqual(j.plain("A*B [x](y) :red"), r"A\*B \[x\]\(y\) \:red")


if __name__ == "__main__":
    unittest.main()
