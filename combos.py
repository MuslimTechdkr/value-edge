"""Combiné du jour et cascadeur, tirés des analyses de football et de hockey. Aucun conseil de mise.

Seuls les sports dont le modèle a réussi son examen entrent ici : pas la NBA pour l'instant.
Au hockey, le pari est « gagne avant les tirs au but » : la source ne donne pas le vainqueur des tirs au but.

La cote affichée est la cote « juste » du modèle (1 / chance), pas celle d'un bookmaker, qui paie moins.
Un combiné peut changer jusqu'à cinq minutes avant son premier match, puis il est figé et compté dans le bilan.
"""
from collections import defaultdict
import copy
from datetime import datetime, timedelta
from itertools import combinations
from math import prod

import performance as perf

MARGIN = timedelta(minutes=5)
MISSING = timedelta(days=3)  # match disparu du registre : attendu trois jours, puis compté comme reporté
SHOOTOUT = .07        # part des matchs NHL finis aux tirs au but, 2018-19 à 2025-26
KINDS = {"jour": "Combiné du jour", "cascadeur": "Cascadeur"}
LOW, HIGH = 1/3, 1/2  # cote juste entre 2 et 3
LONG = .01            # cote juste de 100 au minimum
PAST = {"season": "2025-26", "jour": (101, 216), "cascadeur": (5, 185)}  # test rétrospectif du modèle P1, huit championnats et NHL
LOCKED = ("legs", "p", "start", "computed")


def when(value):
    return datetime.fromisoformat(value)


def leg(e):
    pick = perf.pick(e["probs"])
    return {"id": e["id"], "code": e["code"], "kickoff": e["kickoff"], "home": e["home"], "away": e["away"],
            "pick": pick, "p": e["probs"][pick]}


def hockey_leg(ident, e, names):
    home = e["p"] >= .5
    return {"id": "nhl:" + ident, "code": "NHL", "kickoff": e["start"], "home": names[e["home"]], "away": names[e["away"]],
            "pick": 0 if home else 2, "p": round((e["p"] if home else 1 - e["p"]) * (1 - SHOOTOUT), 4)}


def daily(legs):
    """Deux ou trois matchs, chance la plus haute pour une cote juste de 2 à 3."""
    found = [c for n in (2, 3) for c in combinations(legs[:12], n) if LOW <= prod(x["p"] for x in c) <= HIGH]
    return max(found, key=lambda c: prod(x["p"] for x in c), default=None)


def long_shot(legs):
    """Les favoris les plus nets, ajoutés un par un jusqu'à une cote juste de 100."""
    for n in range(2, len(legs) + 1):
        if prod(x["p"] for x in legs[:n]) <= LONG:
            return legs[:n]
    return None


def build(legs, at):
    legs = sorted((x for x in legs if when(x["kickoff"]) > at + MARGIN),
                  key=lambda x: (-x["p"], x["id"]))
    out = {}
    for kind, make in (("jour", daily), ("cascadeur", long_shot)):
        chosen = make(legs)
        if chosen:
            chosen = sorted(chosen, key=lambda x: (x["kickoff"], x["id"]))
            out[kind] = {"legs": chosen, "p": round(prod(x["p"] for x in chosen), 5), "start": chosen[0]["kickoff"],
                         "computed": at.isoformat(), "state": "avant"}
    return out


def settle(combo, matches, hockey, at):
    """Perdu dès qu'un match est raté ; gagné quand tous sont bons ; annulé si un match est reporté et aucun raté.

    L'annulation attend que tous les autres matchs soient finis : l'état final ne dépend pas de l'ordre des relevés.
    """
    results = []
    for x in combo["legs"]:
        lost = None if at - when(x["kickoff"]) > MISSING else "attente"
        if x["code"] == "NHL":
            e = hockey.get(x["id"][4:])
            # Égalité au score = tirs au but : le pari est perdu.
            results.append(lost if e is None else None if e["state"] == "reporte" else "attente" if e["state"] != "termine" else
                           e["score"][0] != e["score"][1] and (0 if e["score"][0] > e["score"][1] else 2) == x["pick"])
            continue
        e = matches.get(x["id"])
        if e is None or e["kickoff"][:10] != x["kickoff"][:10]:
            e = matches.get(f"{x['id']}@{x['kickoff'][:10]}")
        results.append(lost if e is None else None if e["state"] == "reporte" else
                       "attente" if e["state"] != "termine" else perf.outcome(e["result"]) == x["pick"])
    combo["state"] = ("perdu" if False in results else "fige" if "attente" in results
                      else "annule" if None in results else "gagne")


def update(ledger, at, hockey=None, names=None):
    """Modifie `ledger["combos"]` : reconstruit ce qui n'a pas commencé, fige et règle le reste."""
    combos = ledger.setdefault("combos", {})
    before = copy.deepcopy(combos)
    days = defaultdict(list)
    for e in ledger["matches"].values():
        if perf.is_open(ledger, e["code"]) and e["state"] == "avant":
            days[e["day"]].append(leg(e))
    hockey = hockey or {}
    for ident, e in hockey.items():
        if e["state"] == "avant":
            days[e["day"]].append(hockey_leg(ident, e, names))  # jour américain : la soirée et la nuit qui suit
    for day in set(days) | set(combos):
        new, kept = build(days.get(day, []), at), combos.get(day, {})
        for kind in KINDS:
            old = kept.get(kind)
            if old and when(old["start"]) <= at + MARGIN:
                if old["state"] in ("avant", "fige"):
                    settle(old, ledger["matches"], hockey, at)
            elif kind in new:
                kept[kind] = new[kind]
            else:
                kept.pop(kind, None)
        if kept:
            combos[day] = kept
        else:
            combos.pop(day, None)
    check(before, combos, at)


def check(before, after, at):
    """Dernière barrière : un combiné commencé garde ses matchs, sa chance et son résultat."""
    for day, kinds in before.items():
        for kind, old in kinds.items():
            if when(old["start"]) <= at:
                new = after.get(day, {}).get(kind)
                if (new is None or any(new[k] != old[k] for k in LOCKED)
                        or old["state"] in ("gagne", "perdu", "annule") and new["state"] != old["state"]):
                    raise ValueError("Combiné figé modifié")


def chance(p):
    """45 %, 0,8 % : une décimale sous 10 %."""
    return (f"{100 * p:.0f}" if p >= .1 else f"{100 * p:.1f}".replace(".", ",")) + "\u00a0%"


def odds(p):
    return f"{1 / p:.0f}" if p < .1 else f"{1 / p:.2f}".replace(".", ",")


def record(ledger, kind):
    done = [c[kind]["state"] for c in ((ledger or {}).get("combos") or {}).values() if kind in c]
    return done.count("gagne"), done.count("gagne") + done.count("perdu")
