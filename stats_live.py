"""Fautes, tirs et cartons attendus pour les matchs à venir, figés avant le coup d'envoi puis comparés au réel. Dépôt privé. À l'essai."""
from datetime import datetime, timedelta, timezone
import hashlib
import os
from pathlib import Path
import sys

import odds_live
from private_store import PREDICTIONS_PATH, PrivateStore, STATS_LIVE, StorageError, stats_path, uk_current_path, uk_path
from season_store import season_path
import stats_model as m

CURRENT = "2026-27"
MARGIN = timedelta(minutes=5)


def sha():
    return hashlib.sha256(Path(m.__file__).read_bytes()).hexdigest()


def need(ok):
    if not ok:
        raise ValueError


def moment(value):
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def clubs(data, now):
    """Nom football-data.org -> nom football-data.co.uk."""
    names = odds_live.link([(moment(r["kickoff"]).date(), *r["teams"], tuple(r["score"])) for r in data["results"]], now)
    return {name: names[ident] for ident, name in data["teams"].items() if ident in names}


def merged(past, live):
    """Base de départ, complétée par les relevés du mardi et du vendredi."""
    rows = {tuple(r.split("|")[i] for i in (0, 2, 3)): r for r in [*past, *live]}
    return [m.read(r) for r in rows.values()]


def league(store, code, entries, games, at):
    """Met à jour les matchs d'un championnat."""
    live = store.read(uk_current_path(code))
    odds = odds_live.rows_of(code, store.read(uk_path(code)), live, at)
    names = clubs(store.read(season_path(code, CURRENT)), [r for r in odds if r.season == CURRENT])
    rows = merged(store.read(stats_path(code))["rows"], live.get("stats", []))
    played = {(r.home, r.away): r for r in rows if r.day.year >= 2026 and r.day.isoformat() >= "2026-07-01"}
    asked = {}
    for e in entries:
        if e["state"] == "avant" and moment(e["kickoff"]) > at + MARGIN and e["home"] in names and e["away"] in names:
            asked[moment(e["kickoff"]).date(), names[e["home"]], names[e["away"]]] = e
    found = m.forecast(rows, asked)
    coming = {e["id"] for e in entries if e["state"] == "avant"}
    for ident, g in list(games.items()):
        if g["code"] == code and g["real"] is None and moment(g["kickoff"]) > at + MARGIN and ident not in coming:
            del games[ident]
    for key, e in asked.items():
        games[e["id"]] = {"code": code, "kickoff": e["kickoff"], "home": e["home"], "away": e["away"], "names": list(key[1:]),
                          "mean": found[key], "computed": at.isoformat(), "real": None}
    for g in games.values():
        r = played.get(tuple(g["names"]))
        if g["code"] == code and g["real"] is None and r and abs((r.day - moment(g["kickoff"]).date()).days) <= 1:
            g["real"] = {k: sum(v) for k, v in r.values.items()}


def check(before, after, at):
    for ident, old in before.items():
        if moment(old["kickoff"]) <= at:
            new = after.get(ident)
            need(new and all(new[k] == old[k] for k in ("mean", "computed", "kickoff")) and old["real"] in (None, new["real"]))
    need(all(moment(g["computed"]) < moment(g["kickoff"]) for g in after.values()))


def coming(book, at):
    """Jour -> matchs à venir, par heure."""
    days = {}
    for ident, g in sorted((book or {}).get("games", {}).items(), key=lambda x: (x[1]["kickoff"], x[0])):
        if moment(g["kickoff"]) > at:
            days.setdefault(moment(g["kickoff"]).date().isoformat(), []).append(g)
    return days


def record(book):
    """(bons, total) des avis nets sur la ligne principale de chaque statistique."""
    out = {}
    for name, x in m.STATS.items():
        done = [(m.over(name, g["mean"][name], x.main), g["real"][name] > x.main) for g in (book or {}).get("games", {}).values() if g["real"]]
        clear = [(p > .5) == yes for p, yes in done if round(100 * max(p, 1 - p)) >= 65]
        out[name] = (sum(clear), len(clear))
    return out


class LiveStore(PrivateStore):
    def read(self, path):
        return self._read(path)[0]

    def book(self):
        return self._read(STATS_LIVE)

    def write(self, value, sha_):
        self._write(STATS_LIVE, value, sha_, "Fautes, tirs et cartons avant match")


def run(store, at):
    """Rend les championnats en défaut ; un défaut garde les lignes déjà enregistrées."""
    book, old = store.book()
    book = book or {"schema": 1, "model_sha256": sha(), "games": {}}
    need(book["model_sha256"] == sha())
    before, games, trouble = book["games"], {k: dict(v) for k, v in book["games"].items()}, []
    entries = store.read(PREDICTIONS_PATH)["matches"].values()
    for code in m.LEAGUES:
        kept = {k: dict(v) for k, v in games.items()}
        try:
            league(store, code, [e for e in entries if e["code"] == code], games, at)
        except (odds_live.NotReady, KeyError, TypeError, ValueError):
            games = kept
            trouble.append(code)
    check(before, games, at)
    if games != before or old is None:
        store.write({**book, "games": games, "updated": at.isoformat()}, old)
    return trouble


def main():
    try:
        trouble = run(LiveStore(os.environ.pop("VALUE_EDGE_DATA_TOKEN", "").strip()), datetime.now(timezone.utc).replace(microsecond=0))
        print("Fautes, tirs et cartons enregistrés." + (" En défaut : " + ", ".join(trouble) if trouble else ""))
        return 1 if trouble else 0
    except StorageError as exc:
        print("Fautes, tirs et cartons non mis à jour. " + str(exc))
    except Exception:
        print("Fautes, tirs et cartons non mis à jour. Aucun détail privé affiché.")
    return 1


if __name__ == "__main__":
    sys.exit(main())
