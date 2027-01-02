"""Données du complément NHL à l'essai : feuilles de match, blessés et gardiens annoncés, puis chance corrigée.

Feuilles et blessés : SportsDataverse (CC BY 4.0). Gardiens passés : MoneyPuck. Gardiens du soir : PuckAPI, clé privée.
Une panne ici ne touche jamais l'analyse principale.
"""
from datetime import datetime, timedelta
import hashlib
import json
from pathlib import Path
from urllib.request import Request, urlopen

import nhl_data
import nhl_squad
from private_store import nhl_goalies_path, nhl_path

URL = "https://mcp.puckapi.com/v1/get_starting_goalies"
BOXES = tuple(f"nhl_skater_boxscores/skater_box_{y}.parquet" for y in (2025, 2026, 2027))
TOLD = {"confirmed": "confirmé", "expected": "attendu", "likely": "probable"}
OUT = {"blessé", "forfait", "suspendu"}
FROM = 15  # premier relevé des gardiens à 15 h de Dakar : trois appels par jour au plus, dans l'offre gratuite
OLD = {"S.J": "SJS", "T.B": "TBL", "L.A": "LAK", "N.J": "NJD", "ARI": "UTA"}


def team(code):
    return OLD.get(code, code)


def sha():
    return hashlib.sha256(Path(nhl_squad.__file__).read_bytes()).hexdigest()


def number(x):
    return 0. if x is None or x != x else float(x)


def worth(r):
    """Apport d'un joueur dans un match."""
    return (.75 * number(r["goals"]) + .6 * number(r["assists"]) + .075 * number(r["shots_on_goal"])
            + .05 * (number(r["blocked_shots"]) - number(r["giveaways"]) + number(r["takeaways"])))


def squads(tables, today):
    sheets = {}
    for table in tables:
        for r in table:
            day = str(r["game_date"])[:10]
            if day < today.isoformat() and r["toi"] and r["toi"] not in ("0:00", "00:00"):
                sheets.setdefault((day, str(r["game_id"]), team(r["team_abbrev"])), []).append(
                    (int(r["player_id"]), r["player_name"], r["position"], worth(r)))
    if not sheets or max(sheets)[0] < (today - timedelta(days=5)).isoformat():
        raise ValueError  # feuilles trop anciennes
    out = nhl_squad.Squads()
    for (_, _, code), sheet in sorted(sheets.items()):
        out.add(code, sheet)
    return out


def nets(store, seasons, today):
    out = nhl_squad.Nets()
    for season in seasons:
        rows, _ = store.read_nhl(nhl_path(season))
        found, _ = store.read_nhl(nhl_goalies_path(season))
        days = {p[0]: p[1] for p in (r.split("|") for r in rows["rows"])}
        games = {}
        for r in (found or {"rows": []})["rows"]:
            ident, code, goalie, seconds, expected, goals = r.split("|")
            if ident in days and days[ident] < today.isoformat():
                games.setdefault((days[ident], ident, team(code)), []).append((goalie, float(seconds), float(expected), float(goals)))
        for (_, _, code), found in sorted(games.items()):
            out.add(code, found)
    return out


def refresh(store, at, get=nhl_data.download):
    """Gardiens de la saison, relus une fois par semaine."""
    path = nhl_goalies_path(nhl_data.CURRENT)
    old, mark = store.read_nhl(path)
    read = (old or {}).get("read_at")
    if read and at - datetime.fromisoformat(read) < timedelta(days=7):
        return
    with get(nhl_data.GOALIES_URL.format(nhl_data.CURRENT)) as raw:
        rows = nhl_data.goalies(nhl_data.unzip(raw), nhl_data.CURRENT)
    if old and len(rows) < len(old["rows"]):
        raise nhl_data.NhlError("Gardiens précédents absents, ancien relevé conservé.")
    store.write_nhl(path, {"source": nhl_data.SOURCE, "season": nhl_data.CURRENT, "read_at": at.isoformat(),
                           "columns": "match|equipe|gardien|temps|xg_contre|buts_contre", "rows": rows}, mark)


def ask(key, day):
    """Gardiens annoncés pour un jour américain. La clé ne part que dans l'en-tête."""
    body = json.dumps({"date": day.isoformat(), "league": "nhl"}).encode()
    with urlopen(Request(URL, data=body, headers={"Content-Type": "application/json", "x-api-key": key, "User-Agent": "Value-Edge"}), timeout=30) as r:
        return json.loads(r.read(2_000_000))


def starters(answer):
    """(domicile, extérieur) -> deux gardiens [nom, statut, identifiant], ou None quand il n'est pas annoncé."""
    out = {}
    for g in (answer.get("data") or answer)["games"]:
        pair = []
        for side in ("home", "away"):
            x = g[side].get("goalie") or {}
            ok = x.get("status") in TOLD and isinstance(x.get("name"), str) and 0 < len(x["name"]) <= 60
            pair.append([x["name"], TOLD[x["status"]], str(x["player_id"]) if x.get("player_id") else None] if ok else None)
        out[(team(g["home"]["team"]), team(g["away"]["team"]))] = pair
    return out


def correct(games, today, squad, net, known):
    """Ajoute `plus` aux matchs du jour pas encore commencés."""
    for e in games:
        gaps = []
        for side, absent in zip(("home", "away"), e["absent"]):
            ids = {True: set(), False: set()}
            for name, position, state in absent:
                if position != "G":
                    ids[state in OUT] |= squad.find(e[side], name, position)
            gaps.append(squad.gap(e[side], ids[True], ids[False] - ids[True]))
        if None in gaps:
            continue
        pair = known.get((e["home"], e["away"]), [None, None])
        # Un gardien non annoncé ne corrige rien : on garde la moyenne de son équipe.
        goal = [(net.gap(e[side], x[2]) or 0.) if net and x and x[2] else 0. for side, x in zip(("home", "away"), pair)]
        p = nhl_squad.adjust(e["p"], gaps[0] - gaps[1], goal[0] - goal[1])
        e["plus"] = {"p": round(p, 4), "sans_gardien": round(nhl_squad.adjust(e["p"], gaps[0] - gaps[1]), 4),
                     "gardiens": [x and x[:2] for x in pair]}


def add(store, ledger, at, today, get, key, hour, download=nhl_data.download, call=ask):
    """Complète le registre et renvoie un état fixe, publiable."""
    mark = ledger.setdefault("essai", {"sha": sha(), "debut": at.isoformat()})
    if mark["sha"] != sha():
        return "Essai NHL arrêté : modèle différent."
    games = [e for e in ledger["games"].values() if e["state"] == "avant" and e["computed"] == at.isoformat()]
    if not games:
        return "Aucun match NHL à compléter."
    squad = squads([get(name) for name in BOXES], today)
    state, net, known = "Absents NHL pris en compte.", None, {}
    try:
        refresh(store, at, download)
    except Exception:
        state += " Gardiens passés non relus."
    try:
        net = nets(store, range(2018, nhl_data.CURRENT + 1), today)
        if key and hour >= FROM:
            known = starters(call(key, today))
            state += " Gardiens annoncés relevés."
    except Exception:
        state += " Gardiens annoncés non relevés."
    correct(games, today, squad, net, known)
    return state
