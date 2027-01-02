"""Deuxième génération du modèle NBA, figée : notes en points, avantage du terrain qui suit son époque, effectif disponible.

Les cotes ne sont pas utilisées. Réglages choisis sur 2020-21 à décembre 2026 ; voir EXAMEN_NBA_3.md.
"""
from collections import defaultdict
from itertools import groupby
import math

from nba_model import BUBBLE

STEP, CARRY, CAP = .0543, .547, 23      # vitesse d'apprentissage, part gardée d'une saison à l'autre, écart plafonné
HOME, DRIFT, TIRED = 2.2, .001, 1.75    # avantage du terrain de départ, sa vitesse de dérive, second match en deux jours
MISSING, ROSTER, SCALE = .1192, .0643, 6.56  # poids des absents, poids de l'effectif disponible, échelle des chances
MEMORY, START, BENCH, REGULAR = .1, .6, .35, 12
SPARE, ROTATION, RECENT = .28, 10, 25   # apport par minute d'un remplaçant, taille de la rotation, jours sans jouer


class State:
    def __init__(self):
        self.notes, self.home, self.last, self.season, self.day = {}, HOME, {}, None, None
        self.usual, self.team, self.seen, self.when, self.members = {}, {}, {}, {}, defaultdict(set)
        self.wins = [1, 1]

    def prepare(self, season, day):
        if self.day is not None and day <= self.day:
            raise ValueError("Date non strictement croissante")
        if season != self.season:
            self.notes = {k: CARRY * v for k, v in self.notes.items()}
            self.season = season

    def missing(self, team, out):
        """Apport habituel perdu, au-dessus d'un remplaçant. `out` : part d'absence de chaque joueur."""
        return sum(max(0., self.usual[p][1] - BENCH * self.usual[p][0]) * out.get(p, 0.) for p in sorted(self.members[team])
                   if self.seen[p] == self.season and self.usual[p][0] >= REGULAR)

    def strength(self, team, day, out):
        """Apport attendu des joueurs disponibles, ramené à 240 minutes."""
        rows = sorted(((self.usual[p][0] * (1 - out.get(p, 0.)), self.usual[p][1] * (1 - out.get(p, 0.))) for p in self.members[team]
                       if self.seen[p] == self.season and (day - self.when[p]).days <= RECENT), reverse=True)[:ROTATION]
        minutes, worth = sum(a for a, _ in rows), sum(b for _, b in rows)
        return worth + SPARE * (240 - minutes) if minutes <= 240 else worth * 240 / minutes

    def margin(self, day, home, away, out_home, out_away):
        rest = [t in self.last and (day - self.last[t]).days == 1 for t in (home, away)]
        return (self.notes.get(home, 0.) - self.notes.get(away, 0.) + (0 if BUBBLE[0] <= day <= BUBBLE[1] else self.home)
                + TIRED * (rest[1] - rest[0]) + MISSING * (self.missing(away, out_away) - self.missing(home, out_home)))

    def predict(self, day, home, away, out_home, out_away):
        """Chance de victoire à domicile, avec les absences connues au moment du calcul."""
        gap = self.margin(day, home, away, out_home, out_away) + ROSTER * (self.strength(home, day, out_home) - self.strength(away, day, out_away))
        return 1 / (1 + math.exp(-gap / SCALE))

    def baseline(self):
        return self.wins[0] / sum(self.wins)

    def played_without(self, team, sheet):
        return {p: 1. for p in self.members[team] if p not in sheet} if sheet else {}

    def update(self, day, games, sheets):
        """Toutes les corrections partent de l'état du matin."""
        errors = [(g, max(-CAP, min(CAP, g.hp - g.ap)) - self.margin(day, g.home, g.away, *(
            self.played_without(t, sheets.get((day, t))) for t in (g.home, g.away)))) for g in games]
        for g, error in errors:
            self.notes[g.home] = self.notes.get(g.home, 0.) + STEP * error / 2
            self.notes[g.away] = self.notes.get(g.away, 0.) - STEP * error / 2
            if not BUBBLE[0] <= day <= BUBBLE[1]:
                self.home += DRIFT * error
            self.wins[0 if g.hp > g.ap else 1] += 1
            for t in (g.home, g.away):
                self.last[t] = day
                self.learn(t, day, sheets.get((day, t), {}))
        self.day = day

    def learn(self, team, day, sheet):
        for p, (minutes, worth) in sheet.items():
            old = self.usual.get(p)
            self.usual[p] = ([minutes * START, worth * START] if old is None else
                             [old[0] + MEMORY * (minutes - old[0]), old[1] + MEMORY * (worth - old[1])])
            if self.team.get(p) != team:
                self.members[self.team.get(p)].discard(p)
                self.team[p] = team
                self.members[team].add(p)
            self.seen[p], self.when[p] = self.season, day


def replay(games, sheets, known, wanted):
    """Rejoue les matchs dans l'ordre. `known(jour, équipe, dernier match)` : absences connues avant le match."""
    state, out = State(), []
    for day, group in groupby(sorted(games, key=lambda g: (g.day, g.home, g.away)), key=lambda g: g.day):
        group = list(group)
        state.prepare(group[0].season, day)
        for g in group:
            if wanted(g):
                out.append((g, state.predict(day, g.home, g.away, *(known(day, t, state.last.get(t)) for t in (g.home, g.away))), state.baseline()))
        state.update(day, group, sheets)
    return state, out
