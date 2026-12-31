"""Modèle NBA figé : chance de victoire de chaque équipe. Ni absences, ni cotes.

Chaque équipe a une note, corrigée après chaque match selon le résultat et l'écart de points.
Réglages choisis sur les saisons 2020-21 à 2023-24 uniquement, contrôlés sur 2024-25.
"""
from collections import namedtuple
from datetime import date
from itertools import groupby

Game = namedtuple("Game", "season day home away hp ap")
STEP = 16          # vitesse de correction des notes
HOME = 40          # avantage du terrain, en points de note
CARRY = .6         # part de la note gardée d'une saison à l'autre
TIRED = 50         # équipe qui a joué la veille
BASE = 1500
BUBBLE = (date(2020, 7, 1), date(2020, 10, 31))  # terrain neutre, Orlando


class State:
    def __init__(self):
        self.notes, self.last, self.wins, self.season, self.day = {}, {}, [1, 1], None, None

    def prepare(self, season, day):
        if self.day is not None and day <= self.day:
            raise ValueError("Date non strictement croissante")
        if season != self.season:
            self.notes = {k: BASE + CARRY * (v - BASE) for k, v in self.notes.items()}
            self.season = season

    def gap(self, day, home, away):
        tired = [k in self.last and (day - self.last[k]).days == 1 for k in (home, away)]
        return (self.notes.get(home, BASE) - self.notes.get(away, BASE)
                + (0 if BUBBLE[0] <= day <= BUBBLE[1] else HOME) + TIRED * (tired[1] - tired[0]))

    def predict(self, day, home, away):
        """Chance de victoire de l'équipe à domicile, calculée avant les matchs du jour."""
        return 1 / (1 + 10 ** (-self.gap(day, home, away) / 400))

    def baseline(self):
        return self.wins[0] / sum(self.wins)

    def update(self, day, games):
        """Toutes les corrections partent de l'état du matin."""
        changes = []
        for g in games:
            gap, won = self.gap(day, g.home, g.away), g.hp > g.ap
            expected = 1 / (1 + 10 ** (-gap / 400))
            margin = (abs(g.hp - g.ap) + 3) ** .8 / (7.5 + .006 * (gap if won else -gap))
            changes.append((g, STEP * margin * (won - expected), won))
        for g, change, won in changes:
            self.notes[g.home] = self.notes.get(g.home, BASE) + change
            self.notes[g.away] = self.notes.get(g.away, BASE) - change
            self.last[g.home] = self.last[g.away] = day
            self.wins[0 if won else 1] += 1
        self.day = day


def walk(games, season=None):
    """Rejoue les matchs dans l'ordre ; renvoie l'état final et les prévisions de la saison demandée."""
    state, out = State(), []
    for day, group in groupby(sorted(games, key=lambda g: (g.day, g.home, g.away)), key=lambda g: g.day):
        group = list(group)
        if len({g.season for g in group}) != 1:
            raise ValueError("Saisons concurrentes")
        state.prepare(group[0].season, day)
        if group[0].season == season:
            out += [(g, state.predict(day, g.home, g.away), state.baseline()) for g in group]
        state.update(day, group)
    return state, out
