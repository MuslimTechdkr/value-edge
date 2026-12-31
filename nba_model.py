"""Modèle NBA figé : chance de victoire de chaque équipe, absences comprises. Les cotes ne sont pas utilisées.

Chaque équipe a une note d'effectif complet, corrigée après chaque match. Chaque joueur a un apport habituel ;
s'il manque, son équipe perd des points. Réglages choisis sur 2020-21 à 2023-24, contrôlés sur 2024-25.
"""
from collections import defaultdict, namedtuple
from datetime import date, timedelta
from itertools import groupby

Game = namedtuple("Game", "season day home away hp ap")
STEP, HOME, CARRY, TIRED, BASE = 16, 40, .6, 40, 1500
MEMORY = .1        # poids du dernier match dans l'apport d'un joueur
START = .6         # apport prudent d'un joueur découvert
BENCH = .35        # apport par minute d'un remplaçant ordinaire
REGULAR = 20       # minutes habituelles pour compter comme titulaire régulier
MISSING = 5        # points de note perdus par unité d'apport manquant
WEIGHTS = {"O": .95, "S": 1., "D": .55}  # forfait, suspendu, incertain : fréquences du premier mois 2026-27
BUBBLE = (date(2020, 7, 1), date(2020, 10, 31))  # terrain neutre, Orlando


class Squads:
    """Apport habituel des joueurs, appris uniquement avec les matchs déjà joués."""
    def __init__(self):
        self.usual, self.team, self.season, self.members = {}, {}, {}, defaultdict(set)

    def regulars(self, team, season):
        return {p: max(0., self.usual[p][1] - BENCH * self.usual[p][0]) for p in self.members[team]
                if self.season[p] == season and self.usual[p][0] >= REGULAR}

    def missing(self, team, season, weights):
        """Apport manquant ; `weights` donne la part d'absence de chaque joueur."""
        return sum(v * weights.get(p, 0.) for p, v in sorted(self.regulars(team, season).items()))

    def learn(self, team, season, sheet):
        for p, (minutes, worth) in sheet.items():
            old = self.usual.get(p)
            self.usual[p] = ([minutes * START, worth * START] if old is None else
                             [old[0] + MEMORY * (minutes - old[0]), old[1] + MEMORY * (worth - old[1])])
            if self.team.get(p) != team:
                self.members[self.team.get(p)].discard(p)
                self.team[p] = team
                self.members[team].add(p)
            self.season[p] = season


class State:
    def __init__(self):
        self.notes, self.last, self.wins, self.season, self.day = {}, {}, [1, 1], None, None
        self.squads = Squads()

    def prepare(self, season, day):
        if self.day is not None and day <= self.day:
            raise ValueError("Date non strictement croissante")
        if season != self.season:
            self.notes = {k: BASE + CARRY * (v - BASE) for k, v in self.notes.items()}
            self.season = season

    def gap(self, day, home, away, out_home, out_away):
        tired = [k in self.last and (day - self.last[k]).days == 1 for k in (home, away)]
        return (self.notes.get(home, BASE) - self.notes.get(away, BASE) + MISSING * (out_away - out_home)
                + (0 if BUBBLE[0] <= day <= BUBBLE[1] else HOME) + TIRED * (tired[1] - tired[0]))

    def missing(self, team, weights):
        return self.squads.missing(team, self.season, weights)

    def predict(self, day, home, away, weights_home, weights_away):
        """Chance de victoire à domicile, avec les absences connues au moment du calcul."""
        return chance(self.gap(day, home, away, self.missing(home, weights_home), self.missing(away, weights_away)))

    def baseline(self):
        return self.wins[0] / sum(self.wins)

    def played_without(self, team, sheet):
        """Après le match : titulaires réguliers qui n'ont pas joué. Sans feuille, aucune correction."""
        return {p: 1. for p in self.squads.members[team] if p not in sheet} if sheet else {}

    def update(self, day, games, sheets):
        """Toutes les corrections partent de l'état du matin."""
        changes = []
        for g in games:
            out = [self.missing(t, self.played_without(t, sheets.get((day, t)))) for t in (g.home, g.away)]
            gap, won = self.gap(day, g.home, g.away, *out), g.hp > g.ap
            margin = (abs(g.hp - g.ap) + 3) ** .8 / (7.5 + .006 * (gap if won else -gap))
            changes.append((g, STEP * margin * (won - chance(gap)), won))
        for g, change, won in changes:
            self.notes[g.home] = self.notes.get(g.home, BASE) + change
            self.notes[g.away] = self.notes.get(g.away, BASE) - change
            self.wins[0 if won else 1] += 1
            for t in (g.home, g.away):
                self.last[t] = day
                self.squads.learn(t, self.season, sheets.get((day, t), {}))
        self.day = day


def chance(gap):
    return 1 / (1 + 10 ** (-gap / 400))


def known_before(reports, day, team):
    """Liste des blessés de la veille, ou à défaut des deux jours d'avant ; jamais celle du jour."""
    for back in (1, 2, 3):
        if day - timedelta(days=back) in reports:
            return {p: WEIGHTS[s] for p, s in reports[day - timedelta(days=back)].get(team, {}).items()}
    return {}


def walk(games, sheets, season=None, reports=None):
    """Rejoue les matchs dans l'ordre. Absences prévues : liste de la veille si `reports`, sinon joueurs réellement absents."""
    state, out = State(), []
    for day, group in groupby(sorted(games, key=lambda g: (g.day, g.home, g.away)), key=lambda g: g.day):
        group = list(group)
        if len({g.season for g in group}) != 1:
            raise ValueError("Saisons concurrentes")
        state.prepare(group[0].season, day)
        if group[0].season == season:
            for g in group:
                known = [known_before(reports, day, t) if reports is not None
                         else state.played_without(t, sheets.get((day, t))) for t in (g.home, g.away)]
                out.append((g, state.predict(day, g.home, g.away, *known), state.baseline()))
        state.update(day, group, sheets)
    return state, out
