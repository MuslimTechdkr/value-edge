"""Deuxième examen NBA : saison 2025-26 avec les listes officielles de blessés connues avant le match. Règles : EXAMEN_NBA_2.md.

Lancé une seule fois, hors du site, sur des copies locales des données privées. Le rapport ne contient que des totaux.
Listes officielles de la NBA : SportsDataverse, CC BY 4.0.
"""
from collections import defaultdict
from datetime import date, datetime, timedelta
import hashlib
from itertools import groupby
import json
from pathlib import Path
import re
import sys
import unicodedata

import nba_exam as x
import nba_model as m

SEASON, FIRST, HOUR = 2025, 2019, 13  # liste imprimée à 13 h de New York au plus tard, 18 h à Dakar en hiver
# Part des titulaires réguliers réellement absents selon leur statut, saisons 2021-22 à 2024-25.
WEIGHTS = {"Out": .98, "Doubtful": .9, "Questionable": .42, "Probable": .08, "Available": .05}
SAME = {"Los Angeles Clippers": "LA Clippers", "LA Clippers": "Los Angeles Clippers"}


def key(name):
    """« Porter Jr., Michael » et « Michael Porter Jr. » donnent la même clé."""
    plain = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower()
    if "," in plain:
        last, first = plain.split(",", 1)
        plain = first + " " + last
    return " ".join(w for w in re.sub(r"[.'-]", "", plain).split() if w not in ("jr", "sr", "ii", "iii", "iv", "v"))


def players(table):
    out = defaultdict(set)
    for r in table:
        if r["athlete_id"] and r["athlete_display_name"]:
            out[key(r["athlete_display_name"])].add(str(int(r["athlete_id"])))
    return out


def lists(table, teams, names, hour=HOUR):
    """(jour, équipe) -> {joueur: statut}, d'après la dernière liste assez ancienne. Un nom ambigu est ignoré."""
    number = {name: ident for ident, name in teams.items()}
    seen = defaultdict(lambda: defaultdict(dict))
    for r in table:
        team = number.get(r["team"]) or number.get(SAME.get(r["team"]))
        day, at = r["game_date"], r["report_datetime"]
        if team and day and at and r["report_player_name"] and r["current_status"]:
            day = day.date() if isinstance(day, datetime) else day
            if at <= datetime(day.year, day.month, day.day) + timedelta(hours=hour):
                seen[day, team][at][r["report_player_name"]] = r["current_status"]
    out = {}
    for where, versions in seen.items():
        found = {}
        for name, status in versions[max(versions)].items():
            ids = names.get(key(name), ())
            if len(ids) == 1:
                found[next(iter(ids))] = status
        out[where] = found
    return out


def known(official, last, day, team):
    """Liste du match ; à défaut, celle du match précédent de l'équipe s'il date de deux jours au plus."""
    if (day, team) in official:
        return official[day, team]
    before = last.get(team)
    return official.get((before, team), {}) if before and (day - before).days <= 2 else {}


def replay(games, sheets, official, season):
    state, last, out, listed = m.State(), {}, [], 0
    for day, group in groupby(sorted(games, key=lambda g: (g.day, g.home, g.away)), key=lambda g: g.day):
        group = list(group)
        state.prepare(group[0].season, day)
        if group[0].season == season:
            for g in group:
                weights = [{p: WEIGHTS[s] for p, s in known(official, last, day, t).items()} for t in (g.home, g.away)]
                listed += sum((day, t) in official for t in (g.home, g.away))
                out.append((g, state.predict(day, g.home, g.away, *weights), state.baseline()))
        state.update(day, group, sheets)
        for g in group:
            last[g.home] = last[g.away] = day
    return out, listed


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def main(folder, report):
    import pyarrow.parquet as pq
    folder, report, here = Path(folder), Path(report), Path(__file__).parent
    x.require(not report.exists(), "Examen déjà consommé.")
    frozen = json.loads((here / "nba_exam2_inputs.json").read_text(encoding="utf-8"))
    x.require(all(sha(folder / name) == value for name, value in frozen.items()), "Données modifiées.")
    meta = {name: sha(here / name) for name in ("nba_model.py", "nba_exam.py", "nba_exam2.py", "nba_exam2_inputs.json", "EXAMEN_NBA_2.md")}
    report.write_text(json.dumps({"claimed": datetime.now().isoformat(), "sha256": meta}), encoding="utf-8")
    # Aucun calcul de performance avant cette marque.
    games, sheets = [], {}
    for season in range(FIRST, SEASON + 1):
        data = json.loads((folder / f"nba-{season}.json").read_text(encoding="utf-8"))
        games += x.games(season, data)
        sheets.update(x.sheets(json.loads((folder / f"pl-{season}.json").read_text(encoding="utf-8"))))
    names = players(pq.read_table(folder / f"box{SEASON + 1}.parquet", columns=["athlete_id", "athlete_display_name"]).to_pylist())
    official = lists(pq.read_table(folder / f"off{SEASON + 1}.parquet", columns=["report_datetime", "game_date", "team", "report_player_name", "current_status"]).to_pylist(),
                     data["teams"], names)
    rows, listed = replay(games, sheets, official, SEASON)
    x.require(len(rows) == x.COUNT["retro"], "Effectif d'examen incorrect.")
    result = {"sha256": meta, "coverage": listed / (2 * len(rows)), **x.judge(rows), "finished": datetime.now().isoformat()}
    report.write_text(json.dumps(result, indent=1), encoding="utf-8")
    return result


if __name__ == "__main__":
    print(json.dumps(main(*sys.argv[1:]), indent=1))
