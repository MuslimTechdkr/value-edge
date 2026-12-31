"""Analyses 1/N/2 du modèle P0 figé, enregistrées avant chaque match dans le dépôt privé.

Règles : ligues ayant réussi l'examen final uniquement ; résultats des jours précédents
uniquement ; mise à jour possible jusqu'au coup d'envoi, puis plus aucune modification.
Une analyse manquée n'est jamais ajoutée après coup.
"""
import copy
from datetime import date, datetime, timedelta, timezone
from itertools import groupby
import hashlib
import json
import os
from pathlib import Path
import sys

import final_exam as f
import model3b as b
from private_store import LATEST_PATH, PREDICTIONS_PATH, StorageError
from season_store import CURRENT, season_path

SEASON_START, SEASON_END = date(2026, 7, 1), date(2027, 7, 1)
MARGIN = timedelta(minutes=5)  # aucune écriture à l'approche du coup d'envoi
SEASON_FILES = {c: season_path(c, CURRENT) for c in f.COUNTS}
READS = f.READ_PATHS | set(SEASON_FILES.values()) | {LATEST_PATH, PREDICTIONS_PATH}
LOCKED = ("day", "kickoff", "home", "away", "probs", "ref", "goals", "computed", "results_until")


class PredictionError(Exception):
    """Message fixe et publiable, jamais de contenu de données."""


def need(ok, message):
    if not ok:
        raise PredictionError(message)


class PredictionStore(f.ExamStore):
    def read(self, path):
        need(path in READS, "Lecture interdite.")
        return super().read(path) if path in f.READ_PATHS else self._extra(path)

    def _extra(self, path):
        return f.PrivateStore._read(self, path)

    def create(self, *args):
        raise PredictionError("Écriture interdite.")

    def write_ledger(self, value, sha):
        self._write(PREDICTIONS_PATH, value, sha, "Enregistrer les analyses avant match")


def instant(value):
    d = datetime.fromisoformat(value.replace("Z", "+00:00"))
    need(d.tzinfo is not None, "Heure sans fuseau.")
    return d.astimezone(timezone.utc)


def passed_leagues(report):
    """Seul le rapport officiel de l'examen, pour ce modèle exact, ouvre une ligue."""
    need(isinstance(report, dict) and report.get("model") == "P0"
         and report.get("model_sha256") == f.MODEL_SHA, "Rapport d'examen absent ou différent.")
    return [c for c in f.COUNTS if report["leagues"][c]["passed"] is True]


def club_ids(code, data, manifest, registry):
    known = b.source_names(registry, code)
    before = {t["fd_id"]: t["club_id"] for t in manifest["leagues"][code]["teams"]}
    result = {}
    for ident, name in data["teams"].items():
        club = known.get(name)
        need(club is not None and before.get(ident, club) == club, "Club non reconnu.")
        result[ident] = club
    need(len(result) == len(set(result.values())) == f.TEAMS[code], "Clubs incomplets ou en double.")
    return result


def played(data, clubs, at):
    rows, seen = [], set()
    for r in data["results"]:
        kick = instant(r["kickoff"])
        pair = tuple(r["teams"])
        need(SEASON_START <= kick.date() < SEASON_END and kick < at and pair not in seen,
             "Résultat hors saison ou en double.")
        seen.add(pair)
        rows.append(b.Match(CURRENT, kick.date(), clubs[pair[0]], clubs[pair[1]], *r["score"]))
    return rows


def state_after(rows):
    """Même parcours que l'examen : toute une journée est prédite avant sa mise à jour."""
    state = b.State()
    for day, group in groupby(sorted(rows, key=lambda m: (m.day, m.home, m.away)), key=lambda m: m.day):
        ms = list(group)
        need(len({m.season for m in ms}) == 1, "Saisons concurrentes.")
        state.prepare_day(ms[0].season, day, {k for m in ms for k in (m.home, m.away)})
        state.update_day(ms, [state.elo_probs(m) for m in ms])
    return state


def analyse(state, day, pairs):
    """Analyses d'un jour, sans modifier l'état reçu."""
    state = copy.deepcopy(state)
    state.prepare_day(CURRENT, day, {k for p in pairs for k in p})
    out = {}
    for home, away in pairs:
        m = b.Match(CURRENT, day, home, away, 0, 0)  # score fictif, jamais lu par rates()
        rates = state.rates(m)
        out[home, away] = {"probs": [round(x, 4) for x in b.score_probs(*rates)],
                           "ref": [round(x, 4) for x in state.baseline()],
                           "goals": [round(x, 2) for x in rates],
                           "promoted": [home in state.promoted, away in state.promoted]}
    return out


def fixtures(entry, code, at):
    """Matchs à horaire confirmé, encore modifiables."""
    found = {}
    for m in entry["matches"]:
        if m["code"] == code and m["status"] == "Programmé" and m["time"]:
            kick = instant(f"{m['day']}T{m['time']}:00+00:00")  # Dakar = UTC
            if kick > at + MARGIN and all(t.get("id") and t.get("name") for t in m["teams"]):
                found[m["id"]] = (kick, m)
    return found


def update_matches(matches, code, entry, data, rows, clubs, at):
    """Applique les règles d'enregistrement ; `matches` est modifié sur place."""
    mine = {k: e for k, e in matches.items() if e["code"] == code}
    results = {r["id"]: r for r in data["results"]}
    for e in mine.values():
        r = results.get(e["id"])
        if instant(e["kickoff"]) <= at and e["state"] == "avant":
            e["state"] = "fige"
        if e["state"] == "fige" and r:
            if instant(r["kickoff"]).date().isoformat() == e["day"]:
                e.update(state="termine", result=list(r["score"]))
            else:
                e["state"] = "reporte"
    if entry.get("stale") or entry.get("state") != "Calendrier reçu":
        return  # calendrier ancien : les analyses existantes restent, rien de nouveau
    todo = fixtures(entry, code, at)
    for key, e in mine.items():
        if e["state"] == "avant" and instant(e["kickoff"]) > at + MARGIN and e["id"] not in todo:
            del matches[key]  # match déprogrammé avant d'avoir commencé
    today = at.date()
    full = state_after(rows)
    morning = state_after([m for m in rows if m.day < today])
    for day, group in groupby(sorted(todo.values(), key=lambda x: (x[0], x[1]["id"])), key=lambda x: x[0].date()):
        group = list(group)
        pairs = [tuple(clubs[t["id"]] for t in m["teams"]) for _, m in group]
        source = morning if day == today else full
        used = [m.day for m in rows if m.day < day]
        found = analyse(source, day, pairs)
        for (kick, m), pair in zip(group, pairs):
            old = matches.get(m["id"])
            if old and old["state"] != "avant":
                if old["day"] == day.isoformat() or old["state"] == "termine":
                    continue  # coup d'envoi déjà passé une fois : ne plus toucher
                old["state"] = "reporte"
                matches[f"{m['id']}@{old['day']}"] = old
                old = None
            value = found[pair]
            stamp = at.isoformat()
            matches[m["id"]] = {
                "id": m["id"], "code": code, "day": day.isoformat(), "kickoff": kick.isoformat(),
                "home": m["teams"][0]["name"], "away": m["teams"][1]["name"], **value,
                "first": old["first"] if old else stamp, "computed": stamp,
                "results_until": max(used).isoformat() if used else None,
                "state": "avant", "result": None}


def check_locked(before, after, at):
    """Dernière barrière avant écriture : une analyse figée ne change jamais."""
    kept = {(e["id"], e["day"]): e for e in after.values()}
    for e in before.values():
        if instant(e["kickoff"]) <= at:
            new = kept.get((e["id"], e["day"]))
            need(new is not None and all(new[k] == e[k] for k in LOCKED)
                 and (e["result"] is None or new["result"] == e["result"]),
                 "Analyse figée modifiée : écriture refusée.")
    for e in after.values():
        need(instant(e["computed"]) < instant(e["kickoff"]), "Analyse calculée trop tard.")


def exam_summary(report, history, finals):
    out = {}
    for code in f.COUNTS:
        rows = f.replay(history[code], finals[code])
        hits = {k: sum(max(range(3), key=lambda i: p[k][i]) == m.outcome for m, p in rows)
                for k in ("poisson", "frequences")}
        x = report["leagues"][code]
        out[code] = {"season": f.SEASON, "n": x["n"], "passed": x["passed"],
                     "hits": hits["poisson"], "ref_hits": hits["frequences"],
                     "log_loss": round(x["P0"]["log_loss"], 4),
                     "ref_log_loss": round(x["baseline"]["log_loss"], 4)}
    return out


def run(store, at):
    need(hashlib.sha256(Path(b.__file__).read_bytes()).hexdigest() == f.MODEL_SHA, "Modèle modifié.")
    report, _ = store.read(f.REPORT)
    codes = passed_leagues(report)
    history, finals, _ = f.preflight(store)
    manifest, _ = store.read(f.IDENTITIES)
    registry, _ = store.read(f.REGISTRY)
    latest, _ = store.read(LATEST_PATH)
    need(isinstance(latest, dict), "Calendrier absent.")
    ledger, sha = store.read(PREDICTIONS_PATH)
    if ledger is None:
        ledger = {"schema": 1, "season": CURRENT, "matches": {}}
    need(ledger.get("schema") == 1 and ledger.get("season") == CURRENT, "Registre d'analyses inconnu.")
    before = copy.deepcopy(ledger["matches"])
    leagues = {}
    for code in f.COUNTS:
        if code not in codes:
            leagues[code] = {"open": False}
            continue
        data, _ = store.read(SEASON_FILES[code])
        need(isinstance(data, dict) and data.get("season") == CURRENT and data.get("league") == code,
             "Résultats de la saison absents.")
        clubs = club_ids(code, data, manifest, registry)
        current = played(data, clubs, at)
        update_matches(ledger["matches"], code, latest["leagues"][code], data,
                       history[code] + finals[code] + current, clubs, at)
        leagues[code] = {"open": True, "results": len(current),
                         "results_until": max((m.day for m in current), default=None)}
        if leagues[code]["results_until"]:
            leagues[code]["results_until"] = leagues[code]["results_until"].isoformat()
    check_locked(before, ledger["matches"], at)
    ledger.update(model="P0", model_sha256=f.MODEL_SHA, updated=at.isoformat(), leagues=leagues,
                  exam=exam_summary(report, history, finals))
    store.write_ledger(ledger, sha)


def main():
    try:
        run(PredictionStore(os.environ.pop("VALUE_EDGE_DATA_TOKEN", "").strip()),
            datetime.now(timezone.utc).replace(microsecond=0))
        print("Analyses privées enregistrées.")
        return 0
    except (PredictionError, f.ExamError, b.ValidationError, StorageError) as exc:
        print("Analyses non mises à jour. " + str(exc))
        return 1
    except Exception:
        print("Analyses non mises à jour. Aucun détail privé affiché.")
        return 1


if __name__ == "__main__":
    sys.exit(main())
