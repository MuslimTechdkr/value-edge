"""Combiné du jour et cascadeur, tirés des analyses de football. Aucun conseil de mise.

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
KINDS = {"jour": "Combiné du jour", "cascadeur": "Cascadeur"}
LOW, HIGH = 1/3, 1/2  # cote juste entre 2 et 3
LONG = .01            # cote juste de 100 au minimum
PAST = {"season": "2025-26", "jour": (64, 131), "cascadeur": (2, 93)}  # test rétrospectif, sept championnats
LOCKED = ("legs", "p", "start", "computed")


def when(value):
    return datetime.fromisoformat(value)


def leg(e):
    pick = perf.pick(e["probs"])
    return {"id": e["id"], "code": e["code"], "kickoff": e["kickoff"], "home": e["home"], "away": e["away"],
            "pick": pick, "p": e["probs"][pick]}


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


def build(entries, at):
    legs = sorted((leg(e) for e in entries if e["state"] == "avant" and when(e["kickoff"]) > at + MARGIN),
                  key=lambda x: (-x["p"], x["id"]))
    out = {}
    for kind, make in (("jour", daily), ("cascadeur", long_shot)):
        chosen = make(legs)
        if chosen:
            chosen = sorted(chosen, key=lambda x: (x["kickoff"], x["id"]))
            out[kind] = {"legs": chosen, "p": round(prod(x["p"] for x in chosen), 5), "start": chosen[0]["kickoff"],
                         "computed": at.isoformat(), "state": "avant"}
    return out


def settle(combo, matches):
    """Perdu dès qu'un match est raté ; gagné quand tous sont bons ; annulé si un match est reporté."""
    results = []
    for x in combo["legs"]:
        e = matches.get(x["id"])
        if e is None or e["kickoff"][:10] != x["kickoff"][:10]:
            e = matches.get(f"{x['id']}@{x['kickoff'][:10]}")
        results.append(None if e is None or e["state"] == "reporte" else
                       "attente" if e["state"] != "termine" else perf.outcome(e["result"]) == x["pick"])
    combo["state"] = ("perdu" if False in results else "annule" if None in results
                      else "fige" if "attente" in results else "gagne")


def update(ledger, at):
    """Modifie `ledger["combos"]` : reconstruit ce qui n'a pas commencé, fige et règle le reste."""
    combos = ledger.setdefault("combos", {})
    before = copy.deepcopy(combos)
    days = defaultdict(list)
    for e in ledger["matches"].values():
        if perf.is_open(ledger, e["code"]) and e["state"] == "avant":
            days[e["day"]].append(e)
    for day in set(days) | set(combos):
        new, kept = build(days.get(day, []), at), combos.get(day, {})
        for kind in KINDS:
            old = kept.get(kind)
            if old and when(old["start"]) <= at + MARGIN:
                if old["state"] in ("avant", "fige"):
                    settle(old, ledger["matches"])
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
