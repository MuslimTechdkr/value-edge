"""Autres marchés, tirés des prévisions déjà figées : buts, buts d'une équipe et handicap au foot, écart de points en NBA.

Aucun nouveau calcul de modèle ni enregistrement : une formule fixe, réglée sur 2020-21 à 2023-24, puis contrôlée une fois sur
2024-25 et 2025-26. Au hockey, le même contrôle n'a rien donné d'utile : ce sport est absent ici.
"""
from datetime import date, datetime
import math

import odds_model
import performance as perf

SINCE = date(2027, 1, 2)       # bilan en direct : premiers matchs après la mise en ligne
ALMOST = 85                    # « plus de 1,5 but » arrive déjà 77 fois sur 100 : il faut plus pour être net
CLEAR = 65                     # chance affichée à partir de laquelle un avis est net
GOALS = {"+1,5": (1, .919, .379), "+2,5": (2, .94, .277)}
BOTH = (.919, .282)            # à l'essai : à peine mieux que la moyenne du championnat
TEAM = {"+0,5": (0, 1.081, .183), "+1,5": (1, 1.025, .231), "+2,5": (2, .978, .189)}
HANDICAP = {"-1,5": (1, 1.008, .071), "-2,5": (2, .936, -.016)}
SLOPE, SPREAD = 8.04, 13.6     # NBA : points d'écart attendus par unité de logit, puis dispersion
LINES = (3.5, 6.5, 9.5)
# Avis nets du contrôle 2024-25 et 2025-26, huit championnats et NBA (blessés connus avant match) : (bons, total).
PAST = {"+2,5": (498, 725), "2 marquent": (113, 172), "equipe +1,5": (670, 905), "favori -1,5": (77, 116), "autre +1,5": (3060, 3917),
        "NBA": (300, 404)}


def logit(p):
    p = min(1 - 1e-6, max(1e-6, p))
    return math.log(p / (1 - p))


def adjust(p, slope, shift):
    return 1 / (1 + math.exp(-slope * logit(p) - shift))


def football(goals):
    """Chances de « plus de 1,5 but », « plus de 2,5 buts » et « les deux équipes marquent »."""
    home, away = goals
    total = home + away
    out = {name: adjust(1 - sum(math.exp(-total) * total ** k / math.factorial(k) for k in range(most + 1)), a, b)
           for name, (most, a, b) in GOALS.items()}
    return {**out, "2 marquent": adjust((1 - math.exp(-home)) * (1 - math.exp(-away)), *BOTH)}


def more_than(mean, most):
    """Chance de dépasser `most` buts (loi de Poisson)."""
    return 1 - sum(math.exp(-mean) * mean ** k / math.factorial(k) for k in range(most + 1))


def double_and_goals(goals, home):
    """Chance que l'équipe ne perde pas et qu'il y ait au moins deux buts dans le match."""
    mine, other = goals if home else goals[::-1]
    chance = lambda mean, k: math.exp(-mean) * mean ** k / math.factorial(k)
    p = sum(chance(mine, i) * chance(other, j) for i in range(15) for j in range(i + 1) if i + j > 1)
    return adjust(p, .999, .231)


def team(mean):
    """Chances qu'une équipe marque à elle seule au moins 1, 2 ou 3 buts."""
    return {name: adjust(more_than(mean, most), a, b) for name, (most, a, b) in TEAM.items()}


def handicap(goals):
    """(favori à domicile ?, chances). Favori : l'équipe qui a le plus de buts attendus. L'autre « +1,5 » : ne perd pas de 2 buts ou plus."""
    home = goals[0] >= goals[1]
    top, low = max(goals), min(goals)
    chance = lambda mean, k: math.exp(-mean) * mean ** k / math.factorial(k)
    out = {}
    for name, (gap, a, b) in HANDICAP.items():
        out["favori " + name] = adjust(sum(chance(low, k) * more_than(top, k + gap) for k in range(20)), a, b)
    return home, {**out, "autre +1,5": 1 - out["favori -1,5"]}


def basketball(p):
    """(favori à domicile ?, chance que le favori gagne de plus de 3, 6 et 9 points)."""
    margin = SLOPE * abs(logit(p))
    return p >= .5, {line: .5 * (1 + math.erf((margin - line) / SPREAD / math.sqrt(2))) for line in LINES}


def usable(ledger, e):
    return e.get("model") == odds_model.NAME and not perf.is_trial(ledger, e["code"])


def coming(ledger, at):
    """Matchs de foot à venir : jour -> analyses, par heure."""
    days = {}
    for e in (ledger or {}).get("matches", {}).values():
        if e["state"] == "avant" and datetime.fromisoformat(e["kickoff"]) > at and usable(ledger, e) and perf.is_open(ledger, e["code"]):
            days.setdefault(e["day"], []).append(e)
    return {d: sorted(days[d], key=lambda e: (e["kickoff"], e["id"])) for d in sorted(days)}


def count(found):
    """(bons, total) des avis nets, pour ou contre : [(chance du oui, oui ?)]."""
    clear = [(p > .5) == bool(yes) for p, yes in found if round(100 * max(p, 1 - p)) >= CLEAR]
    return sum(clear), len(clear)


def football_record(ledger):
    """Avis nets déjà joués, par marché. Par équipe et en handicap, seul le « oui » net compte, comme dans le contrôle."""
    found = {name: [] for name in (*GOALS, "2 marquent", "equipe +1,5", "favori -1,5", "autre +1,5")}
    for e in (ledger or {}).get("matches", {}).values():
        if e["state"] == "termine" and usable(ledger, e) and date.fromisoformat(e["day"]) >= SINCE:
            chances, (home, away) = football(e["goals"]), e["result"]
            for name, (most, *_) in GOALS.items():
                found[name].append((chances[name], home + away > most))
            found["2 marquent"].append((chances["2 marquent"], home > 0 and away > 0))
            at_home, lines = handicap(e["goals"])
            lead = home - away if at_home else away - home
            for name, p, yes in (("equipe +1,5", team(e["goals"][0])["+1,5"], home > 1), ("equipe +1,5", team(e["goals"][1])["+1,5"], away > 1),
                                 ("favori -1,5", lines["favori -1,5"], lead > 1), ("autre +1,5", lines["autre +1,5"], lead < 2)):
                if p > .5:
                    found[name].append((p, yes))
    return {name: count(x) for name, x in found.items()}


def basketball_record(games):
    """« Le favori gagne de plus de 6 points », quand sa chance est nette."""
    found = []
    for e in (games or {}).values():
        if e["state"] == "termine" and date.fromisoformat(e.get("day") or e["start"][:10]) >= SINCE:
            home, chances = basketball(e["p"])
            gap = e["score"][0] - e["score"][1]
            if chances[6.5] > .5:
                found.append((chances[6.5], (gap if home else -gap) > 6.5))
    return count(found)
