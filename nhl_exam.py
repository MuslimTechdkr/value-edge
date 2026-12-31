"""Examen NHL unique. Règles : EXAMEN_NHL.md. Rapport privé."""
from datetime import date, datetime, timezone
import hashlib
import os
from pathlib import Path
import sys

import nba_exam as common
import nba_model
import nhl_model as m
from private_store import NHL_CLAIM, NHL_EXAM, PrivateStore, StorageError, nhl_path

require, ExamError = common.require, common.ExamError
# Empreinte de chaque fichier privé, figée avant tout calcul.
SHA = {
    2018: "2893589b070dd8a5134a334a2ac3746f719623f5",
    2019: "195e2e93e8ae00be957e384eb45e0bc404905e56",
    2020: "d2620472ce20733149b14a287ee077fe9d394cba",
    2021: "34356764a1679ff9f2bdaffc7404c86f9554f425",
    2022: "1bba398f31481b5c2f6692c523df2e8dde18fd3d",
    2023: "37b89efca5175d097fb29f025580046ba71d571f",
    2024: "e53eb3be89e2dad43bd88871c79a2c023e647bce",
    2025: "cf8b1b775e403fc573b371459659865fb5979ea0",
    2026: "c06c260c5d83f7099b35fe6e505915c9acd99a6b",
}
EXAM = (2025, 2026)
LAST_DAY = date(2026, 12, 30)
MINIMUM = 1700  # matchs décidés avant les tirs au but, sur les deux saisons
AUTH = "LANCER EXAMEN NHL"


def decided(rows):
    """Matchs décidés dans le jeu, au format commun de l'examen NBA (mêmes conditions, même code)."""
    return [(nba_model.Game(g.season, g.day, g.home, g.away, g.hg, g.ag), p, r) for g, p, r in rows if g.hg != g.ag]


def file_sha(name):
    return hashlib.sha256((Path(__file__).parent / name).read_bytes()).hexdigest()


def run(store):
    require(store.read_nhl(NHL_EXAM) == (None, None) and store.read_nhl(NHL_CLAIM) == (None, None), "Examen déjà consommé.")
    everything = []
    for season, sha in SHA.items():
        data, actual = store.read_nhl(nhl_path(season))
        require(actual == sha and data["season"] == season, "Données NHL modifiées ou absentes.")
        everything += [g for g in m.games(season, data) if g.day <= LAST_DAY]
    count = sum(g.season in EXAM and g.hg != g.ag for g in everything)
    require(count >= MINIMUM, "Effectif d'examen incorrect.")
    meta = {"inputs": {str(k): v for k, v in SHA.items()}, "count": count, "run_id": os.getenv("GITHUB_RUN_ID"),
            **{k: file_sha(f) for k, f in (("model_sha256", "nhl_model.py"), ("exam_sha256", "nhl_exam.py"),
                                          ("rules_sha256", "EXAMEN_NHL.md"))},
            "started_at": datetime.now(timezone.utc).isoformat()}
    store.write_nhl(NHL_CLAIM, meta, None)
    # Aucun calcul de performance avant la création du marqueur.
    rows = decided(m.walk(everything, EXAM)[1])
    result = common.judge(rows)
    seasons = {str(y): {"n": len(q), "hits": sum((p > .5) == (g.hp > g.ap) for g, p, _ in q),
                        "home": sum(g.hp > g.ap for g, _, _ in q)}
               for y in EXAM for q in [[r for r in rows if r[0].season == y]]}
    store.write_nhl(NHL_EXAM, {**meta, **result, "by_season": seasons,
                               "completed_at": datetime.now(timezone.utc).isoformat()}, None)


def main():
    try:
        require(os.getenv("GITHUB_REPOSITORY") == "MuslimTechdkr/value-edge"
                and os.getenv("GITHUB_REF") == "refs/heads/main"
                and os.getenv("GITHUB_EVENT_NAME") == "workflow_dispatch"
                and os.getenv("EXAM_AUTHORIZATION") == AUTH, "Examen non autorisé.")
        run(PrivateStore(os.environ.pop("VALUE_EDGE_DATA_TOKEN", "").strip()))
        print("Examen NHL terminé. Rapport privé uniquement.")
        return 0
    except (ExamError, StorageError) as exc:
        print(str(exc))
        return 1
    except Exception:
        print("Examen NHL indisponible. Aucun contenu privé affiché ; vérifier le marqueur avant toute action.")
        return 1


if __name__ == "__main__":
    sys.exit(main())
