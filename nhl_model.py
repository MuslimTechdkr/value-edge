"""Modèle NHL figé : chance de victoire de chaque équipe, hors matchs décidés aux tirs au but.

Une note par équipe, en buts d'écart, corrigée après chaque match avec les buts et les buts attendus (xG).
Ni gardien titulaire, ni absences, ni cotes : ils ne sont pas connus avant le match dans nos sources.
"""
from collections import defaultdict, namedtuple
from datetime import date
from itertools import groupby
import math

Game = namedtuple("Game", "season day home away hg ag hx ax")
STEP, HOME, CARRY, SHARE, TIRED, SLOPE = .025, .2, .85, .5, .4, .8
MOVED = {"ARI": "UTA"}  # franchise déménagée en 2024


class State:
    def __init__(self):
        self.notes, self.last, self.wins, self.season, self.day = defaultdict(float), {}, [1, 1], None, None

    def prepare(self, season, day):
        if self.day is not None and day <= self.day:
            raise ValueError("Date non strictement croissante")
        if season != self.season:
            for t in self.notes:
                self.notes[t] *= CARRY
            self.season = season

    def predict(self, day, home, away):
        tired = [t in self.last and (day - self.last[t]).days == 1 for t in (home, away)]
        gap = self.notes.get(home, 0.) - self.notes.get(away, 0.) + HOME + TIRED * (tired[1] - tired[0])
        return 1 / (1 + math.exp(-SLOPE * gap))

    def baseline(self):
        return self.wins[0] / sum(self.wins)

    def update(self, day, games):
        """Toutes les corrections partent de l'état du matin."""
        changes = []
        for g in games:
            seen = SHARE * (g.hx - g.ax) + (1 - SHARE) * max(-4, min(4, g.hg - g.ag))
            changes.append((g, STEP * (seen - (self.notes[g.home] - self.notes[g.away] + HOME))))
        for g, change in changes:
            self.notes[g.home] += change
            self.notes[g.away] -= change
            self.last[g.home] = self.last[g.away] = day
            if g.hg != g.ag:
                self.wins[0 if g.hg > g.ag else 1] += 1
        self.day = day


def games(season, data):
    out = []
    for row in data["rows"]:
        _, day, home, away, hg, ag, hx, ax, *_ = row.split("|")
        out.append(Game(season, date.fromisoformat(day), MOVED.get(home, home), MOVED.get(away, away),
                        int(hg), int(ag), float(hx), float(ax)))
    return out


def walk(everything, seasons=()):
    """Rejoue les matchs dans l'ordre ; renvoie l'état final et les prévisions des saisons demandées."""
    state, out = State(), []
    for day, group in groupby(sorted(everything, key=lambda g: (g.day, g.home, g.away)), key=lambda g: g.day):
        group = list(group)
        if len({g.season for g in group}) != 1:
            raise ValueError("Saisons concurrentes")
        state.prepare(group[0].season, day)
        if group[0].season in seasons:
            out += [(g, state.predict(day, g.home, g.away), state.baseline()) for g in group]
        state.update(day, group)
    return state, out
