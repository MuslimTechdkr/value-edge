"""Analyses NHL du jour, enregistrées avant chaque match dans le dépôt privé.

Calendrier, cotes et blessés : SportsDataverse (CC BY 4.0), d'après ESPN. Résultats et xG : MoneyPuck.
Blessés et cotes sont montrés à côté de l'analyse ; le modèle validé ne les utilise pas.
Un complément à l'essai (`nhl_extra.py`) corrige sa chance avec les absents et les gardiens annoncés, sans jamais la remplacer.
"""
import copy
from datetime import date, datetime, timedelta, timezone
import hashlib
from pathlib import Path
import os
import sys
from zoneinfo import ZoneInfo

from nba_data import NbaError
from nba_players import fetch
import nhl_data
import nhl_extra
import nhl_model as m
from private_store import NHL_EXAM, NHL_LIVE, PrivateStore, StorageError, nhl_path

EAST = ZoneInfo("America/New_York")  # le jour de match NHL est le jour américain
CURRENT, FIRST = nhl_data.CURRENT, 2018
MARGIN = timedelta(minutes=5)
EVERY = timedelta(hours=3)
HOURS = range(9, 24)
LOCKED = ("day", "start", "home", "away", "p", "ref", "computed", "book")
TEAMS = {  # identifiant ESPN -> code, nom court
    "25": ("ANA", "Anaheim"), "1": ("BOS", "Boston"), "2": ("BUF", "Buffalo"), "3": ("CGY", "Calgary"),
    "7": ("CAR", "Carolina"), "4": ("CHI", "Chicago"), "17": ("COL", "Colorado"), "29": ("CBJ", "Columbus"),
    "9": ("DAL", "Dallas"), "5": ("DET", "Detroit"), "6": ("EDM", "Edmonton"), "26": ("FLA", "Florida"),
    "8": ("LAK", "Los Angeles"), "30": ("MIN", "Minnesota"), "10": ("MTL", "Montréal"), "27": ("NSH", "Nashville"),
    "11": ("NJD", "New Jersey"), "12": ("NYI", "NY Islanders"), "13": ("NYR", "NY Rangers"), "14": ("OTT", "Ottawa"),
    "15": ("PHI", "Philadelphie"), "16": ("PIT", "Pittsburgh"), "18": ("SJS", "San Jose"), "124292": ("SEA", "Seattle"),
    "19": ("STL", "St. Louis"), "20": ("TBL", "Tampa Bay"), "21": ("TOR", "Toronto"), "129764": ("UTA", "Utah"),
    "22": ("VAN", "Vancouver"), "37": ("VGK", "Vegas"), "23": ("WSH", "Washington"), "28": ("WPG", "Winnipeg")}
NAMES = dict(TEAMS.values())
STATUS = {"Injured Reserve": "blessé", "Out": "forfait", "Day-To-Day": "incertain", "Suspension": "suspendu"}
SOURCES = {"odds": "espn_nhl_event_odds/event_odds_2027.parquet", "injuries": "espn_nhl_injuries/injuries_2027.parquet"}


class NhlLiveError(Exception):
    """Message fixe et publiable."""


def need(ok, message):
    if not ok:
        raise NhlLiveError(message)


def model_sha():
    return hashlib.sha256(Path(m.__file__).read_bytes()).hexdigest()


def due(ledger, at):
    return at.hour in HOURS and (not ledger or at - datetime.fromisoformat(ledger["updated"]) >= EVERY)


def utc(value):
    d = value if isinstance(value, datetime) else datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    return d.replace(tzinfo=timezone.utc) if d.tzinfo is None else d.astimezone(timezone.utc)


def book(home, away):
    """Chance selon le bookmaker, une fois sa marge retirée."""
    try:
        raw = [100 / (100 + x) if x > 0 else -x / (100 - x) for x in (float(home), float(away)) if abs(x) >= 100]
    except (TypeError, ValueError):
        return None
    return round(raw[0] / sum(raw), 4) if len(raw) == 2 else None


def schedule(table):
    """Un match par identifiant ; le relevé le plus récent donne l'horaire et la cote."""
    games = {}
    for r in sorted(table, key=lambda r: str(r["as_of_date"])):
        home, away = TEAMS.get(str(r["home_team_id"])), TEAMS.get(str(r["away_team_id"]))
        if r["status_state"] != "pre" or not home or not away or home == away:
            continue
        start = utc(r["event_date"])
        games[str(r["event_id"])] = {"day": start.astimezone(EAST).date().isoformat(), "start": start.isoformat(),
                                     "home": home[0], "away": away[0],
                                     "book": book(r["home_moneyline_close"], r["away_moneyline_close"])}
    return games


def absences(table, today):
    """Liste de blessés la plus récente, deux jours d'âge au maximum."""
    days = [str(r["as_of_date"])[:10] for r in table if str(r["as_of_date"])[:10] <= today.isoformat()]
    if not days or max(days) < (today - timedelta(days=2)).isoformat():
        return {}
    out = {}
    for r in table:
        team = TEAMS.get(str(r["team_id"]))
        if str(r["as_of_date"])[:10] == max(days) and team and r["status"] in STATUS:
            out.setdefault(team[0], []).append([r["athlete_display_name"], r["athlete_position"], STATUS[r["status"]]])
    return {k: sorted(v) for k, v in out.items()}


def late(ledger, games, today):
    """Vrai si la nuit passée n'a encore aucun résultat, alors que des matchs étaient prévus."""
    known = {g.day.isoformat() for g in games}
    recent = {e["day"] for e in ledger["games"].values() if (today - timedelta(days=3)).isoformat() <= e["day"] < today.isoformat()}
    return bool(recent - known)


def settle(ledger, games, at):
    final = {(g.day.isoformat(), g.home, g.away): g for g in games}
    for e in ledger["games"].values():
        if utc(e["start"]) <= at and e["state"] == "avant":
            e["state"] = "fige"
        if e["state"] == "fige":
            g = final.get((e["day"], e["home"], e["away"]))
            if g:
                e.update(state="termine", score=[g.hg, g.ag])
            elif at - utc(e["start"]) > timedelta(days=5):
                e["state"] = "reporte"


def forecast(ledger, games, coming, out, at):
    today = at.astimezone(EAST).date()
    for ident, e in list(ledger["games"].items()):
        if e["state"] == "avant" and utc(e["start"]) > at + MARGIN and ident not in coming:
            del ledger["games"][ident]
    if late(ledger, games, today):
        return
    state = m.walk([g for g in games if g.day < today])[0]
    state.prepare(CURRENT, today)
    for ident, g in coming.items():
        old = ledger["games"].get(ident)
        if g["day"] != today.isoformat() or utc(g["start"]) <= at + MARGIN or (old and old["state"] != "avant"):
            continue
        ledger["games"][ident] = {
            **g, "state": "avant", "score": None, "p": round(state.predict(today, g["home"], g["away"]), 4),
            "ref": round(state.baseline(), 4), "computed": at.isoformat(),
            "absent": [out.get(g[k], []) for k in ("home", "away")]}


def check_locked(before, after, at):
    for ident, e in before.items():
        if utc(e["start"]) <= at:
            new = after.get(ident)
            need(new is not None and all(new[k] == e[k] for k in LOCKED) and new.get("plus") == e.get("plus")
                 and (e["score"] is None or new["score"] == e["score"]), "Analyse figée modifiée.")
    for e in after.values():
        need(utc(e["computed"]) < utc(e["start"]), "Analyse calculée trop tard.")


def run(store, at, get=fetch, results=nhl_data.run_current, extra=None):
    exam, _ = store.read_nhl(NHL_EXAM)
    need(isinstance(exam, dict) and exam["passed"] is True and exam["model_sha256"] == model_sha(),
         "Examen NHL absent ou modèle différent.")
    ledger, sha = store.read_nhl(NHL_LIVE)
    ledger = ledger or {"schema": 1, "games": {}}
    before = copy.deepcopy(ledger["games"])
    results(store, at)
    games = []
    for season in range(FIRST, CURRENT + 1):
        games += m.games(season, store.read_nhl(nhl_path(season))[0])
    settle(ledger, games, at)
    tables = {k: get(v) for k, v in SOURCES.items()}
    forecast(ledger, games, schedule(tables["odds"]), absences(tables["injuries"], at.astimezone(EAST).date()), at)
    note = ""
    if extra:
        try:
            note = extra(store, ledger, at, at.astimezone(EAST).date(), get)
        except Exception:
            for e in ledger["games"].values():
                if e["computed"] == at.isoformat():
                    e.pop("plus", None)
            note = "Complément NHL à l'essai non calculé."
    check_locked(before, ledger["games"], at)
    ledger.update(updated=at.isoformat(), exam={k: exam[k] for k in ("n", "hits", "ref_hits")},
                  results_until=max(g.day for g in games).isoformat())
    store.write_nhl(NHL_LIVE, ledger, sha)
    return note


def main(args):
    key = os.environ.pop("PUCKAPI_KEY", "").strip()
    try:
        store = PrivateStore(os.environ.pop("VALUE_EDGE_DATA_TOKEN", "").strip())
        at = datetime.now(timezone.utc).replace(microsecond=0)
        if args == ["verifier"]:
            answer = due(store.read_nhl(NHL_LIVE)[0], at)
            with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as f:
                print(f"due={str(answer).lower()}", file=f)
            print("Relevé NHL utile." if answer else "Rien à relever pour la NHL.")
            return 0
        note = run(store, at, extra=lambda *a: nhl_extra.add(*a, key, at.hour))
        print("Analyses NHL privées enregistrées. " + note)
        return 0
    except (NhlLiveError, NbaError, nhl_data.NhlError, StorageError) as exc:
        print("Analyses NHL non mises à jour. " + str(exc))
        return 1
    except Exception:
        print("Analyses NHL non mises à jour. Aucun détail privé affiché.")
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
