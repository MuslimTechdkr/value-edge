"""Examen NBA unique. Règles : EXAMEN_NBA.md. Rapport privé."""
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
import hashlib
import math
import os
from pathlib import Path
import random
import sys

import nba_model as m
from private_store import NBA_CLAIM, NBA_EXAM, PrivateStore, StorageError

FIRST, LAST = 2019, 2026
# Empreinte de chaque fichier privé, figée avant tout calcul.
SHA = {
    "2019.json": "c3af7c71698e7a7cb0019aec6691a875ffcc9065",
    "2020.json": "8b33313a8c52384e940dbd88339ed2e9f2e27fdb",
    "2021.json": "aeac6cb72d3b4a745d34050eaa332530d1783444",
    "2022.json": "e5b3e88a758f0c224a4128ca6960a9f70076e401",
    "2023.json": "e04d0e1deb07f080d443bace1071846f38c52c91",
    "2024.json": "19eddba9221295e1f745b3df522f04d75d9c7a38",
    "2025.json": "17e13acedda72d9da273b3961eb5e45610ba234c",
    "2026.json": "4120c4f9eceef17b59ccb17ff5d3d7f2d52cb9b8",
    "injuries-2026.json": "0094ecf7504206eb69b938d823f93640072e7f83",
    "odds-2026.json": "56d6b25aa2713841c347ebfdda55522bbd4af456",
    "players-2019.json": "19901653ec5a5650b318bd3ace719299dc15c125",
    "players-2020.json": "299d53c7fd74fc39add4d360e1ff87d19629175a",
    "players-2021.json": "c57385df48e66b309bc02e297d6aa52896ae21a2",
    "players-2022.json": "4a63afcb931edda67b4eed9d835eb6250f49f6dc",
    "players-2023.json": "314992cf40236cf9cfda1d636d0ef74bd56b9bd8",
    "players-2024.json": "0f4e9fdeabc3317605aa581e7dcccca72f3fff9c",
    "players-2025.json": "d7bde7be277fa1a5eed8e06e6a984d0ab27864f8",
    "players-2026.json": "9a0d8710692d3398a468bf403cdbe53446408d88",
}
COUNT = {"retro": 1322, "reel": 300}
REAL = (date(2026, 11, 16), date(2026, 12, 30))
BLOCK_DRAWS, SIMULATIONS, SEED = 2000, 20000, 20261240
AUTH = "LANCER EXAMEN NBA"


class ExamError(Exception):
    """Message fixe et publiable."""


def require(ok, message):
    if not ok:
        raise ExamError(message)


def games(season, data):
    require(isinstance(data, dict) and data["source"] == "balldontlie.io" and data["season"] == season
            and len(data["teams"]) == 30 and (season == LAST or data["not_final"] == 0), "Saison NBA incomplète.")
    out = []
    for row in data["rows"]:
        _, day, home, away, hp, ap, *_ = row.split("|")
        out.append(m.Game(season, date.fromisoformat(day), home, away, int(hp), int(ap)))
    return out


def sheets(data):
    out = {}
    for row in data["rows"]:
        day, team, players = row.split("|")
        out[date.fromisoformat(day), team] = {k: (float(a), float(b)) for k, a, b in
                                              (x.split(":") for x in players.split(","))}
    return out


def reports(data):
    out = defaultdict(lambda: defaultdict(dict))
    for row in data["rows"]:
        day, team, player, status = row.split("|")
        out[date.fromisoformat(day)][team][player] = status
    return out


def bookmaker(data, rows):
    """Pour information : même matchs, chance du bookmaker sans sa marge. Ne compte pas dans l'examen."""
    price = {}
    for line in data["rows"]:
        seen, start, home, away, a, b = line.split("|")
        day = (datetime.fromisoformat(start) - timedelta(hours=5)).date()
        if date.fromisoformat(seen) <= day:
            raw = [100 / (100 + x) if x > 0 else -x / (100 - x) for x in (int(a), int(b))]
            price[day, home, away] = raw[0] / sum(raw)  # lignes triées : le dernier relevé d'avant match gagne
    both = [(losses(p, g.hp > g.ap)[1], losses(price[g.day, g.home, g.away], g.hp > g.ap)[1])
            for g, p, _ in rows if (g.day, g.home, g.away) in price]
    n = len(both)
    return {"n": n, **({"log_loss": sum(x[0] for x in both) / n, "book_log_loss": sum(x[1] for x in both) / n} if n else {})}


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


def judge(rows):
    n = len(rows)
    model = [losses(p, g.hp > g.ap) for g, p, _ in rows]
    ref = [losses(r, g.hp > g.ap) for g, _, r in rows]
    mean = lambda v, i: sum(x[i] for x in v) / n
    ci = intervals(rows)
    cal = calibration(rows)
    gates = {name: mean(model, i) < mean(ref, i) and ci[i][1] < 0 for i, name in enumerate(("brier", "log_loss"))}
    gates["calibration"] = cal["pass"]
    return {"n": n, "gates": gates, "passed": all(gates.values()),
            "hits": sum((p > .5) == (g.hp > g.ap) for g, p, _ in rows),
            "ref_hits": sum((r > .5) == (g.hp > g.ap) for g, _, r in rows),
            "brier": mean(model, 0), "ref_brier": mean(ref, 0), "log_loss": mean(model, 1), "ref_log_loss": mean(ref, 1),
            "delta_brier_ci95": ci[0], "delta_log_loss_ci95": ci[1], "calibration_test": cal}


def file_sha(name):
    return hashlib.sha256((Path(__file__).parent / name).read_bytes()).hexdigest()


def run(store):
    require(store.read_nba(NBA_EXAM) == (None, None) and store.read_nba(NBA_CLAIM) == (None, None),
            "Examen déjà consommé.")
    files = {}
    for name, sha in SHA.items():
        files[name], actual = store.read_nba("history/nba/" + name)
        require(actual == sha, "Données NBA modifiées ou absentes.")
    everything, played = [], {}
    for season in range(FIRST, LAST + 1):
        everything += games(season, files[f"{season}.json"])
        played.update(sheets(files[f"players-{season}.json"]))
    known = reports(files["injuries-2026.json"])
    real_day = lambda g: g.season == LAST and REAL[0] <= g.day <= REAL[1]
    require((sum(g.season == LAST - 1 for g in everything), sum(map(real_day, everything)))
            == (COUNT["retro"], COUNT["reel"]), "Effectif d'examen incorrect.")
    meta = {"inputs": SHA, "seed": SEED, "run_id": os.getenv("GITHUB_RUN_ID"),
            **{k: file_sha(f) for k, f in (("model_sha256", "nba_model.py"), ("exam_sha256", "nba_exam.py"),
                                          ("rules_sha256", "EXAMEN_NBA.md"))},
            "started_at": datetime.now(timezone.utc).isoformat()}
    store.write_nba(NBA_CLAIM, meta, None)
    # Aucun calcul de performance avant la création du marqueur.
    retro = m.walk([g for g in everything if g.season < LAST], played, LAST - 1)[1]
    real = [r for r in m.walk(everything, played, LAST, known)[1] if real_day(r[0])]
    parts = {"retro": judge(retro), "reel": judge(real)}
    store.write_nba(NBA_EXAM, {**meta, "parts": parts, "passed": all(p["passed"] for p in parts.values()),
                               "bookmaker": bookmaker(files["odds-2026.json"], real),
                               "completed_at": datetime.now(timezone.utc).isoformat()}, None)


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
