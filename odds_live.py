"""Branche le modèle P1 sur les matchs à venir. Aucun réseau. Le modèle figé est `odds_model.py`."""
from collections import Counter, defaultdict
from datetime import datetime, timedelta
import hashlib
from pathlib import Path

import odds_exam
import odds_model as o
from turkey_exam import SHA, digest

OLD = timedelta(days=14)  # relevé trop ancien : retour au modèle précédent


class NotReady(Exception):
    """Données ou liens insuffisants : le modèle précédent est utilisé."""


def need(ok):
    if not ok:
        raise NotReady


def passed(report):
    """L'examen réussi, pour ce modèle exact."""
    sha = hashlib.sha256(Path(o.__file__).read_bytes()).hexdigest()
    return bool(report) and report["all"]["passed"] is True and report["model_sha256"] == sha == odds_exam.MODEL_SHA


def link(results, rows):
    """Identifiant football-data.org -> nom football-data.co.uk, d'après les dates et les scores de la saison."""
    days, votes = defaultdict(list), defaultdict(Counter)
    for r in rows:
        days[r.day].append(r)
    for day, home, away, score in results:
        same = [r for k in (-1, 0, 1) for r in days.get(day + timedelta(days=k), ()) if (r.hg, r.ag) == score]
        for r in same:
            votes[home][r.home] += 1 / len(same)
            votes[away][r.away] += 1 / len(same)
    names = {}
    for club, v in votes.items():
        name, top = v.most_common(1)[0]
        need(top >= 3 and top >= sum(v.values()) / 2)
        names[club] = name
    need(len(set(names.values())) == len(names))
    return names


def rows_of(code, data, live, at):
    """Saisons passées vérifiées, puis saison en cours. Les scores sur tapis vert sont retirés."""
    need(isinstance(data, dict) and digest(data["rows"]) == SHA[code] and live and live.get("read"))
    need(timedelta(0) <= at - datetime.fromisoformat(live["read"]) <= OLD)
    return odds_exam.played([*data["rows"], *live["results"]])


def forecast(rows, season, asked):
    """[(jour, domicile, extérieur)] en noms de la source -> {clé: (chances, buts attendus, dernier match appris)}."""
    need(any(r.season == season for r in rows))
    found = o.walk(rows, [(season, *a) for a in asked])
    days = sorted({r.day for r in rows})
    out = {}
    for (_, day, home, away), (p, rates) in found.items():
        used = [d for d in days if d <= day - o.LAG]
        out[day, home, away] = ([round(x, 4) for x in p], [round(x, 2) for x in rates], used[-1])
    return out
