"""Promesses du modèle : chance annoncée avant le match, comparée à ce qui arrive. Aucun réseau, aucun calcul de modèle."""
from datetime import date, datetime, timedelta
import math

import performance as perf

BANDS = ((0, 50, "Moins de 50\u00a0%"), (50, 65, "50 à 64\u00a0%"), (65, 75, "65 à 74\u00a0%"), (75, 101, "75\u00a0% et plus"))
# Test rétrospectif du modèle P1 sur 2024-25 et 2025-26, huit championnats : (matchs, chance moyenne annoncée, part réelle).
PAST = ((2793, .424, .427), (1681, .567, .587), (547, .696, .733), (353, .811, .864))
LEAST = 30  # en dessous, aucun avis


def football(ledger):
    """(jour, chance du favori, bon résultat) pour chaque match terminé des ligues ouvertes."""
    return [(date.fromisoformat(e["day"]), max(e["probs"]), perf.outcome(e["result"]) == perf.pick(e["probs"]))
            for e in (ledger or {}).get("matches", {}).values() if e["state"] == "termine" and not perf.is_trial(ledger, e["code"])]


def two_way(games):
    """Hockey ou basket, hors tirs au but. Jour de Dakar."""
    return [(datetime.fromisoformat(e["start"]).date(), max(e["p"], 1 - e["p"]), (e["p"] > .5) == (e["score"][0] > e["score"][1]))
            for e in (games or {}).values() if e["state"] == "termine" and e["score"][0] != e["score"][1]]


def summary(rows):
    """Nombre, réussite annoncée, réussite réelle, avis et nombre de bons résultats normal (annoncé, à deux écarts-types près).

    Rester dans la fourchette ne prouve pas que les chances sont justes : seulement qu'aucun écart net n'apparaît.
    """
    n = len(rows)
    if not n:
        return None
    told, real = sum(p for _, p, _ in rows), sum(good for *_, good in rows)
    spread = 2 * sum(p * (1 - p) for _, p, _ in rows) ** .5
    low, high = max(0, math.ceil(told - spread)), min(n, math.floor(told + spread))
    view = "trop tôt pour juger" if n < LEAST else "semble trop sûr de lui" if real < low else "semble trop prudent" if real > high else "pas d'écart net"
    return {"n": n, "told": told / n, "real": real / n, "hits": real, "view": view, "normal": (low, high)}


def bands(rows):
    """Une ligne par tranche de chance affichée : (nom, résumé ou None)."""
    return [(name, summary([r for r in rows if low <= round(100 * r[1]) < high])) for low, high, name in BANDS]


def weeks(rows):
    """Résumé de chaque semaine, du lundi au dimanche, la plus récente d'abord."""
    found = {}
    for r in rows:
        found.setdefault(r[0] - timedelta(days=r[0].weekday()), []).append(r)
    return [(monday, summary(found[monday])) for monday in sorted(found, reverse=True)]
