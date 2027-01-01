"""Examen unique du modèle P1 sur les matchs d'août à décembre 2026. Règles : EXAMEN_COTES.md. Rapport privé."""
from dataclasses import replace
from datetime import date, datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import sys
import time

import final_exam as f
import model3b as b
import odds_model as o
import turkey_exam as t
from private_store import PrivateStore, UK_LEAGUES, UK_LIVE, UK_P1_CLAIM, UK_P1_EXAM, uk_current_path, uk_path
from uk_data import PAUSE, UkError, download, parse

require, ExamError = f.require, f.ExamError
SEASON, END = "2026-27", date(2026, 12, 31)
GAIN = .005
SEEDS = {c: 20270110 + i for i, c in enumerate(UK_LEAGUES)}
AUTH = "LANCER EXAMEN COTES"
# Empreinte du modèle, figée avec ses réglages.
MODEL_SHA = "1bab1b01194814ba7d5ac40bc9fc5368beef4e4e9cb3ba55578549e58918df12"
CURRENT = {c: uk_current_path(c) for c in UK_LEAGUES if c != "TSL"}


class OddsStore(PrivateStore):
    def read(self, path):
        require(path in {uk_path(c) for c in UK_LEAGUES} | set(CURRENT.values()) | {UK_LIVE, UK_P1_CLAIM, UK_P1_EXAM},
                "Lecture interdite.")
        return f.PrivateStore._read(self, path)

    def create(self, path, value):
        require(path in set(CURRENT.values()) | {UK_P1_CLAIM, UK_P1_EXAM}, "Écriture interdite.")
        self._write(path, value, None, "Examen du modèle P1 : création unique")


def season_rows(store, code, get, sleep):
    """Saison en cours : la Turquie est déjà relevée, les autres le sont une fois ici."""
    path = UK_LIVE if code == "TSL" else CURRENT[code]
    saved, _ = store.read(path)
    if saved is None:
        require(code != "TSL", "Saison turque absente.")
        rows = parse(code, SEASON, get(f"/mmz4281/2627/{UK_LEAGUES[code]}.csv"), least=50)
        saved = {"schema": 1, "season": SEASON, "league": code, "results": rows,
                 "read": datetime.now(timezone.utc).replace(microsecond=0).isoformat()}
        store.create(path, saved)
        sleep(PAUSE)
    return [r for r in saved["results"] if r.split("|")[1] <= END.isoformat()]


def history(code, data):
    require(isinstance(data, dict) and t.digest(data["rows"]) == t.SHA[code], "Historique absent ou modifié.")
    return data["rows"]


def played(lines):
    return [o.read(x) for x in lines if any(x.split("|")[7:11])]


def score(code, lines):
    """Un championnat : chances de P1, de P0, des fréquences et des bookmakers pour chaque match de l'examen."""
    rows = played(lines)
    keys = [(r.season, r.day, r.home, r.away) for r in rows if r.season == SEASON]
    new = o.walk(rows, keys)
    old = {(m.season, m.day, m.home, m.away): (m, p) for m, p in
           t.replay([b.Match(r.season, r.day, r.home, r.away, r.hg, r.ag) for r in rows], (SEASON,))}
    odds = {(r.season, r.day, r.home, r.away): r.odds for r in rows}
    out = []
    for k in keys:
        m, p = old[k]
        out.append((m, {"P1": new[k][0], "P0": p["poisson"], "frequences": p["frequences"],
                        "book": t.fair(odds[k]) if odds[k] else None}))
    require(out and len(out) == len(keys), "Couverture incomplète.")
    return out


def against(rows, name, other):
    got = b.metrics([(m, {"x": p[name], "frequences": p[other]}) for m, p in rows], "x")
    return {k: got[k] for k in ("n", "log_loss", "brier", "delta_log_loss", "delta_log_loss_ci95", "delta_brier", "delta_brier_ci95")}


def judge(code, rows):
    metrics = b.metrics([(m, {"P1": p["P1"], "frequences": p["frequences"]}) for m, p in rows], "P1")
    f.SEEDS[code + "-P1"] = SEEDS[code]
    cal = f.calibration([p["P1"] for _, p in rows], [m.outcome for m, _ in rows], code + "-P1")
    gates, passed = f.verdict(metrics, cal)
    priced = [x for x in rows if x[1]["book"]]
    return {"n": len(rows), "gates": gates, "passed": passed, "calibration_test": cal, "P1": metrics,
            "hits": {k: t.hits(rows, k) for k in ("P1", "P0", "frequences")},
            "log_loss": {k: t.log_loss(rows, k) for k in ("P1", "P0", "frequences")},
            "priced": {"n": len(priced), "hits": {k: t.hits(priced, k) for k in ("P1", "book")},
                       "log_loss": {k: t.log_loss(priced, k) for k in ("P1", "book")}}}


def run(store, get=download, sleep=time.sleep):
    require(store.read(UK_P1_EXAM) == (None, None) and store.read(UK_P1_CLAIM) == (None, None), "Examen déjà consommé.")
    require(hashlib.sha256(Path(b.__file__).read_bytes()).hexdigest() == f.MODEL_SHA, "Modèle P0 modifié.")
    require(hashlib.sha256(Path(o.__file__).read_bytes()).hexdigest() == MODEL_SHA, "Modèle P1 modifié.")
    lines = {c: history(c, store.read(uk_path(c))[0]) + season_rows(store, c, get, sleep) for c in UK_LEAGUES}
    here = Path(__file__).parent
    metadata = {"model": o.NAME, "model_sha256": MODEL_SHA, "inputs": {c: t.digest(x) for c, x in lines.items()},
                "season": SEASON, "until": END.isoformat(), "seeds": SEEDS, "draws": f.DRAWS,
                "exam_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                "rules_sha256": hashlib.sha256((here / "EXAMEN_COTES.md").read_bytes()).hexdigest(),
                "run_id": os.getenv("GITHUB_RUN_ID"), "started_at": datetime.now(timezone.utc).isoformat()}
    store.create(UK_P1_CLAIM, metadata)
    # Aucun calcul de performance avant la création du marqueur.
    found = {c: score(c, x) for c, x in lines.items()}
    # Même nom de saison partout : les blocs de semaine restent séparés par championnat.
    every = [(replace(m, season=c + m.season), p) for c, rows in found.items() for m, p in rows]
    versus = against(every, "P1", "P0")
    priced = [x for x in every if x[1]["book"]]
    total = {"n": len(every), "P1_P0": versus, "P1_book": against(priced, "P1", "book"),
             "hits": {k: t.hits(every, k) for k in ("P1", "P0", "frequences")},
             "priced": {"n": len(priced), "hits": {k: t.hits(priced, k) for k in ("P1", "book")}},
             "passed": versus["delta_log_loss"] <= -GAIN and versus["delta_log_loss_ci95"][1] < 0}
    store.create(UK_P1_EXAM, {**metadata, "all": total, "leagues": {c: judge(c, rows) for c, rows in found.items()},
                              "completed_at": datetime.now(timezone.utc).isoformat()})


def main():
    try:
        require(os.getenv("GITHUB_REPOSITORY") == "MuslimTechdkr/value-edge"
                and os.getenv("GITHUB_REF") == "refs/heads/main"
                and os.getenv("GITHUB_EVENT_NAME") == "workflow_dispatch"
                and os.getenv("EXAM_AUTHORIZATION") == AUTH, "Examen non autorisé.")
        run(OddsStore(os.environ.pop("VALUE_EDGE_DATA_TOKEN", "").strip()))
        print("Examen du modèle P1 terminé. Rapport privé uniquement.")
        return 0
    except (ExamError, UkError) as exc:
        print(str(exc))
        return 1
    except Exception:
        print("Examen indisponible. Aucun contenu privé affiché ; vérifier le marqueur avant toute action.")
        return 1


if __name__ == "__main__":
    sys.exit(main())
