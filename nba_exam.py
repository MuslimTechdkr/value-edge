"""Examen NBA unique. Règles : EXAMEN_NBA.md. Rapport privé."""
from collections import defaultdict
from datetime import date, datetime, timezone
import hashlib
import math
import os
from pathlib import Path
import random
import sys

import nba_model as m
from private_store import NBA_CLAIM, NBA_EXAM, PrivateStore, StorageError, nba_path

SEASON = 2025
SHA = {
    2019: "c3af7c71698e7a7cb0019aec6691a875ffcc9065",
    2020: "8b33313a8c52384e940dbd88339ed2e9f2e27fdb",
    2021: "aeac6cb72d3b4a745d34050eaa332530d1783444",
    2022: "e5b3e88a758f0c224a4128ca6960a9f70076e401",
    2023: "e04d0e1deb07f080d443bace1071846f38c52c91",
    2024: "19eddba9221295e1f745b3df522f04d75d9c7a38",
    2025: "17e13acedda72d9da273b3961eb5e45610ba234c",
}
COUNT = 1322
BLOCK_DRAWS, SIMULATIONS, SEED = 2000, 20000, 20261240
AUTH = "LANCER EXAMEN NBA"


class ExamError(Exception):
    """Message fixe et publiable."""


def require(ok, message):
    if not ok:
        raise ExamError(message)


def games(season, data):
    require(isinstance(data, dict) and data["source"] == "balldontlie.io" and data["season"] == season
            and data["not_final"] == 0 and len(data["teams"]) == 30, "Saison NBA incomplète.")
    out = []
    for row in data["rows"]:
        _, day, home, away, hp, ap, *_ = row.split("|")
        out.append(m.Game(season, date.fromisoformat(day), home, away, int(hp), int(ap)))
    return out


def losses(p, won):
    q = p if won else 1 - p
    return 2 * (1 - q) ** 2, -math.log(max(q, 1e-15))


def intervals(rows):
    """Écart apparié modèle - référence, tirages par semaine."""
    weeks = defaultdict(lambda: [0., 0., 0])
    for g, p, ref in rows:
        won = g.hp > g.ap
        a, b, w = losses(p, won), losses(ref, won), weeks[g.day.isocalendar()[:2]]
        w[0] += a[0] - b[0]
        w[1] += a[1] - b[1]
        w[2] += 1
    weeks, rng, draws = list(weeks.values()), random.Random(SEED), ([], [])
    for _ in range(BLOCK_DRAWS):
        pick = rng.choices(weeks, k=len(weeks))
        n = sum(w[2] for w in pick)
        for i in (0, 1):
            draws[i].append(sum(w[i] for w in pick) / n)
    return [[sorted(d)[int(q * (BLOCK_DRAWS - 1))] for q in (.025, .975)] for d in draws]


def calibration(rows):
    bins = [min(9, int(p * 10)) for _, p, _ in rows]
    announced = [0.] * 10
    for i, (_, p, _) in zip(bins, rows):
        announced[i] += p

    def gap(wins):
        seen = [0] * 10
        for i, won in zip(bins, wins):
            seen[i] += won
        return sum(abs(a - s) for a, s in zip(announced, seen)) / len(rows)
    rng = random.Random(SEED + 1)
    simulated = sorted(gap([rng.random() < p for _, p, _ in rows]) for _ in range(SIMULATIONS))
    value, limit = gap([g.hp > g.ap for g, _, _ in rows]), simulated[math.ceil(.95 * SIMULATIONS) - 1]
    return {"ece": value, "limit_95": limit, "pass": value <= limit}


def judge(everything, season=SEASON):
    _, rows = m.walk(everything, season)
    n = len(rows)
    model = [losses(p, g.hp > g.ap) for g, p, _ in rows]
    ref = [losses(r, g.hp > g.ap) for g, _, r in rows]
    mean = lambda v, i: sum(x[i] for x in v) / n
    ci = intervals(rows)
    cal = calibration(rows)
    gates = {name: mean(model, i) < mean(ref, i) and ci[i][1] < 0 for i, name in enumerate(("brier", "log_loss"))}
    gates["calibration"] = cal["pass"]
    return {"season": f"{season}-{(season + 1) % 100}", "n": n, "gates": gates, "passed": all(gates.values()),
            "hits": sum((p > .5) == (g.hp > g.ap) for g, p, _ in rows),
            "ref_hits": sum((r > .5) == (g.hp > g.ap) for g, _, r in rows),
            "brier": mean(model, 0), "ref_brier": mean(ref, 0), "log_loss": mean(model, 1), "ref_log_loss": mean(ref, 1),
            "delta_brier_ci95": ci[0], "delta_log_loss_ci95": ci[1], "calibration_test": cal}


def file_sha(name):
    return hashlib.sha256((Path(__file__).parent / name).read_bytes()).hexdigest()


def run(store):
    require(store.read_nba(NBA_EXAM) == (None, None) and store.read_nba(NBA_CLAIM) == (None, None),
            "Examen déjà consommé.")
    everything = []
    for season, sha in SHA.items():
        data, actual = store.read_nba(nba_path(season))
        require(actual == sha, "Données NBA modifiées ou absentes.")
        found = games(season, data)
        require(season != SEASON or len(found) == COUNT, "Effectif d'examen incorrect.")
        everything += found
    meta = {"inputs": {str(k): v for k, v in SHA.items()}, "seed": SEED, "run_id": os.getenv("GITHUB_RUN_ID"),
            **{k: file_sha(f) for k, f in (("model_sha256", "nba_model.py"), ("exam_sha256", "nba_exam.py"),
                                          ("rules_sha256", "EXAMEN_NBA.md"))},
            "started_at": datetime.now(timezone.utc).isoformat()}
    store.write_nba(NBA_CLAIM, meta, None)
    # Aucun calcul de performance avant la création du marqueur.
    store.write_nba(NBA_EXAM, {**meta, **judge(everything), "completed_at": datetime.now(timezone.utc).isoformat()}, None)


def main():
    try:
        require(os.getenv("GITHUB_REPOSITORY") == "MuslimTechdkr/value-edge"
                and os.getenv("GITHUB_REF") == "refs/heads/main"
                and os.getenv("GITHUB_EVENT_NAME") == "workflow_dispatch"
                and os.getenv("EXAM_AUTHORIZATION") == AUTH, "Examen non autorisé.")
        run(PrivateStore(os.environ.pop("VALUE_EDGE_DATA_TOKEN", "").strip()))
        print("Examen NBA terminé. Rapport privé uniquement.")
        return 0
    except (ExamError, StorageError) as exc:
        print(str(exc))
        return 1
    except Exception:
        print("Examen NBA indisponible. Aucun contenu privé affiché ; vérifier le marqueur avant toute action.")
        return 1


if __name__ == "__main__":
    sys.exit(main())
