"""Modèle P1 : la force des clubs est apprise surtout avec les cotes des matchs déjà joués. Règles : EXAMEN_COTES.md.

La cote du match à prédire n'est jamais utilisée. Un match n'est appris que cinq jours plus tard, car la source est relevée
deux fois par semaine. Réglages choisis sur 2020-21 à 2023-24, contrôlés sur 2024-25, puis figés.
"""
from collections import namedtuple
from datetime import date, timedelta
import math

NAME = "P1-cotes"
ODDS, GOALS, SHOTS = .3, .005, .02  # part corrigée à chaque match : cotes, buts, tirs cadrés
NEW = .2                            # retard de départ d'un nouveau club, en attaque et en défense
LEVEL = .07                         # part de la correction transmise au niveau du championnat
LAG = timedelta(days=5)
SIZE = 13                           # buts possibles par équipe : 0 à 12

Row = namedtuple("Row", "season day home away hg ag sh sa odds")


def probs(lh, la):
    """Chances 1/N/2 pour deux nombres de buts attendus."""
    a = [math.exp(i * math.log(lh) - lh - math.lgamma(i + 1)) for i in range(SIZE)]
    c = [math.exp(i * math.log(la) - la - math.lgamma(i + 1)) for i in range(SIZE)]
    draw, home, below = 0., 0., 0.
    for x, y in zip(a, c):
        home += x * below
        draw += x * y
        below += y
    return [home, draw, max(1 - home - draw, 1e-9)]


def expected(odds):
    """Buts attendus (en logarithme) cachés derrière trois cotes, marge retirée ; None si une cote manque."""
    if not odds or not all(x > 1 for x in odds):
        return None
    inverse = [1 / x for x in odds]
    p = [x / sum(inverse) for x in inverse]
    tilt, e = .3 * math.log(p[0] / p[2]), 1e-4
    x, y = math.log(1.35) + tilt, math.log(1.35) - tilt

    def gap(u, v):
        q = probs(math.exp(u), math.exp(v))
        return q[0] - p[0], q[2] - p[2]
    for _ in range(60):
        f, g = gap(x, y)
        fx, gx = ((i - j) / e for i, j in zip(gap(x + e, y), (f, g)))
        fy, gy = ((i - j) / e for i, j in zip(gap(x, y + e), (f, g)))
        det = fx * gy - fy * gx
        if abs(det) < 1e-9:
            det = 1e-9
        x -= min(.3, max(-.3, (f * gy - g * fy) / det))
        y -= min(.3, max(-.3, (g * fx - f * gx) / det))
    return min(1.8, max(-3, x)), min(1.8, max(-3, y))


def read(line):
    """Ligne enregistrée par uk_data.py : cotes de clôture, sinon d'ouverture."""
    r = line.split("|")
    prices = r[14:17] if r[14] else r[11:14]
    return Row(r[0], date.fromisoformat(r[1]), r[3], r[4], int(r[5]), int(r[6]),
               int(r[9]) if r[9] else None, int(r[10]) if r[10] else None,
               tuple(float(x) for x in prices) if all(prices) else None)


class State:
    def __init__(self):
        self.attack, self.defence = {}, {}
        self.home, self.away, self.shot = math.log(1.5), math.log(1.2), .31
        self.season, self.before, self.now, self.pending = None, set(), set(), []

    def learn(self, r):
        eh = self.home + self.attack[r.home] - self.defence[r.away]
        ea = self.away + self.attack[r.away] - self.defence[r.home]
        lh, la = math.exp(eh), math.exp(ea)
        uh, ua = GOALS * (min(r.hg, 5) - lh), GOALS * (min(r.ag, 5) - la)
        if r.sh is not None and r.sa is not None:
            uh += SHOTS * (r.sh * self.shot - lh)
            ua += SHOTS * (r.sa * self.shot - la)
            self.shot += .002 * (r.hg + r.ag - self.shot * (r.sh + r.sa)) / max(3, r.sh + r.sa)
        market = expected(r.odds)
        if market:
            uh += ODDS * (market[0] - eh)
            ua += ODDS * (market[1] - ea)
        self.attack[r.home] += uh
        self.defence[r.away] -= uh
        self.attack[r.away] += ua
        self.defence[r.home] -= ua
        self.home += LEVEL * uh
        self.away += LEVEL * ua

    def prepare(self, season, day, clubs):
        if season != self.season:
            while self.pending:
                self.learn(self.pending.pop(0))
            self.before, self.now, self.season = self.now, set(), season
        while self.pending and self.pending[0].day <= day - LAG:
            self.learn(self.pending.pop(0))
        for club in clubs:
            if club not in self.now:
                if self.before and club not in self.before:
                    self.attack[club] = self.defence[club] = -NEW
                self.attack.setdefault(club, 0.)
                self.defence.setdefault(club, 0.)
                self.now.add(club)

    def rates(self, home, away):
        return tuple(math.exp(min(1.6, max(-1.9, x))) for x in (self.home + self.attack[home] - self.defence[away],
                                                               self.away + self.attack[away] - self.defence[home]))


def walk(rows, asked=()):
    """Chances de chaque match demandé, (saison, jour, domicile, extérieur) -> (chances, buts attendus).

    Un match demandé est prédit avec les seuls matchs joués au moins cinq jours avant lui.
    """
    asked = set(asked)
    days = {}
    for r in sorted(rows, key=lambda r: (r.day, r.home)):
        days.setdefault(r.day, ([], set()))[0].append(r)
    for a in asked:
        days.setdefault(a[1], ([], set()))[1].add(a)
    state, out = State(), {}
    for day in sorted(days):
        games, wanted = days[day]
        season = games[0].season if games else min(wanted)[0]
        if any(r.season != season for r in games) or any(a[0] != season for a in wanted):
            raise ValueError("Saisons concurrentes")
        state.prepare(season, day, sorted({c for r in games for c in (r.home, r.away)} | {c for a in wanted for c in a[2:]}))
        for a in wanted:
            rates = state.rates(*a[2:])
            out[a] = probs(*rates), rates
        state.pending += games
    return out
