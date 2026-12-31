"""Modèle P0 ajusté avec les buts attendus (xG). Règles et contrôle : MODELE_XG.md. `model3b.py` reste intact.

Les buts d'un match sont remplacés en partie par les xG dès que ceux-ci sont publiés, au bout de 30 jours.
"""
from collections import Counter, defaultdict
from datetime import timedelta

import model3b as b

SHARE = .7    # part des xG une fois connus
HALF = 540    # demi-vie en jours (P0 : 365)
PRIOR = 3     # pseudo-matchs au niveau de la ligue (P0 : 8)
LAG = 30      # délai de publication de la source, en jours
NAME = "P0-xG"
CHECK = ("2023-24", "2024-25", "2025-26")


class State(b.State):
    def __init__(self, xg):
        super().__init__()
        self.xg, self.pending = xg, []

    def prepare_day(self, season, day, clubs):
        before = self.last
        super().prepare_day(season, day, clubs)
        if before:
            gap = (day - before).days
            k = 2 ** (gap / 365 - gap / HALF)  # la décroissance de P0 est déjà appliquée
            for t in self.stats:
                self.stats[t] = [v * k for v in self.stats[t]]
            self.league = [v * k for v in self.league]
        while self.pending and (day - self.pending[0].day).days > LAG:
            m = self.pending.pop(0)
            weight = SHARE * 2 ** (-(day - m.day).days / HALF)
            home, away = ((x - g) * weight for x, g in zip(self.xg[m.season, m.home, m.away], (m.hg, m.ag)))
            for team, i, j in ((m.home, 0, 1), (m.away, 4, 3)):
                if team in self.stats:
                    self.stats[team][i] += home
                    self.stats[team][j] += away
            self.league[0] += home
            self.league[1] += away

    def rates(self, m):
        lh, la, n = self.league
        bh, ba = lh/n, la/n
        hs, hc, hn, _, _, _ = self.stats[m.home]
        _, _, _, aw, ac, an = self.stats[m.away]
        ha, hd = (.90, 1.10) if m.home in self.promoted else (1., 1.)
        aa, ad = (.90, 1.10) if m.away in self.promoted else (1., 1.)
        home = (hs+PRIOR*bh*ha)/(hn+PRIOR)*(ac+PRIOR*bh*ad)/(an+PRIOR)/bh
        away = (aw+PRIOR*ba*aa)/(an+PRIOR)*(hc+PRIOR*ba*hd)/(hn+PRIOR)/ba
        return min(5., max(.15, home)), min(5., max(.15, away))

    def update_day(self, matches, elo_predictions):
        super().update_day(matches, elo_predictions)
        self.pending += [m for m in matches if (m.season, m.home, m.away) in self.xg]


def link(rows, source):
    """Relie les xG à nos matchs. Chaque lien exige les deux clubs, la date à un jour près et le même score."""
    by_day = defaultdict(list)
    for m in rows:
        by_day[m.day].append(m)
    near = lambda day: [m for k in (-1, 0, 1) for m in by_day.get(day + timedelta(days=k), ())]
    votes = defaultdict(Counter)
    for day, home, away, score, _ in source:
        same = [m for m in near(day) if (m.hg, m.ag) == score]
        for m in same:
            votes[home][m.home] += 1 / len(same)
            votes[away][m.away] += 1 / len(same)
    names = {n: v.most_common(1)[0][0] for n, v in votes.items() if v.most_common(1)[0][1] >= 3}
    names = {n: c for n, c in names.items() if sum(k == c for k in names.values()) == 1}
    out = {}
    for day, home, away, score, xg in source:
        found = [m for m in near(day) if m.home == names.get(home) and m.away == names.get(away)]
        if len(found) == 1 and (found[0].hg, found[0].ag) == score:
            out[found[0].season, found[0].home, found[0].away] = xg
    return out


def coverage(rows, xg):
    """Part des matchs reliés sur les trois saisons complètes de la source."""
    wanted = [m for m in rows if m.season in CHECK]
    return sum((m.season, m.home, m.away) in xg for m in wanted) / len(wanted) if wanted else 0.
