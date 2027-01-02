"""Troisième examen NBA : saison 2018-19, jamais utilisée. Règles : EXAMEN_NBA_3.md. Lancé une seule fois, hors du site.

Feuilles de match et listes officielles : SportsDataverse, CC BY 4.0.
"""
from datetime import date, datetime
import json
from pathlib import Path
import sys

import nba_exam as x
import nba_exam2 as e
import nba_model as old
import nba_model2 as m
from nba_players import day_of, players

SEASONS = (2015, 2016, 2017, 2018)
FIRST, LAST, HOUR, COUNT = date(2018, 12, 18), date(2019, 6, 30), 14, 862
FILES = [f"box{s + 1}.parquet" for s in SEASONS] + ["off2019.parquet", "nba-2025.json"]
CODE = ("nba_model2.py", "nba_model.py", "nba_exam.py", "nba_exam2.py", "nba_exam3.py", "nba_players.py", "nba_exam3_inputs.json", "EXAMEN_NBA_3.md")


def games(season, table, names):
    """Un match par identifiant, vu de l'équipe à domicile."""
    out = {}
    for r in table:
        home, away = names.get(r["team_display_name"]), names.get(r["opponent_team_display_name"])
        if home and away and r["home_away"] == "home":
            out[r["game_id"]] = old.Game(season, day_of(r["game_date"]), home, away, int(r["team_score"]), int(r["opponent_team_score"]))
    return list(out.values())


def load(folder):
    import pyarrow.parquet as pq
    teams = json.loads((folder / "nba-2025.json").read_text(encoding="utf-8"))["teams"]
    names = {name: ident for ident, name in teams.items()}
    names.update({b: names[a] for a, b in e.SAME.items() if a in names})
    played, sheets, table = [], {}, None
    for season in SEASONS:
        table = pq.read_table(folder / f"box{season + 1}.parquet").to_pylist()
        played += games(season, table, names)
        sheets.update(x.sheets(players(season, table, names)))
    official = e.lists(pq.read_table(folder / "off2019.parquet").to_pylist(), teams, e.players(table), HOUR)
    return played, sheets, official


def asked(g):
    return FIRST <= g.day <= LAST


def main(folder, report):
    folder, report, here = Path(folder), Path(report), Path(__file__).parent
    x.require(not report.exists(), "Examen déjà consommé.")
    frozen = json.loads((here / "nba_exam3_inputs.json").read_text(encoding="utf-8"))
    x.require(set(frozen) == set(FILES) and all(e.sha(folder / name) == value for name, value in frozen.items()), "Données modifiées.")
    meta = {name: e.sha(here / name) for name in CODE}
    played, sheets, official = load(folder)
    x.require(sum(map(asked, played)) == COUNT, "Effectif d'examen incorrect.")
    report.write_text(json.dumps({"claimed": datetime.now().isoformat(), "sha256": meta}), encoding="utf-8")
    # Aucun calcul de performance avant cette marque.
    known = lambda day, team, last: {p: e.WEIGHTS[s] for p, s in e.known(official, {team: last} if last else {}, day, team).items()}
    rows = m.replay(played, sheets, known, asked)[1]
    before = [r for r in e.replay(played, sheets, official, SEASONS[-1])[0] if asked(r[0])]
    result = {"sha256": meta, "coverage": sum((g.day, t) in official for g, _, _ in rows for t in (g.home, g.away)) / (2 * len(rows)), **x.judge(rows),
              "previous_model": {k: v for k, v in x.judge(before).items() if k in ("hits", "log_loss", "gates")}, "finished": datetime.now().isoformat()}
    report.write_text(json.dumps(result, indent=1), encoding="utf-8")
    return result


if __name__ == "__main__":
    print(json.dumps(main(*sys.argv[1:]), indent=1))
