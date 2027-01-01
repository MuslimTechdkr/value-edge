"""Correction du modèle P1, comparée en silence. Règles : ESSAI_CORRECTION.md. Rien n'est affiché.

P1 est trop prudent avec les gros favoris. La correction est une simple formule appliquée à la prévision figée avant le match :
elle est donc fixée d'avance par ce fichier, sans rien enregistrer de plus. Réglée sur 2020-21 à 2023-24.
"""
from datetime import date, datetime, timezone
import hashlib
import math
from pathlib import Path

import model3b as b
import odds_exam
import odds_model

POWER, HOME, DRAW = 1.138, -.035, .041
FIRST, LAST = date(2027, 1, 2), date(2027, 5, 31)
WHEN = datetime(2027, 6, 8, tzinfo=timezone.utc)  # laisse arriver les derniers résultats
LEAST = 500
SURE = .65


def sharpen(probs):
    """Chances 1/N/2 corrigées, de somme 1."""
    logs = [POWER * math.log(max(p, 1e-6)) + shift for p, shift in zip(probs, (HOME, DRAW, 0.))]
    top = max(logs)
    raw = [math.exp(x - top) for x in logs]
    return [x / sum(raw) for x in raw]


def sha():
    return hashlib.sha256(Path(__file__).read_bytes()).hexdigest()


def counted(matches):
    """Matchs terminés de la période, prévus avant le coup d'envoi par P1, toutes ligues."""
    out = []
    for e in matches.values():
        day = date.fromisoformat(e["day"])
        if e["state"] == "termine" and e.get("model") == odds_model.NAME and FIRST <= day <= LAST:
            p = [x / sum(e["probs"]) for x in e["probs"]]
            out.append((b.Match(e["code"] + "2026-27", day, e["home"], e["away"], *e["result"]), {"P1": p, "corrige": sharpen(p)}))
    return sorted(out, key=lambda x: (x[0].day, x[0].season, x[0].home))


def favourites(rows, name):
    """Gros favoris : nombre, chance moyenne annoncée, part réellement gagnée."""
    kept = [(max(p[name]), max(range(3), key=lambda i: p[name][i]) == m.outcome) for m, p in rows if max(p[name]) >= SURE]
    n = len(kept)
    return {"n": n, **({"annonce": sum(x for x, _ in kept) / n, "reel": sum(x for _, x in kept) / n} if n else {})}


def judge(ledger, at):
    """Empreinte inscrite au premier passage, puis un seul verdict, après la saison."""
    test = ledger.setdefault("correction", {"sha256": sha(), "since": at.isoformat(), "verdict": None})
    if test["sha256"] != sha():
        raise ValueError("Correction modifiée")
    if test["verdict"] or at < WHEN:
        return
    rows = counted(ledger["matches"])
    if len(rows) < LEAST:
        test["verdict"] = {"n": len(rows), "passed": False, "reason": "trop peu de matchs"}
        return
    got = odds_exam.against(rows, "corrige", "P1")
    test["verdict"] = {**got, "favoris": {k: favourites(rows, k) for k in ("P1", "corrige")},
                       "passed": got["delta_log_loss"] < 0 and got["delta_brier"] <= 0}
