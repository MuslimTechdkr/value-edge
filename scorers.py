"""Buteurs probables, à l'essai : un joueur du classement des buteurs marque-t-il dans le match ? Dépôt privé.

Part du joueur dans les buts de son équipe (classement de football-data.org, relevé une fois par jour), multipliée par les buts
attendus de l'équipe déjà calculés par P1. Réglé sur la Premier League 2020-21 à 2023-24, contrôlé sur 2024-25 et 2025-26.
Ni les blessés, ni les suspendus, ni les compositions ne sont connus. Figé avant le coup d'envoi.
"""
from datetime import datetime, timedelta, timezone
import math
import os
import sys

from collect import Client, FeedError
import odds_model
from private_store import PREDICTIONS_PATH, PrivateStore, SCORERS_PATH, StorageError
from season_store import CURRENT, season_path

CODES = ("PL", "FL1", "PD", "SA", "BL1", "PPL", "DED")
WEIGHT, USUAL, PLAYS = 10, .1, .85  # prudence, part d'un joueur ordinaire, temps de jeu habituel
FEWEST, SHOWN = 5, .35              # matchs joués au moins ; chance minimale pour proposer un nom
PAST = (74, 180)                    # noms proposés qui ont marqué, Premier League 2024-25 et 2025-26
EVERY, MARGIN = timedelta(hours=20), timedelta(minutes=5)


def moment(value):
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def table(payload):
    """Classement lisible : une ligne par joueur."""
    rows = []
    for r in payload.get("scorers") or []:
        played, goals = r.get("playedMatches"), r.get("goals")
        if type(goals) is int and goals > 0 and type(r["player"]["id"]) is int and type(r["team"]["id"]) is int:
            rows.append({"id": r["player"]["id"], "name": str(r["player"]["name"]), "team": "fd:" + str(r["team"]["id"]),
                         "goals": goals, "played": played if type(played) is int and played > 0 else None})
    if not rows:
        raise FeedError("Classement des buteurs vide")
    return rows


def chance(goals, played, average, expected):
    share = (goals + WEIGHT * USUAL) / (played * average + WEIGHT)
    return 1 - math.exp(-expected * share * PLAYS)


def teams(season):
    """Nom du club -> (identifiant, matchs joués, moyenne de buts prudente)."""
    out = {}
    for ident, name in season["teams"].items():
        goals = [r["score"][r["teams"].index(ident)] for r in season["results"] if ident in r["teams"]]
        out[name] = ident, len(goals), (sum(goals) + 7) / (len(goals) + 5)
    return out


def choose(e, ranking, clubs):
    """Joueurs des deux équipes au-dessus du seuil, le plus probable d'abord."""
    found = []
    for name, expected in zip((e["home"], e["away"]), e["goals"]):
        ident, matches, average = clubs[name]
        for r in ranking:
            if r["team"] == ident:
                played = min(r["played"] or matches, matches)
                p = chance(r["goals"], played, average, expected) if played >= FEWEST else 0
                if p >= SHOWN:
                    found.append({"id": r["id"], "name": r["name"], "team": name, "p": round(p, 4), "goals": r["goals"], "matches": matches,
                                  "scored": None})
    return sorted(found, key=lambda x: (-x["p"], x["id"]))


def settle(game, ranking, clubs, read):
    """Le joueur a marqué si son total a monté, quand ce match est le seul joué par son équipe entre les deux relevés."""
    for x in game["players"]:
        if x["scored"] is None and read > moment(game["kickoff"]) + timedelta(hours=3) and clubs[x["team"]][1] == x["matches"] + 1:
            now = next((r for r in ranking if r["id"] == x["id"]), None)
            if now:
                x["scored"] = now["goals"] > x["goals"]


def update(book, entries, seasons, at):
    games = book["games"]
    for code, league in book["leagues"].items():
        if at - moment(league["read"]) > timedelta(days=3):
            continue  # classement trop ancien
        clubs, read = teams(seasons(code)), moment(league["read"])
        for g in games.values():
            if g["code"] == code and moment(g["kickoff"]) <= at:
                settle(g, league["rows"], clubs, read)
        mine = [e for e in entries if e["code"] == code]
        waiting = {e["id"] for e in mine if e["state"] == "avant"}
        for ident in [k for k, g in games.items() if g["code"] == code and moment(g["kickoff"]) > at + MARGIN and k not in waiting]:
            del games[ident]
        for e in mine:
            if e["state"] != "avant" or moment(e["kickoff"]) <= at + MARGIN:
                continue
            players = choose(e, league["rows"], clubs) if e.get("model") == odds_model.NAME else []
            if players:
                games[e["id"]] = {"code": code, "kickoff": e["kickoff"], "home": e["home"], "away": e["away"], "players": players,
                                  "computed": at.isoformat()}
            else:
                games.pop(e["id"], None)


def check(before, after, at):
    """Dernière barrière : un nom proposé avant le match ne change plus, un résultat non plus."""
    for ident, old in before.items():
        if moment(old["kickoff"]) <= at:
            new = after.get(ident)
            same = new and new["computed"] == old["computed"] and [
                {k: v for k, v in x.items() if k != "scored"} for x in new["players"]] == [
                {k: v for k, v in x.items() if k != "scored"} for x in old["players"]]
            if not same or any(a["scored"] not in (None, b["scored"]) for a, b in zip(old["players"], new["players"])):
                raise ValueError("Buteur figé modifié")


def coming(book, at):
    """Jour -> [(match, joueur)], le plus probable d'abord."""
    days = {}
    for g in (book or {}).get("games", {}).values():
        if moment(g["kickoff"]) > at:
            days.setdefault(moment(g["kickoff"]).date().isoformat(), []).extend((g, x) for x in g["players"])
    return {d: sorted(days[d], key=lambda y: (-y[1]["p"], y[1]["id"])) for d in sorted(days)}


def record(book):
    done = [x["scored"] for g in (book or {}).get("games", {}).values() for x in g["players"] if x["scored"] is not None]
    return sum(done), len(done)


class ScorersStore(PrivateStore):
    def read(self, path):
        return self._read(path)[0]

    def book(self):
        return self._read(SCORERS_PATH)

    def write(self, value, sha):
        self._write(SCORERS_PATH, value, sha, "Buteurs probables")


def run(store, client, at):
    """Rend les championnats dont le classement n'a pas pu être relu."""
    book, sha = store.book()
    book = book or {"schema": 1, "leagues": {}, "games": {}}
    before = {k: {**g, "players": [dict(x) for x in g["players"]]} for k, g in book["games"].items()}
    trouble = []
    for code in CODES:
        old = book["leagues"].get(code)
        if old and at - moment(old["read"]) < EVERY:
            continue
        try:
            book["leagues"][code] = {"read": at.isoformat(), "rows": table(client.read(f"/{code}/scorers?limit=20"))}
        except (FeedError, KeyError, TypeError, AttributeError) as exc:
            trouble.append(code)
            if "(429)" in str(exc) or "(401)" in str(exc):
                break
    update(book, list(store.read(PREDICTIONS_PATH)["matches"].values()), lambda c: store.read(season_path(c, CURRENT)), at)
    check(before, book["games"], at)
    store.write({**book, "updated": at.isoformat()}, sha)
    return trouble


def main():
    key, token = (os.environ.pop(k, "").strip() for k in ("FOOTBALL_DATA_API_KEY", "VALUE_EDGE_DATA_TOKEN"))
    try:
        trouble = run(ScorersStore(token), Client(key), datetime.now(timezone.utc).replace(microsecond=0))
        print("Buteurs probables enregistrés." + (" Classement non relu : " + ", ".join(trouble) if trouble else ""))
        return 1 if trouble else 0
    except (FeedError, StorageError):
        print("Buteurs probables non mis à jour.")
    except Exception:
        print("Buteurs probables non mis à jour. Aucun détail privé affiché.")
    return 1


if __name__ == "__main__":
    sys.exit(main())
