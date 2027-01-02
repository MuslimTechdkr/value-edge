"""Fautes, tirs et cartons d'un match de foot : total attendu et chance de dépasser une ligne. À l'essai. Figé.

Chaque club a une habitude par statistique, pour lui et pour ses adversaires, corrigée après chaque match. Un match n'est appris que
cinq jours plus tard, car la source est relevée deux fois par semaine. Réglé sur 2019-20 à 2023-24, contrôlé une fois sur 2024-25 et
2025-26 (3 503 matchs, cinq championnats). Ni l'arbitre ni les compositions ne sont connus. Corners : essai sans résultat utile.
"""
from collections import namedtuple
from datetime import date, timedelta
import math

LEAGUES = ("PL", "PD", "SA", "BL1", "FL1")
LAG = timedelta(days=5)
LEVEL = .01  # vitesse de la moyenne du championnat
Setting = namedtuple("Setting", "step shift slope spread lines main")  # spread : logarithme de la dispersion
STATS = {"fautes": Setting(.05, -.002, .391, -5.248, (22.5, 24.5, 26.5), 24.5),
         "tirs": Setting(.05, -.002, .345, -4.596, (24.5, 26.5, 28.5), 24.5),
         "cartons": Setting(.03, -.018, .316, -3.627, (3.5, 4.5, 5.5), 4.5)}
# Chances de 65 % ou plus, pour ou contre, sur la ligne principale : (bons, total).
PAST = {"fautes": (1286, 1688), "tirs": (551, 828), "cartons": (938, 1356)}
# Même compte sur août à décembre 2026 (754 matchs jamais utilisés), fait une seule fois.
NEW = {"fautes": (308, 410), "tirs": (365, 481), "cartons": (269, 379)}

Row = namedtuple("Row", "day home away values")  # values : {statistique: (domicile, extérieur)}


def read(line):
    """« saison|jour|domicile|extérieur|fautes ×2|tirs ×2|cartons ×2 »."""
    _, day, home, away, *v = line.split("|")
    return Row(date.fromisoformat(day), home, away, {k: (int(v[2 * i]), int(v[2 * i + 1])) for i, k in enumerate(STATS)})


class Habit:
    """Une statistique dans un championnat."""
    def __init__(self, name):
        self.set, self.name, self.own, self.against, self.level = STATS[name], name, {}, {}, None

    def learn(self, r):
        home, away = r.values[self.name]
        self.level = self.level or [home + .5, away + .5]
        x, y = home / self.level[0] - 1, away / self.level[1] - 1
        k = self.set.step
        for club, mine, theirs in ((r.home, x, y), (r.away, y, x)):
            self.own[club] = self.own.get(club, 0.) * (1 - k) + k * mine
            self.against[club] = self.against.get(club, 0.) * (1 - k) + k * theirs
        self.level = [self.level[0] + LEVEL * (home - self.level[0]), self.level[1] + LEVEL * (away - self.level[1])]

    def expected(self, home, away):
        total = sum(d.get(c, 0.) for d in (self.own, self.against) for c in (home, away))
        return sum(self.level) * math.exp(self.set.shift + self.set.slope * total)


def forecast(rows, asked):
    """{(jour, domicile, extérieur)} -> totaux attendus, avec les seuls matchs joués au moins cinq jours avant."""
    rows, habits, out, i = sorted(rows, key=lambda r: (r.day, r.home)), {k: Habit(k) for k in STATS}, {}, 0
    for day, home, away in sorted(asked):
        while i < len(rows) and rows[i].day <= day - LAG:
            for h in habits.values():
                h.learn(rows[i])
            i += 1
        out[day, home, away] = {k: round(h.expected(home, away), 2) for k, h in habits.items()}
    return out


def over(name, mean, line):
    """Chance que le total dépasse la ligne (loi binomiale négative)."""
    n = math.exp(-STATS[name].spread)
    p = n / (n + mean)
    return 1 - sum(math.exp(math.lgamma(k + n) - math.lgamma(n) - math.lgamma(k + 1) + n * math.log(p) + k * math.log(1 - p))
                   for k in range(math.floor(line) + 1))
