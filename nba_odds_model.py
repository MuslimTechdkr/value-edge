"""Modèle NBA en test silencieux : le modèle figé, dont les notes apprennent aussi des cotes des matchs déjà joués.

La cote du match à prévoir n'est jamais utilisée. Réglages choisis sur décembre 2025 à juin 2026. Règles : ESSAI_NBA_COTES.md.
"""
from datetime import date, datetime, timedelta
from itertools import groupby
import math

import nba_model as m

ODDS, RESULT = .1, .5  # part de l'écart au marché rattrapée ; part du pas habituel gardée pour le résultat
FEWEST = 3             # bookmakers au moins, dans l'échantillon 2025-26


class State(m.State):
    def update(self, day, games, sheets, odds=None):
        """Sans cote connue pour un match, la correction est celle du modèle figé."""
        plans = []
        for g in games:
            p = (odds or {}).get((g.day, g.home, g.away))
            if p:
                out = [self.missing(t, self.played_without(t, sheets.get((day, t)))) for t in (g.home, g.away)]
                market = 400 * math.log10(p / (1 - p))
                plans.append((g, self.notes.get(g.home, m.BASE), self.notes.get(g.away, m.BASE),
                              ODDS * (market - self.gap(day, g.home, g.away, *out))))
        super().update(day, games, sheets)
        for g, home, away, move in plans:
            change = RESULT * (self.notes[g.home] - home) + move
            self.notes[g.home], self.notes[g.away] = home + change, away - change


def sample(data, teams):
    """Cotes 2025-26 d'Odds-API.io ; `teams` donne le nom de chaque identifiant."""
    idents, out = {name: k for k, name in teams.items()}, {}
    for row in data["rows"]:
        league, start, home, away, _, _, p, books = row.split("|")
        if league == "NBA" and int(books) >= FEWEST:
            # Dix heures de recul : un match du soir aux États-Unis garde sa date américaine.
            day = (datetime.fromisoformat(start.replace("Z", "+00:00")) - timedelta(hours=10)).date()
            out[day, idents[home], idents[away]] = float(p)
    return out


def collected(data):
    """Cotes ESPN relevées chaque jour depuis le 16 décembre 2026, marge retirée."""
    out = {}
    for row in data["rows"]:  # lignes triées : le dernier relevé d'avant match gagne
        seen, start, home, away, a, b = row.split("|")
        day = (datetime.fromisoformat(start) - timedelta(hours=10)).date()
        if date.fromisoformat(seen) <= day:
            raw = [100 / (100 + x) if x > 0 else -x / (100 - x) for x in (int(a), int(b))]
            out[day, home, away] = raw[0] / sum(raw)
    return out


def replay(games, sheets, odds):
    """État après tous les matchs donnés, rejoués dans l'ordre."""
    state = State()
    for day, group in groupby(sorted(games, key=lambda g: (g.day, g.home, g.away)), key=lambda g: g.day):
        group = list(group)
        state.prepare(group[0].season, day)
        state.update(day, group, sheets, odds)
    return state
