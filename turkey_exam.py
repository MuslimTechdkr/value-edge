"""Examen unique de P0 sur la Süper Lig, puis comparaison avec les bookmakers. Règles : EXAMEN_TURQUIE.md. Rapport privé."""
from datetime import date, datetime, timezone
import hashlib
from itertools import groupby
import json
import math
import os
from pathlib import Path
import sys

import final_exam as f
import model3b as b
from private_store import PrivateStore, UK_CLAIM, UK_EXAM, UK_LEAGUES, uk_path

require, ExamError = f.require, f.ExamError
LEARN, EXAM = "2024-25", "2025-26"
SEED = 20270101
AWARDED = 31
EDGE = 1.05
# Empreinte des lignes de chaque championnat, figée avant tout calcul de performance.
SHA = {
    "PL": "61f959ac6c4d79a98d733598862277bcc3b434c7f50ec460120ddef7173c94d4",
    "FL1": "a75f0bd136cfdae544c4254f5a53196e38a5a053ffd7fabf917306ee60ff5b16",
    "PD": "bc297648a07df60c287917902be6bc88ec56914d96afa58b2752078cae8e05fa",
    "SA": "ba71b4bd169671f79584caa69068267f10d9a3f32e2b76b704f17e2ef46c687a",
    "BL1": "51dfd08559b0bc1d5b5d81797d2621cb2d60e621f250710fd73e8217c69bc72b",
    "PPL": "e7cce9bc3803da9afa0dd7b7f34cb1e4837a4695c05fd5b375c7329e8303cd7e",
    "DED": "d7efd915f0ef2cc9b2e7b2ceed8f81d4a69f5ed605abd02dca9d0a7dd43c8b2f",
    "ELC": "3ee1df8359f9dea09b431bdd3d62d4f832c68591c357d2ac2eb9a21fe4b05ef6",
    "TSL": "631e56ddb2c139b2e68c9f7f3409779b21269fa261b6c2c9920a30951eafe9d3",
}
AUTH = "LANCER EXAMEN TURQUIE"


class TurkeyStore(PrivateStore):
    def read(self, path):
        require(path in {uk_path(c) for c in UK_LEAGUES} | {UK_CLAIM, UK_EXAM}, "Lecture interdite.")
        return f.PrivateStore._read(self, path)

    def create(self, path, value):
        require(path in (UK_CLAIM, UK_EXAM), "Écriture interdite.")
        self._write(path, value, None, "Examen de la Turquie : création unique")


def digest(rows):
    return hashlib.sha256("\n".join(rows).encode()).hexdigest()


def fair(odds):
    """Chances du bookmaker, marge retirée ; None si une cote manque."""
    if not all(odds):
        return None
    inverse = [1 / float(x) for x in odds]
    return [x / sum(inverse) for x in inverse]


def load(code, data):
    """Matchs et cotes : [(match, cotes d'ouverture, cotes de clôture)]. Toute modification du fichier est refusée."""
    require(isinstance(data, dict) and data.get("league") == code and digest(data["rows"]) == SHA.get(code),
            "Historique absent ou modifié.")
    out, awarded = [], 0
    for line in data["rows"]:
        r = line.split("|")
        if code == "TSL" and not any(r[7:11]):
            require(r[0] != EXAM, "Match d'examen sans statistique.")
            awarded += 1
            continue
        out.append((b.Match(r[0], date.fromisoformat(r[1]), r[3], r[4], int(r[5]), int(r[6])), r[11:14], r[14:17]))
    require(code != "TSL" or awarded == AWARDED, "Nombre de matchs sur tapis vert inattendu.")
    return out


def replay(rows, seasons):
    """Même parcours que les autres examens : la journée est prédite avant la mise à jour."""
    state, result = b.State(), []
    for day, group in groupby(sorted(rows, key=lambda m: (m.day, m.home, m.away)), key=lambda m: m.day):
        ms = list(group)
        require(len({m.season for m in ms}) == 1, "Saisons concurrentes.")
        state.prepare_day(ms[0].season, day, {k for m in ms for k in (m.home, m.away)})
        if ms[0].season in seasons:
            result += [(m, {"poisson": b.score_probs(*state.rates(m)), "frequences": state.baseline()}) for m in ms]
        state.update_day(ms, [state.elo_probs(m) for m in ms])
    return result


def best(p):
    return max(range(3), key=lambda i: p[i])


def hits(rows, name):
    return sum(best(p[name]) == m.outcome for m, p in rows)


def judge(result):
    require(len(result) == 306, "Couverture incomplète.")
    f.SEEDS.setdefault("TSL", SEED)
    metrics, baseline = b.metrics(result, "poisson"), b.metrics(result, "frequences")
    cal = f.calibration([p["poisson"] for _, p in result], [m.outcome for m, _ in result], "TSL")
    gates, passed = f.verdict(metrics, cal)
    return {"season": EXAM, "n": len(result), "P0": metrics, "baseline": baseline, "calibration_test": cal, "gates": gates,
            "passed": passed, "hits": hits(result, "poisson"), "ref_hits": hits(result, "frequences")}


def priced(result, rows):
    """Ajoute les chances de clôture et les cotes d'ouverture ; un match sans cote de clôture est laissé de côté."""
    known = {(m.season, m.home, m.away): (o, c) for m, o, c in rows}
    out = []
    for m, p in result:
        opening, closing = known[m.season, m.home, m.away]
        book = fair(closing)
        if book:
            out.append((m, {**p, "book": book, "open": [float(x) for x in opening] if all(opening) else None}))
    return out


def log_loss(rows, name):
    return sum(-math.log(max(p[name][m.outcome], 1e-15)) for m, p in rows) / len(rows)


def bets(rows):
    """Une unité sur chaque issue où chance × cote d'ouverture atteint EDGE."""
    gains = [(p["open"][i] if m.outcome == i else 0) - 1 for m, p in rows if p["open"]
             for i in range(3) if p["poisson"][i] * p["open"][i] >= EDGE]
    return {"n": len(gains), "profit": round(sum(gains), 2), "return": round(sum(gains) / len(gains), 4) if gains else None}


def compare(rows):
    """Écart apparié modèle moins bookmaker : positif = bookmaker meilleur."""
    paired = [(m, {"poisson": p["poisson"], "frequences": p["book"]}) for m, p in rows]
    got = b.metrics(paired, "poisson")
    return {"n": len(rows), "hits": hits(rows, "poisson"), "book_hits": hits(rows, "book"),
            "log_loss": got["log_loss"], "book_log_loss": log_loss(rows, "book"),
            **{k: got[k] for k in ("brier", "delta_brier", "delta_brier_ci95", "delta_log_loss", "delta_log_loss_ci95")},
            "bets": bets(rows)}


def mix(rows, w):
    out = []
    for m, p in rows:
        raw = [x ** w * y ** (1 - w) for x, y in zip(p["poisson"], p["book"])]
        out.append((m, {"poisson": [x / sum(raw) for x in raw], "frequences": p["book"]}))
    return out


def blend(learn, exam):
    grid = [i / 20 for i in range(21)]
    w = min(grid, key=lambda w: (log_loss(mix(learn, w), "poisson"), w))
    got = b.metrics(mix(exam, w), "poisson")
    return {"weight": w, "learn_n": len(learn), "n": len(exam), "log_loss": got["log_loss"],
            "delta_log_loss": got["delta_log_loss"], "delta_log_loss_ci95": got["delta_log_loss_ci95"]}


def run(store):
    require(store.read(UK_EXAM) == (None, None) and store.read(UK_CLAIM) == (None, None), "Examen déjà consommé.")
    require(hashlib.sha256(Path(b.__file__).read_bytes()).hexdigest() == f.MODEL_SHA, "Modèle P0 modifié.")
    require(set(SHA) == set(UK_LEAGUES), "Empreintes des données non figées.")
    history = {code: load(code, store.read(uk_path(code))[0]) for code in UK_LEAGUES}
    here = Path(__file__).parent
    metadata = {"model": "P0", "model_sha256": f.MODEL_SHA, "inputs": SHA, "draws": f.DRAWS, "seed": SEED,
                "exam_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                "rules_sha256": hashlib.sha256((here / "EXAMEN_TURQUIE.md").read_bytes()).hexdigest(),
                "run_id": os.getenv("GITHUB_RUN_ID"), "started_at": datetime.now(timezone.utc).isoformat()}
    store.create(UK_CLAIM, metadata)
    # Aucun calcul de performance avant la création du marqueur.
    found = {code: replay([m for m, _, _ in rows], (LEARN, EXAM)) for code, rows in history.items()}
    result = judge([x for x in found["TSL"] if x[0].season == EXAM])
    learn, exam, leagues = [], [], {}
    for code, rows in history.items():
        both = priced(found[code], rows)
        mine = [x for x in both if x[0].season == EXAM]
        leagues[code] = compare(mine)
        learn += [x for x in both if x[0].season == LEARN]
        exam += mine
    store.create(UK_EXAM, {**metadata, "turkey": result, "bookmakers": {"leagues": leagues, "all": compare(exam), "mix": blend(learn, exam)},
                           "completed_at": datetime.now(timezone.utc).isoformat()})


def main():
    try:
        require(os.getenv("GITHUB_REPOSITORY") == "MuslimTechdkr/value-edge"
                and os.getenv("GITHUB_REF") == "refs/heads/main"
                and os.getenv("GITHUB_EVENT_NAME") == "workflow_dispatch"
                and os.getenv("EXAM_AUTHORIZATION") == AUTH, "Examen non autorisé.")
        run(TurkeyStore(os.environ.pop("VALUE_EDGE_DATA_TOKEN", "").strip()))
        print("Examen de la Turquie terminé. Rapport privé uniquement.")
        return 0
    except ExamError as exc:
        print(str(exc))
        return 1
    except Exception:
        print("Examen indisponible. Aucun contenu privé affiché ; vérifier le marqueur avant toute action.")
        return 1


if __name__ == "__main__":
    sys.exit(main())
