"""Joueurs, blessés et cotes NBA vers le dépôt privé. Aucun calcul de performance, rien sur le site.

Source : SportsDataverse (hoopR-nba-data), licence CC BY 4.0, d'après ESPN.
Les blessés sont un relevé quotidien daté : on sait ce qui était connu avant chaque match.
"""
from datetime import date, datetime, timezone
import io
import json
import os
import sys
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from nba_data import CURRENT, NbaError
from private_store import NBA_INJURIES, NBA_ODDS, PrivateStore, StorageError, nba_path, nba_players_path

SOURCE = "SportsDataverse, CC BY 4.0, d'après ESPN"
BASE = "https://github.com/sportsdataverse/sportsdataverse-data/releases/download/"
SEASONS = tuple(range(2019, 2027))  # année de début ; les fichiers source portent l'année de fin
STATUS = {"Out": "O", "Day-To-Day": "D", "Suspension": "S"}
BOX = ["game_date", "team_display_name", "team_id", "athlete_id", "minutes", "points", "rebounds", "assists", "steals",
       "blocks", "field_goals_attempted", "field_goals_made", "free_throws_attempted", "free_throws_made", "turnovers"]


def fetch(name):
    """Téléchargement public, sans aucun identifiant."""
    try:
        with urlopen(Request(BASE + name, headers={"User-Agent": "Value-Edge"}), timeout=60) as r:
            raw = r.read(30_000_001)
    except (HTTPError, URLError, TimeoutError, OSError):
        raise NbaError("Source des joueurs indisponible.") from None
    if len(raw) > 30_000_000:
        raise NbaError("Fichier source trop grand.")
    import pyarrow.parquet as pq
    return pq.read_table(io.BytesIO(raw)).to_pylist()


def number(x):
    return 0. if x is None or x != x else float(x)


def value(r):
    """Apport d'un joueur dans un match, à partir de sa feuille de statistiques."""
    n = {k: number(r[k]) for k in BOX[5:]}
    return (n["points"] + .7 * (n["rebounds"] + n["assists"]) + n["steals"] + n["blocks"] - n["turnovers"]
            - .7 * (n["field_goals_attempted"] - n["field_goals_made"])
            - .4 * (n["free_throws_attempted"] - n["free_throws_made"]))


def day_of(x):
    return x.date() if isinstance(x, datetime) else x if isinstance(x, date) else date.fromisoformat(str(x)[:10])


def players(season, table, names):
    """Une ligne par équipe et par match : jour|équipe|joueur:minutes:apport,..."""
    sheets, espn = {}, {}
    for r in table:
        team = names.get(r["team_display_name"])
        if team is None:
            continue  # match des étoiles
        espn[str(r["team_id"])] = team
        minutes = number(r["minutes"])
        sheet = sheets.setdefault((day_of(r["game_date"]).isoformat(), team), {})
        if minutes > 0:
            sheet[int(r["athlete_id"])] = f"{int(r['athlete_id'])}:{minutes:g}:{value(r):.1f}"
    rows = [f"{day}|{team}|" + ",".join(s[k] for k in sorted(s)) for (day, team), s in sorted(sheets.items()) if s]
    if len(set(espn.values())) != 30 or not rows:
        raise NbaError("Équipes incomplètes dans les feuilles de match.")
    return {"source": SOURCE, "season": season, "columns": "jour|equipe|joueur:minutes:apport", "teams": espn, "rows": rows}


def injuries(table, names):
    rows = set()
    for r in table:
        team, status = names.get(r["team_display_name"]), STATUS.get(r["status"])
        if team is None or status is None:
            raise NbaError("Statut ou équipe inconnus dans les blessés.")
        rows.add(f"{day_of(r['as_of_date'])}|{team}|{int(r['athlete_id'])}|{status}")
    if not rows:
        raise NbaError("Liste des blessés vide.")
    return {"source": SOURCE, "columns": "releve_du|equipe|joueur|statut", "rows": sorted(rows)}


def odds(table, espn):
    """Cotes d'un bookmaker relevées avant match, pour comparer ; jamais utilisées par le modèle."""
    rows = set()
    for r in table:
        home, away = espn.get(str(r["home_team_id"])), espn.get(str(r["away_team_id"]))
        prices = (r["home_moneyline_close"], r["away_moneyline_close"])
        if r["status_state"] != "pre" or not home or not away or any(p is None or p != p or abs(p) < 100 for p in prices):
            continue
        start = r["event_date"]
        rows.add(f"{day_of(r['as_of_date'])}|{start.isoformat()}|{home}|{away}|{int(prices[0])}|{int(prices[1])}")
    return {"source": SOURCE, "columns": "releve_du|debut|domicile|exterieur|cote_dom|cote_ext", "rows": sorted(rows)}


def merged(path, new, old):
    """Ajoute le relevé du jour aux anciens. La dernière version d'un même relevé gagne ; un relevé perdu par la source reste.

    Blessés : la liste entière d'un jour est remplacée, donc un joueur retiré disparaît. Cotes : match par match, car la source
    ne donne plus la cote d'un match commencé.
    """
    key = (lambda r: r.split("|")[0]) if path == NBA_INJURIES else (lambda r: tuple(r.split("|")[:4]))
    fresh = {key(r) for r in new}
    return sorted([*new, *(r for r in old if key(r) not in fresh)])


def run(store, get=fetch):
    done = {}
    for season in SEASONS:
        path = nba_players_path(season)
        old, sha = store.read_nba(path)
        if old is not None and season != CURRENT:
            continue  # saison passée : jamais réécrite
        games, _ = store.read_nba(nba_path(season))
        if games is None:
            raise NbaError("Saison NBA absente du dépôt privé.")
        names = {name: ident for ident, name in games["teams"].items()}
        data = players(season, get(f"espn_nba_player_boxscores/player_box_{season + 1}.parquet"), names)
        played = {(p[1], t) for p in (r.split("|") for r in games["rows"]) for t in (p[2], p[3])}
        have = {tuple(r.split("|")[:2]) for r in data["rows"]}
        done[season] = len(played & have) / len(played)
        # Reports du Covid : l'autre source garde parfois la date d'origine du match.
        # Saison en cours : les feuilles de la nuit peuvent arriver un peu après les scores.
        if done[season] < (.95 if season <= 2022 or season == CURRENT else .98):
            raise NbaError("Trop de feuilles de match manquantes.")
        if old is None or data != old:
            store.write_nba(path, data, sha)
    for path, name, make in ((NBA_INJURIES, f"espn_nba_injuries/injuries_{CURRENT + 1}.parquet", lambda t: injuries(t, names)),
                             (NBA_ODDS, f"espn_nba_event_odds/event_odds_{CURRENT + 1}.parquet", lambda t: odds(t, data["teams"]))):
        new = make(get(name))
        old, sha = store.read_nba(path)
        new["rows"] = merged(path, new["rows"], (old or {}).get("rows", []))
        if new != old:
            store.write_nba(path, new, sha)
    return done


def main():
    try:
        run(PrivateStore(os.environ.pop("VALUE_EDGE_DATA_TOKEN", "").strip()))
        print("Joueurs, blessés et cotes NBA enregistrés dans le dépôt privé.")
        return 0
    except (NbaError, StorageError) as exc:
        print("Relevé des joueurs impossible. " + str(exc))
        return 1
    except Exception:
        print("Relevé des joueurs impossible. Aucun détail privé affiché.")
        return 1


if __name__ == "__main__":
    sys.exit(main())
