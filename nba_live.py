"""Prévisions NBA privées, enregistrées avant chaque match.

`v` : modèle validé (EXAMEN_NBA_3.md), affiché sur le site. `p` : ancien modèle, dont l'essai continue en silence. `q` : second modèle silencieux.

Règles : ESSAI_NBA.md, et ESSAI_NBA_COTES.md pour le second modèle, calculé en silence. Aucun des deux n'est plus affiché.
"""
import copy
from datetime import date, datetime, timedelta, timezone
import hashlib
import os
from pathlib import Path
import sys

import nba_exam as x
import nba_model as m
import nba_model2 as n
import nba_odds_model as o
from nba_data import CURRENT, EAST
from private_store import NBA_FORECASTS, NBA_INJURIES, NBA_ODDS, PrivateStore, StorageError, nba_path, nba_players_path

START = date(2027, 1, 1)     # premier jour compté dans l'essai
SHOWN = date(2026, 12, 31)  # premier jour affiché, à la demande du propriétaire
TARGET = 300
VALID = "f4c3066d6c2eeca1a28496a8bb23982f8c9a2ae392b8e8899fb7883dfc970a37"  # empreinte du modèle qui a réussi l'examen
MARGIN = timedelta(minutes=5)
EVERY = timedelta(hours=3)
HOURS = range(9, 24)  # heure de Dakar : après les scores de la nuit, avant les matchs du soir
LOCKED = ("day", "start", "home", "away", "p", "ref", "computed", "report")


def model_sha(module=m):
    return hashlib.sha256(Path(module.__file__).read_bytes()).hexdigest()


def due(ledger, at):
    """Un relevé toutes les trois heures au plus. Continue après le verdict : la page Basket en dépend."""
    if at.hour not in HOURS:
        return False
    return not ledger or ledger.get("shown") != SHOWN.isoformat() or "valide" not in ledger or at - datetime.fromisoformat(ledger["updated"]) >= EVERY


def latest_report(reports, today):
    """Liste des blessés la plus récente, celle du jour comprise. Trois jours d'âge au maximum."""
    days = [d for d in reports if today - timedelta(days=3) <= d <= today]
    return (max(days), reports[max(days)]) if days else (None, {})


def forecast(ledger, current, state, reports, at, silent=None, valid=None):
    """Matchs du jour américain, tant que le coup d'envoi n'est pas proche."""
    today = at.astimezone(EAST).date()
    if today < SHOWN or current["late"]:
        return
    seen, report = latest_report(reports, today)
    if seen is None:
        return  # sans liste de blessés, pas de prévision
    # Une équipe déjà prévue mais déprogrammée avant le match disparaît du registre.
    soon = {r.split("|")[0]: r.split("|")[1:] for r in current["next"]}
    for ident, e in list(ledger["games"].items()):
        if e["state"] == "avant" and datetime.fromisoformat(e["start"]) > at + MARGIN and ident not in soon:
            del ledger["games"][ident]
    state.prepare(CURRENT, today)
    if silent:
        silent.prepare(CURRENT, today)
    if valid:
        valid.prepare(CURRENT, today)
    for ident, (day, start, home, away) in soon.items():
        if day != today.isoformat() or datetime.fromisoformat(start) <= at + MARGIN:
            continue
        old = ledger["games"].get(ident)
        if old and old["state"] != "avant":
            continue
        out = [{p: m.WEIGHTS[s] for p, s in report.get(t, {}).items()} for t in (home, away)]
        ledger["games"][ident] = {"day": day, "start": start, "home": home, "away": away, "state": "avant",
                                  "p": round(state.predict(today, home, away, *out), 4), "ref": round(state.baseline(), 4),
                                  "computed": at.isoformat(), "report": seen.isoformat(), "score": None,
                                  **({"q": round(silent.predict(today, home, away, *out), 4)} if silent else {}),
                                  **({"v": round(valid.predict(today, home, away, *out), 4)} if valid else {})}


def settle(ledger, current, at):
    final = {r.split("|")[0]: r.split("|") for r in current["rows"]}
    for ident, e in ledger["games"].items():
        if datetime.fromisoformat(e["start"]) <= at and e["state"] == "avant":
            e["state"] = "fige"
        if e["state"] == "fige" and ident in final:
            r = final[ident]
            if r[1] == e["day"]:
                e.update(state="termine", score=[int(r[4]), int(r[5])])
            else:
                e["state"] = "reporte"
        elif e["state"] == "fige" and at - datetime.fromisoformat(e["start"]) > timedelta(days=14):
            e["state"] = "reporte"  # jamais joué : ne bloque pas le verdict


def check_locked(before, after, at):
    """Dernière barrière : une prévision dont le match a commencé ne change jamais."""
    for ident, e in before.items():
        if datetime.fromisoformat(e["start"]) <= at:
            new = after.get(ident)
            x.require(new is not None and all(new[k] == e[k] for k in LOCKED) and all(new.get(k) == e.get(k) for k in "qv")
                      and (e["score"] is None or new["score"] == e["score"]), "Prévision figée modifiée.")
    for e in after.values():
        x.require(datetime.fromisoformat(e["computed"]) < datetime.fromisoformat(e["start"]), "Prévision trop tardive.")


def counted(ledger):
    return sorted((e["day"], int(k), e) for k, e in ledger["games"].items()
                  if e["state"] == "termine" and e["day"] >= START.isoformat())


def verdict(ledger):
    """Une seule fois, sur les 300 premiers matchs terminés. Les trois conditions de l'examen."""
    done = counted(ledger)
    waiting = [e["day"] for e in ledger["games"].values() if e["state"] == "fige" and e["day"] >= START.isoformat()]
    if ledger["verdict"] or len(done) < TARGET or (waiting and min(waiting) <= done[TARGET - 1][0]):
        return
    ledger["verdict"] = x.judge([(m.Game(CURRENT, date.fromisoformat(d), e["home"], e["away"], *e["score"]), e["p"], e["ref"])
                                 for d, _, e in done[:TARGET]])


def duel(ledger):
    """Une seule fois : le modèle silencieux et le modèle affiché, sur les mêmes 300 matchs."""
    test = ledger.get("duel")
    if not test or test["verdict"]:
        return
    done = [(d, e) for d, _, e in counted(ledger) if "q" in e]
    waiting = [e["day"] for e in ledger["games"].values() if e["state"] == "fige" and "q" in e and e["day"] >= START.isoformat()]
    if len(done) < TARGET or (waiting and min(waiting) <= done[TARGET - 1][0]):
        return
    rows = [(m.Game(CURRENT, date.fromisoformat(d), e["home"], e["away"], *e["score"]), e) for d, e in done[:TARGET]]
    report = x.judge([(g, e["q"], e["ref"]) for g, e in rows])
    shown = sum(x.losses(e["p"], g.hp > g.ap)[1] for g, e in rows) / TARGET
    report.update(shown_log_loss=shown, versus_shown_log_loss_ci95=x.intervals([(g, e["q"], e["p"]) for g, e in rows])[1])
    test["verdict"] = {**report, "passed": report["passed"] and report["log_loss"] <= shown}


def silent_state(store, ledger, everything, played, teams):
    """Second modèle. Toute panne le met de côté sans gêner le modèle affiché."""
    try:
        test = ledger.setdefault("duel", {"model_sha256": model_sha(o), "verdict": None})
        x.require(test["model_sha256"] == model_sha(o), "Second modèle modifié.")
        odds = {**o.sample(store.read_sample_odds(), teams), **o.collected(store.read_nba(NBA_ODDS)[0])}
        return o.replay(everything, played, odds)
    except Exception:
        print("Second modèle NBA non calculé. Aucun détail privé affiché.")
        return None


def valid_state(ledger, everything, played):
    """Modèle affiché. En cas de panne, aucun chiffre plutôt qu'un chiffre de l'ancien modèle."""
    try:
        x.require(model_sha(n) == VALID, "Modèle validé modifié.")
        ledger.setdefault("valide", {"model_sha256": VALID, "verdict": None})
        return n.replay(everything, played, None, lambda g: False)[0]
    except Exception:
        print("Modèle NBA validé non calculé. Aucun détail privé affiché.")
        return None


def followed(ledger):
    """Contrôle en direct du modèle validé, une seule fois sur ses 300 premiers matchs."""
    test = ledger.get("valide")
    if not test or test["verdict"]:
        return
    done = [(d, e) for d, _, e in counted(ledger) if "v" in e]
    waiting = [e["day"] for e in ledger["games"].values() if e["state"] == "fige" and "v" in e]
    if len(done) < TARGET or (waiting and min(waiting) <= done[TARGET - 1][0]):
        return
    test["verdict"] = x.judge([(m.Game(CURRENT, date.fromisoformat(d), e["home"], e["away"], *e["score"]), e["v"], e["ref"]) for d, e in done[:TARGET]])


def run(store, at):
    ledger, sha = store.read_nba(NBA_FORECASTS)
    if ledger is None:
        ledger = {"schema": 1, "model_sha256": model_sha(), "target": TARGET, "games": {}, "verdict": None}
    x.require(ledger["schema"] == 1 and ledger["model_sha256"] == model_sha(), "Modèle NBA modifié pendant l'essai.")
    before = copy.deepcopy(ledger["games"])
    today, everything, played, current = at.astimezone(EAST).date(), [], {}, None
    for season in range(x.FIRST, CURRENT + 1):
        current, _ = store.read_nba(nba_path(season))
        everything += [g for g in x.games(season, current) if g.day < today]
        played.update(x.sheets(store.read_nba(nba_players_path(season))[0]))
    settle(ledger, current, at)
    forecast(ledger, current, m.walk(everything, played)[0], x.reports(store.read_nba(NBA_INJURIES)[0]), at,
             silent_state(store, ledger, everything, played, current["teams"]), valid_state(ledger, everything, played))
    check_locked(before, ledger["games"], at)
    verdict(ledger)
    duel(ledger)
    followed(ledger)
    ledger.update(updated=at.isoformat(), shown=SHOWN.isoformat())
    store.write_nba(NBA_FORECASTS, ledger, sha)


def main(args):
    try:
        store = PrivateStore(os.environ.pop("VALUE_EDGE_DATA_TOKEN", "").strip())
        at = datetime.now(timezone.utc).replace(microsecond=0)
        if args == ["verifier"]:
            answer = due(store.read_nba(NBA_FORECASTS)[0], at)
            with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as f:
                print(f"due={str(answer).lower()}", file=f)
            print("Relevé NBA utile." if answer else "Rien à relever pour la NBA.")
            return 0
        run(store, at)
        print("Prévisions NBA privées enregistrées.")
        return 0
    except (x.ExamError, StorageError) as exc:
        print("Prévisions NBA non mises à jour. " + str(exc))
        return 1
    except Exception:
        print("Prévisions NBA non mises à jour. Aucun détail privé affiché.")
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
