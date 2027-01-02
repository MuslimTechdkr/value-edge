"""Recherche NBA : variables calculées avant chaque match. Hors du site, jamais appelé par lui.

Usage : python nba_variables.py DOSSIER_BOX DOSSIER_PRIVE sortie.pkl. Données : SportsDataverse, CC BY 4.0. Aucune donnée n'est publiée ici.
"""
from collections import defaultdict, deque
from datetime import date
from itertools import groupby
import json
import math
from pathlib import Path
import pickle
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import pyarrow.parquet as pq

import nba_exam as x
import nba_exam2 as e
import nba_model2 as n
from nba_players import day_of

PLACES = {  # latitude, longitude, heure d'hiver
    "Atlanta": (33.76, -84.40, -5), "Boston": (42.37, -71.06, -5), "Brooklyn": (40.68, -73.98, -5), "Charlotte": (35.23, -80.84, -5),
    "Chicago": (41.88, -87.67, -6), "Cleveland": (41.50, -81.69, -5), "Dallas": (32.79, -96.81, -6), "Denver": (39.75, -105.01, -7),
    "Detroit": (42.34, -83.06, -5), "Golden State": (37.77, -122.39, -8), "Houston": (29.75, -95.36, -6), "Indiana": (39.76, -86.16, -5),
    "Clippers": (33.95, -118.34, -8), "Lakers": (34.04, -118.27, -8), "Memphis": (35.14, -90.05, -6), "Miami": (25.78, -80.19, -5),
    "Milwaukee": (43.05, -87.92, -6), "Minnesota": (44.98, -93.28, -6), "New Orleans": (29.95, -90.08, -6), "New York": (40.75, -73.99, -5),
    "Oklahoma": (35.46, -97.52, -6), "Orlando": (28.54, -81.38, -5), "Philadelphia": (39.90, -75.17, -5), "Phoenix": (33.45, -112.07, -7),
    "Portland": (45.53, -122.67, -8), "Sacramento": (38.58, -121.50, -8), "San Antonio": (29.43, -98.44, -6), "Toronto": (43.64, -79.38, -5),
    "Utah": (40.77, -111.90, -7), "Washington": (38.90, -77.02, -5)}
COUNTS = {"fga": "field_goals_attempted", "fgm": "field_goals_made", "tpm": "three_point_field_goals_made", "fta": "free_throws_attempted",
          "ftm": "free_throws_made", "orb": "offensive_rebounds", "drb": "defensive_rebounds", "tov": "turnovers", "min": "minutes"}
FACTORS = ("ortg", "efg", "tov", "orb", "ftr")
RATE = .06   # vitesse des notes ajustées à l'adversaire, fixée d'avance
GROUPS = {"elo": ["elo"], "forme": ["pd5", "pd10", "pd20"], "repos": ["repos", "b2b_dom", "b2b_ext"], "voyage": ["km", "fuseau"],
          "lieu": ["lieu"], "stats": ["net", "rythme"] + [f"{s}_{f}" for f in FACTORS[1:] for s in ("att", "def")],
          "absents": ["absents", "effectif"], "arrivees": ["arrivees"]}


def km(a, b):
    f, g = math.radians(a[0]), math.radians(b[0])
    h = math.sin((g - f) / 2) ** 2 + math.cos(f) * math.cos(g) * math.sin(math.radians(b[1] - a[1]) / 2) ** 2
    return 12742 * math.asin(math.sqrt(h))


def boxes(folder, names):
    """Totaux d'équipe par match, à partir des joueurs."""
    out = {}
    for year in range(2020, 2028):
        for r in pq.read_table(folder / f"box{year}.parquet", columns=["game_date", "team_display_name", *COUNTS.values()]).to_pylist():
            team = names.get(r["team_display_name"])
            if team:
                row = out.setdefault((day_of(r["game_date"]), team), defaultdict(float))
                for k, c in COUNTS.items():
                    v = r[c]
                    row[k] += 0. if v is None or v != v else float(v)
    return out


def rates(us, them, points):
    poss = us["fga"] + .44 * us["fta"] - us["orb"] + us["tov"]
    if poss < 50 or us["min"] < 200 or us["orb"] + them["drb"] < 10:
        return None
    return {"ortg": 100 * points / poss, "efg": 100 * (us["fgm"] + .5 * us["tpm"]) / us["fga"], "tov": 100 * us["tov"] / poss,
            "orb": 100 * us["orb"] / (us["orb"] + them["drb"]), "ftr": 100 * us["ftm"] / us["fga"], "pace": 240 * poss / us["min"]}


def build(folder, private):
    played, sheets = [], {}
    for s in range(2019, 2027):
        data = json.loads((private / f"nba-{s}.json").read_text())
        played += x.games(s, data)
        sheets.update(x.sheets(json.loads((private / f"pl-{s}.json").read_text())))
    teams = data["teams"]
    names = {name: i for i, name in teams.items()}
    names.update({b: names[a] for a, b in e.SAME.items() if a in names})
    where = {i: next(v for k, v in PLACES.items() if k in name) for i, name in teams.items()}
    official = {}
    for y in range(2020, 2028):
        official.update(e.lists(pq.read_table(folder / f"off{y}.parquet").to_pylist(), teams, e.players(pq.read_table(folder / f"box{y}.parquet").to_pylist()), 14))
    box = boxes(folder, names)
    state, season = n.State(), None
    elo, diffs, lieu = defaultdict(lambda: 1500.), defaultdict(lambda: deque(maxlen=20)), defaultdict(float)
    note, mean = defaultdict(float), {"ortg": 108., "efg": 52., "tov": 13.5, "orb": 24., "ftr": 20., "pace": 99.}
    place, count, first = {}, defaultdict(int), {}
    rows, used = [], 0
    for day, group in groupby(sorted(played, key=lambda g: (g.day, g.home, g.away)), key=lambda g: g.day):
        group = list(group)
        state.prepare(group[0].season, day)
        if group[0].season != season:
            season = group[0].season
            elo.update({t: .75 * v + .25 * 1505 for t, v in elo.items()})
            note.update({k: .55 * v for k, v in note.items()})
            lieu.update({k: .5 * v for k, v in lieu.items()})
            diffs.clear()
            place.clear()
        tampa = {i: PLACES["Orlando"] if season == 2020 and teams[i].startswith("Toronto") else where[i] for i in where}
        for g in group:
            h, a = g.home, g.away
            out = [{p: e.WEIGHTS[s] for p, s in e.known(official, {t: state.last[t]} if t in state.last else {}, day, t).items()} for t in (h, a)]
            rest = [min(5, (day - state.last[t]).days) if t in state.last else 5 for t in (h, a)]
            form = lambda t, k: (lambda v: sum(v) / (len(v) + 3))(list(diffs[t])[-k:])  # ramené vers zéro en début de saison
            trip = [km(place.get(t, tampa[t]), tampa[h]) if rest[i] < 4 else 0. for i, t in enumerate((h, a))]
            zone = [abs(place.get(t, tampa[t])[2] - tampa[h][2]) if rest[i] < 4 else 0 for i, t in enumerate((h, a))]
            new = lambda t: sum(state.usual[p][0] for p in state.members[t] if state.seen[p] == season and (day - state.when[p]).days <= 25
                                and count[p, t] < 15 and first.get(season, day) != day and (day - first.get(season, day)).days > 40) / 240
            f = {"elo": (elo[h] - elo[a]) / 28, "repos": rest[0] - rest[1], "b2b_dom": rest[0] == 1, "b2b_ext": rest[1] == 1,
                 "km": (trip[1] - trip[0]) / 1000, "fuseau": zone[1] - zone[0], "lieu": lieu[h, 1] - lieu[a, 0],
                 "net": note[h, "ortg", 0] - note[h, "ortg", 1] - note[a, "ortg", 0] + note[a, "ortg", 1], "rythme": note[h, "pace", 0] + note[a, "pace", 0],
                 "absents": state.missing(a, out[1]) - state.missing(h, out[0]), "effectif": state.strength(h, day, out[0]) - state.strength(a, day, out[1]),
                 "arrivees": new(h) - new(a), "modele": state.predict(day, h, a, *out), "base": state.baseline()}
            f.update({f"pd{k}": form(h, k) - form(a, k) for k in (5, 10, 20)})
            for k in FACTORS[1:]:
                f[f"att_{k}"] = note[h, k, 0] - note[a, k, 0]
                f[f"def_{k}"] = note[h, k, 1] - note[a, k, 1]
            full = (day, h) in box and (day, a) in box
            rows.append({"season": g.season, "day": day, "margin": g.hp - g.ap, "liste": all((day, t) in official for t in (h, a)), "box": full, **{k: float(v) for k, v in f.items()}})
        first.setdefault(season, day)
        for g in group:
            h, a, gap = g.home, g.away, g.hp - g.ap
            edge = (elo[h] - elo[a]) + 100
            won = 1 if gap > 0 else 0
            move = 20 * (won - 1 / (1 + 10 ** (-edge / 400))) * (abs(gap) + 3) ** .8 / (7.5 + .006 * (edge if won else -edge))
            lieu[h, 1] += .05 * (max(-23, min(23, gap)) - edge / 28 - lieu[h, 1])
            lieu[a, 0] += .05 * (-max(-23, min(23, gap)) + edge / 28 - lieu[a, 0])
            elo[h] += move
            elo[a] -= move
            diffs[h].append(gap)
            diffs[a].append(-gap)
            place[h] = place[a] = tampa[h]
            us, them = box.get((day, h)), box.get((day, a))
            pair = (rates(us, them, g.hp), rates(them, us, g.ap)) if us and them else (None, None)
            if all(pair):
                used += 1
                moves = []
                for t, o, r in ((h, a, pair[0]), (a, h, pair[1])):
                    for k in FACTORS:
                        err = r[k] - mean[k] - note[t, k, 0] - note[o, k, 1]
                        moves += [((t, k, 0), RATE * err), ((o, k, 1), RATE * err)]
                    for k in r:
                        mean[k] += .002 * (r[k] - mean[k])
                pace = (pair[0]["pace"] + pair[1]["pace"]) / 2
                err = pace - mean["pace"] - note[h, "pace", 0] - note[a, "pace", 0]
                moves += [((t, "pace", 0), RATE * err) for t in (h, a)]
                for k, v in moves:
                    note[k] += v
            for t in (h, a):
                for p in sheets.get((day, t), {}):
                    count[p, t] += 1
        state.update(day, group, sheets)
    return rows, used


if __name__ == "__main__":
    rows, used = build(Path(sys.argv[1]), Path(sys.argv[2]))
    pickle.dump(rows, open(sys.argv[3], "wb"))
    print(len(rows), "matchs,", used, "avec statistiques d'équipe")
