"""Analyses 1/N/2 enregistrées avant chaque match dans le dépôt privé.

Modèle P1 (`odds_model.py`, EXAMEN_COTES.md) ; s'il lui manque des données, P0 ajusté avec les xG prend le relais.

Règles : ligues ayant réussi l'examen final uniquement ; résultats des jours précédents
uniquement ; mise à jour possible jusqu'au coup d'envoi, puis plus aucune modification.
Une analyse manquée n'est jamais ajoutée après coup.
Exception demandée par le propriétaire le 01/01/2027 : la Championship, examen raté, est calculée « à l'essai ».
Elle est affichée à part, jamais dans les combinés ni dans le bilan principal.
Le modèle P0 d'origine est toujours calculé à côté (`p0`), pour comparer.
"""
import copy
from datetime import date, datetime, timedelta, timezone
from itertools import groupby
import hashlib
import json
import os
from pathlib import Path
import sys

import combos
import final_exam as f
import leagues_exam as x
import model3b as b
import odds_live
import odds_model
import sharp_model
import turkey_exam
import turkey_live
import xg_data
import xg_model
from nhl_live import NAMES as NHL_NAMES
from private_store import LATEST_PATH, NHL_LIVE, PREDICTIONS_PATH, StorageError, UK_EXAM, UK_LEAGUES, UK_LIVE, \
    UK_P1_EXAM, XG_LEAGUES, XG_PATHS, uk_current_path, uk_path, xg_path
from season_store import CURRENT, season_path

SEASON_START, SEASON_END = date(2026, 7, 1), date(2027, 7, 1)
MARGIN = timedelta(minutes=5)  # aucune écriture à l'approche du coup d'envoi
MORE = tuple(x.OPEN)  # ligues du second examen dont la saison 2026/27 est suivie ; Brésil : saison terminée
TRIAL = ("ELC",)  # examen raté, affichées « à l'essai »
EARLIEST = "11:00"  # heure non confirmée : analyse figée avant tout coup d'envoi possible (11 h, plus tôt relevé)
SEASON_FILES = {c: season_path(c, CURRENT) for c in (*f.COUNTS, *MORE)}
READS = f.READ_PATHS | set(SEASON_FILES.values()) | {x.FILES[c] for c in MORE} | {
    x.REPORT, LATEST_PATH, PREDICTIONS_PATH, NHL_LIVE, UK_EXAM, UK_P1_EXAM, UK_LIVE} | XG_PATHS | {
    path(c) for c in UK_LEAGUES for path in (uk_path, uk_current_path)}
LOCKED = ("day", "kickoff", "home", "away", "probs", "ref", "goals", "computed", "results_until", "model", "p0")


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


def league_results(report):
    """Second examen : même modèle, et données identiques à celles figées avant le calcul."""
    if report is None:
        return {}
    need(report.get("model") == "P0" and report.get("model_sha256") == f.MODEL_SHA
         and report.get("inputs") == x.SHA and set(report["leagues"]) == set(x.SEASONS),
         "Rapport des autres ligues différent.")
    return report["leagues"]


def new_model(store, code, data):
    """P1 pour un championnat : fonction [(jour, club, club)] -> analyses, ou None si une donnée manque.

    `data` : résultats officiels de la saison ; ses clubs sont reliés à ceux de football-data.co.uk.
    """
    try:
        if not odds_live.passed(store.read(UK_P1_EXAM)[0]):
            return None
        live = store.read(UK_LIVE if code == "TSL" else uk_current_path(code))[0]
        rows = odds_live.rows_of(code, store.read(uk_path(code))[0], live, store.at)
        if code == "TSL":
            names = data["teams"]
        else:
            now = [r for r in rows if r.season == CURRENT]
            names = odds_live.link([(instant(r["kickoff"]).date(), *r["teams"], tuple(r["score"])) for r in data["results"]], now)
        if set(names) != set(data["teams"]):
            return None
    except (odds_live.NotReady, StorageError, KeyError, TypeError, ValueError):
        return None

    def forecast(asked):
        try:
            found = odds_live.forecast(rows, CURRENT, {(d, names[h], names[a]) for d, h, a in asked})
        except (odds_live.NotReady, KeyError, ValueError):
            return {}
        return {(d, h, a): found[d, names[h], names[a]] for d, h, a in asked}
    return forecast


def more_league(store, code, latest, matches, at):
    """Une ligue du second examen. Les clubs portent directement leur identifiant officiel."""
    data, _ = store.read(SEASON_FILES[code])
    need(isinstance(data, dict) and data.get("season") == CURRENT and data.get("league") == code,
         "Résultats de la saison absents.")
    frozen, _ = store.read(x.FILES[code])
    history = x.load(code, frozen)
    clubs = {k: k for k in data["teams"]}
    # Championship : trois relégués de Premier League et trois promus, donc six nouveaux clubs par saison.
    before = {k for m in history if m.season == x.SEASONS[code][-1] for k in (m.home, m.away)}
    need(len(clubs) == x.TEAMS[code] and len(before & set(clubs)) >= len(clubs) - (6 if code == "ELC" else 4), "Clubs non reconnus.")
    current = played(data, clubs, at)
    rows = history + current
    p1 = new_model(store, code, data)
    xg = None if p1 else expected_goals(store, code, rows)
    update_matches(matches, code, latest["leagues"][code], data, rows, clubs, at, xg, p1)
    last = max((m.day for m in current), default=None)
    return {"open": True, "p1": p1 is not None, "xg": xg is not None, "results": len(current),
            "results_until": last.isoformat() if last else None}


def turkish_league(store, report, latest, matches, at):
    """Süper Lig : examen et données de football-data.co.uk, clubs reconnus par leur nom dans cette source."""
    need(report.get("model") == "P0" and report.get("model_sha256") == f.MODEL_SHA and report.get("inputs") == turkey_exam.SHA,
         "Rapport de la Turquie différent.")
    if report["turkey"]["passed"] is not True:
        return {"open": False, "exam": "rate"}
    live, _ = store.read(UK_LIVE)
    if live is None:
        return {"open": True, "waiting": True}
    need(live.get("season") == CURRENT, "Saison turque différente.")
    history = [m for m, _, _ in turkey_exam.load("TSL", store.read(uk_path("TSL"))[0])]
    data = turkey_live.season(live)
    clubs = data["teams"]
    before = {k for m in history if m.season == turkey_exam.EXAM for k in (m.home, m.away)}
    need(len(clubs) == 18 and len(before & set(clubs.values())) >= 15, "Clubs non reconnus.")
    current = played(data, clubs, at)
    p1 = new_model(store, "TSL", data)
    update_matches(matches, "TSL", latest["leagues"]["TSL"], data, history + current, clubs, at, p1=p1)
    last = max((m.day for m in current), default=None)
    return {"open": True, "p1": p1 is not None, "xg": False, "results": len(current), "results_until": last.isoformat() if last else None}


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


def expected_goals(store, code, rows):
    """xG reliés à nos matchs ; None si la source manque ou couvre mal la ligue : P0 seul est alors utilisé."""
    if code not in XG_LEAGUES:
        return None
    try:
        data, _ = store.read(xg_path(code))
        linked = xg_model.link(rows, xg_data.read(data)) if data else {}
    except (KeyError, TypeError, ValueError, StorageError):
        return None
    return linked if xg_model.coverage(rows, linked) >= .9 else None


def state_after(rows, xg=None):
    """Même parcours que l'examen : toute une journée est prédite avant sa mise à jour."""
    state = b.State() if xg is None else xg_model.State(xg)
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
    """Matchs encore modifiables, à horaire confirmé (sauf ligue à l'essai)."""
    found = {}
    for m in entry["matches"]:
        timed = m["status"] == "Programmé" and m["time"]
        if m["code"] == code and (timed or code in TRIAL and m["status"] == "Horaire à confirmer"):
            kick = instant(f"{m['day']}T{m['time'] if timed else EARLIEST}:00+00:00")  # Dakar = UTC
            if kick > at + MARGIN and all(t.get("id") and t.get("name") for t in m["teams"]):
                found[m["id"]] = (kick, m)
    return found


def update_matches(matches, code, entry, data, rows, clubs, at, xg=None, p1=None):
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
    before_today = [m for m in rows if m.day < today]
    full, morning = state_after(rows), state_after(before_today)
    new = {}
    if p1 and todo:
        new = p1([(kick.date(), *(t["id"] for t in m["teams"])) for kick, m in todo.values()])
    if xg is not None:
        full_xg, morning_xg = state_after(rows, xg), state_after(before_today, xg)
    for day, group in groupby(sorted(todo.values(), key=lambda x: (x[0], x[1]["id"])), key=lambda x: x[0].date()):
        group = list(group)
        pairs = [tuple(clubs[t["id"]] for t in m["teams"]) for _, m in group]
        source = morning if day == today else full
        used = [m.day for m in rows if m.day < day]
        found = plain = analyse(source, day, pairs)
        if xg is not None:
            found = analyse(morning_xg if day == today else full_xg, day, pairs)
        for (kick, m), pair in zip(group, pairs):
            old = matches.get(m["id"])
            if old and old["state"] != "avant":
                if old["day"] == day.isoformat() or old["state"] == "termine":
                    continue  # coup d'envoi déjà passé une fois : ne plus toucher
                old["state"] = "reporte"
                matches[f"{m['id']}@{old['day']}"] = old
                old = None
            value, until, model = found[pair], max(used).isoformat() if used else None, "P0" if xg is None else xg_model.NAME
            better = new.get((day, *(t["id"] for t in m["teams"])))
            if better:
                value, until, model = {**value, "probs": better[0], "goals": better[1]}, better[2].isoformat(), odds_model.NAME
            stamp = at.isoformat()
            matches[m["id"]] = {
                "id": m["id"], "code": code, "day": day.isoformat(), "kickoff": kick.isoformat(),
                "home": m["teams"][0]["name"], "away": m["teams"][1]["name"], **value,
                "model": model, "p0": plain[pair]["probs"],
                "first": old["first"] if old else stamp, "computed": stamp,
                "results_until": until,
                "state": "avant", "result": None}


def check_locked(before, after, at):
    """Dernière barrière avant écriture : une analyse figée ne change jamais."""
    kept = {(e["id"], e["day"]): e for e in after.values()}
    for e in before.values():
        if instant(e["kickoff"]) <= at:
            new = kept.get((e["id"], e["day"]))
            need(new is not None and all(new.get(k) == e.get(k) for k in LOCKED)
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
        out[code] = exam_line({**report["leagues"][code], "season": f.SEASON,
                               "hits": hits["poisson"], "ref_hits": hits["frequences"]})
    return out


def exam_line(r):
    return {**{k: r[k] for k in ("season", "n", "passed", "hits", "ref_hits")},
            "log_loss": round(r["P0"]["log_loss"], 4), "ref_log_loss": round(r["baseline"]["log_loss"], 4)}


def run(store, at):
    need(hashlib.sha256(Path(b.__file__).read_bytes()).hexdigest() == f.MODEL_SHA, "Modèle modifié.")
    store.at = at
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
        rows = history[code] + finals[code] + current
        p1 = new_model(store, code, data)
        xg = None if p1 else expected_goals(store, code, rows)
        update_matches(ledger["matches"], code, latest["leagues"][code], data, rows, clubs, at, xg, p1)
        leagues[code] = {"open": True, "p1": p1 is not None, "xg": xg is not None, "results": len(current),
                         "results_until": max((m.day for m in current), default=None)}
        if leagues[code]["results_until"]:
            leagues[code]["results_until"] = leagues[code]["results_until"].isoformat()
    others, trouble = league_results(store.read(x.REPORT)[0]), []
    for code, r in others.items():
        trial = {"open": False, "trial": True, "exam": "rate"} if code in TRIAL and not r["passed"] else {}
        if not trial and (not r["passed"] or code not in MORE):
            leagues[code] = {"open": False, "exam": "reussi" if r["passed"] else "rate"}
            continue
        kept = copy.deepcopy(ledger["matches"])
        try:
            leagues[code] = {**more_league(store, code, latest, ledger["matches"], at), **trial}
        except (PredictionError, f.ExamError, b.ValidationError, KeyError, TypeError, ValueError):
            # Une ligue en défaut garde ses analyses telles quelles et ne bloque pas les autres.
            ledger["matches"] = kept
            leagues[code] = {"open": True, "waiting": True, **trial}
            trouble.append(code)
    turkey, _ = store.read(UK_EXAM)
    if turkey:
        kept = copy.deepcopy(ledger["matches"])
        try:
            leagues["TSL"] = turkish_league(store, turkey, latest, ledger["matches"], at)
            others = {**others, "TSL": turkey["turkey"]}
        except (PredictionError, f.ExamError, b.ValidationError, KeyError, TypeError, ValueError):
            ledger["matches"] = kept
            leagues["TSL"] = {"open": True, "waiting": True}
            trouble.append("TSL")
    check_locked(before, ledger["matches"], at)
    ledger.update(model="P0", model_sha256=f.MODEL_SHA, updated=at.isoformat(), leagues=leagues,
                  exam={**exam_summary(report, history, finals), **{c: exam_line(r) for c, r in others.items()}})
    p1_report, _ = store.read(UK_P1_EXAM)
    if odds_live.passed(p1_report):
        ledger["exam_p1"] = {c: {"n": r["n"], "passed": r["passed"], "hits": r["hits"]["P1"], "ref_hits": r["hits"]["frequences"]}
                             for c, r in p1_report["leagues"].items()}
    kept = copy.deepcopy(ledger.get("combos", {}))
    try:
        nhl, _ = store.read(NHL_LIVE)
        combos.update(ledger, at, (nhl or {}).get("games"), NHL_NAMES)
    except (KeyError, TypeError, ValueError, StorageError):
        # Un défaut des combinés ne bloque jamais les analyses.
        ledger["combos"] = kept
        trouble.append("combinés")
    kept = copy.deepcopy(ledger.get("correction"))
    try:
        sharp_model.judge(ledger, at)
    except (KeyError, TypeError, ValueError, ArithmeticError, b.ValidationError, f.ExamError):
        # Comparaison silencieuse : un défaut ne bloque jamais les analyses.
        if kept:
            ledger["correction"] = kept
        else:
            ledger.pop("correction", None)
        print("Comparaison silencieuse non mise à jour.")
    store.write_ledger(ledger, sha)
    return trouble


def main():
    try:
        trouble = run(PredictionStore(os.environ.pop("VALUE_EDGE_DATA_TOKEN", "").strip()),
            datetime.now(timezone.utc).replace(microsecond=0))
        print("Analyses privées enregistrées." + (" Ligue non mise à jour : " + ", ".join(trouble) if trouble else ""))
        return 1 if trouble else 0
    except (PredictionError, f.ExamError, b.ValidationError, StorageError) as exc:
        print("Analyses non mises à jour. " + str(exc))
        return 1
    except Exception:
        print("Analyses non mises à jour. Aucun détail privé affiché.")
        return 1


if __name__ == "__main__":
    sys.exit(main())
