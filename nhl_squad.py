"""Complément NHL à l'essai : corrige la chance du modèle figé avec les absents et les gardiens. Aucun réseau.

Rien ne dépend du match à prévoir : composition devinée d'après les derniers matchs, moins les joueurs signalés absents.
Réglages choisis sur 2019-20 à 2022-23 et contrôlés sur 2023-24 et 2024-25 ; voir ESSAI_NHL_ABSENTS.md.
"""
from collections import defaultdict
import math
import re
import unicodedata

GOALIE, SQUAD = .25, .25  # poids des deux corrections
DOUBT = .6  # part des joueurs « incertains » qui ne jouent pas (relevés de septembre à décembre 2026)
WINDOW, NETS = 15, 25  # matchs récents : joueurs de champ, gardiens


def key(name):
    """« Maveric Lamoureux » et « M. Lamoureux » donnent la même clé."""
    plain = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower().strip()
    first, _, last = plain.partition(" ")
    return first[:1] + re.sub("[^a-z]", "", last or first)


class Squads:
    """Joueurs de champ : valeur par match et compositions récentes."""

    def __init__(self):
        self.total, self.played = defaultdict(float), defaultdict(float)
        self.sheets, self.who = defaultdict(list), {}

    def add(self, team, sheet):
        """Feuille d'un match : [(identifiant, nom, poste, apport)], dans l'ordre des dates."""
        self.sheets[team].append([x[0] for x in sheet])
        for ident, name, position, value in sheet:
            self.who[ident] = (key(name), position == "D")
            self.total[ident] = .97 * self.total[ident] + value
            self.played[ident] = .97 * self.played[ident] + 1

    def value(self, ident):
        return (self.total.get(ident, 0.) + 2.52) / (self.played.get(ident, 0.) + 12)

    def find(self, team, name, position):
        """Identifiants récents de l'équipe qui portent ce nom, à la même ligne."""
        seen = {i for sheet in self.sheets[team][-WINDOW:] for i in sheet}
        return {i for i in seen if self.who[i] == (key(name), position == "D")}

    def probable(self, team, out):
        weight = defaultdict(float)
        for k, sheet in enumerate(reversed(self.sheets[team][-WINDOW:])):
            for i in sheet:
                weight[i] += .8 ** k
        rank = sorted((i for i in weight if i not in out), key=lambda i: (-weight[i], i))
        return [i for i in rank if not self.who[i][1]][:12] + [i for i in rank if self.who[i][1]][:6]

    def gap(self, team, out, doubt=()):
        """Valeur de la composition probable, comparée à la moyenne des derniers matchs."""
        sheets = self.sheets[team][-WINDOW:]
        if len(sheets) < 10:
            return None
        worth = lambda sheet: sum(map(self.value, sheet))
        usual = sum(map(worth, sheets)) / len(sheets)
        sure = worth(self.probable(team, set(out))) - usual
        return sure if not doubt else (1 - DOUBT) * sure + DOUBT * (worth(self.probable(team, set(out) | set(doubt))) - usual)


class Nets:
    """Gardiens : buts évités par rapport aux buts attendus, ramenés vers zéro."""

    def __init__(self):
        self.saved, self.games, self.starts = defaultdict(float), defaultdict(float), defaultdict(list)

    def add(self, team, rows):
        """Gardiens d'une équipe sur un match : [(identifiant, secondes, buts attendus, buts encaissés)]."""
        self.starts[team].append(max(rows, key=lambda r: (r[1], r[0]))[0])
        for ident, seconds, expected, goals in rows:
            w = seconds / 3600
            self.saved[ident] = self.saved[ident] * .995 ** w + expected - goals
            self.games[ident] = self.games[ident] * .995 ** w + w

    def rate(self, ident):
        return self.saved.get(ident, 0.) / (self.games.get(ident, 0.) + 40)

    def gap(self, team, ident):
        recent = self.starts[team][-NETS:]
        return None if len(recent) < 10 else self.rate(ident) - sum(map(self.rate, recent)) / len(recent)


def adjust(p, squad, nets=0.):
    """Corrige la chance à domicile. `squad` et `nets` : avantage à domicile moins avantage à l'extérieur."""
    z = math.log(p / (1 - p)) + SQUAD * squad + GOALIE * nets
    return 1 / (1 + math.exp(-z))
