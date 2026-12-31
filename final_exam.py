"""Examen unique P0, privé, sans publication de prédictions."""
import base64
from datetime import date, datetime, timezone
import hashlib
from itertools import groupby
import json
import math
import os
from pathlib import Path
import random
import re
import sys

import model3b as b
from history3a import REGISTRY
from private_store import PrivateStore, MAX_BYTES

SEASON = "2025-26"
COUNTS = {"PL": 380, "FL1": 305}
TEAMS = {"PL": 20, "FL1": 18}
MODEL_SHA = "4538867d77e9b40f72d45db497cee2cad2bd4ba8b9450f45fc6a6ea99a95245a"
IDENTITY_SHA = "d0c6e057f3ac2f17efef3b64992edc3c53ba8cbd"
IDENTITIES = "history/lot3c-final-identities.json"
CLAIM = "history/lot3c-final-claim.json"
REPORT = "history/lot3c-final-report.json"
DRAWS = 20000
SEEDS = {"PL": 20261231, "FL1": 20261232}
AUTH = "LANCER EXAMEN FINAL 2025/26"
EXCLUSION = ("fd:543", "fd:511")
EXCLUSION_DAY = date(2026, 5, 17)
EXCLUSION_REASON = "Nantes–Toulouse arrêté, score administratif LFP ; exclu sur décision préalable."
FINAL_PATHS = {c: f"history/football-data.org/{SEASON}/{c}.json" for c in COUNTS}
READ_PATHS = set(FINAL_PATHS.values()) | {REGISTRY, IDENTITIES, CLAIM, REPORT} | {
    b.archive_path(c, s) for c in COUNTS for s in b.ALLOWED}


class ExamError(Exception):
    """Message fixe et publiable, jamais de contenu de données."""


def require(ok, message):
    if not ok:
        raise ExamError(message)


class ExamStore(PrivateStore):
    def read(self, path):
        require(path in READ_PATHS, "Lecture interdite.")
        self.verify_private()
        obj = self._request("/contents/" + path + "?ref=main", missing_ok=True)
        if obj is None:
            return None, None
        require(obj.get("type") == "file" and obj.get("path") == path
                and obj.get("encoding") == "base64", "Fichier privé invalide.")
        raw = base64.b64decode("".join(obj["content"].split()), validate=True)
        actual = hashlib.sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest()
        require(len(raw) <= MAX_BYTES and actual == obj.get("sha"), "Empreinte de fichier invalide.")
        return json.loads(raw), actual

    def create(self, path, value):
        require(path in (CLAIM, REPORT), "Écriture interdite.")
        require(self.read(path) == (None, None), "Examen déjà enregistré.")
        # Absence de SHA : création uniquement. GitHub refuse l'écrasement même en cas de course.
        self._write(path, value, None, "Examen final privé 3C : création unique")

    def _read(self, *args):
        raise ExamError("Lecture héritée interdite.")

    def write_latest(self, *args):
        raise ExamError("Écriture héritée interdite.")

    write_season = write_latest


def final_rows(code, data, identity, registry):
    require(data.get("source") == "football-data.org" and data.get("season") == SEASON
            and data.get("league") == code, "Provenance de la saison incorrecte.")
    n = TEAMS[code]
    require(data.get("scheduled_count") == n*(n-1), "Calendrier final incomplet.")
    known = b.source_names(registry, code)
    roster = data["teams"]
    rows = identity["teams"]
    names = {r["fd_id"]: r["fd_name"] for r in rows}
    ids = {r["fd_id"]: r["club_id"] for r in rows}
    require(len(rows) == len(names) == len(set(ids.values())) == n and roster == names,
            "Identités finales incomplètes ou dupliquées.")
    require(all(re.fullmatch(r"fd:[1-9][0-9]*", r["fd_id"]) and
                r["status"] == "verified_roster_and_registry" and
                known.get(r["fd_name"]) == r["club_id"] for r in rows),
            "Correspondance de club non validée.")
    pairs = {(h, a) for h in ids for a in ids if h != a}
    if code == "FL1":
        require(EXCLUSION in pairs, "Identité du match exclu absente.")
        pairs.remove(EXCLUSION)
    seen, fixture_ids, output = set(), set(), []
    for row in data["results"]:
        mid = row["id"]
        require(isinstance(mid, str) and re.fullmatch(r"fd:[1-9][0-9]*", mid)
                and mid not in fixture_ids, "Identifiant de match dupliqué ou invalide.")
        fixture_ids.add(mid)
        pair = tuple(row["teams"])
        dt = datetime.fromisoformat(row["kickoff"].replace("Z", "+00:00"))
        require(dt.tzinfo is not None, "Heure de match sans fuseau.")
        day = dt.astimezone(timezone.utc).date()
        require(date(2025, 7, 1) <= day < date(2026, 7, 1)
                and row["source"] == "football-data.org", "Date ou source finale invalide.")
        score = row["score"]
        require(len(score) == 2 and all(type(g) is int and g >= 0 for g in score),
                "Score final absent ou invalide.")
        if code == "FL1" and pair == EXCLUSION:
            require(day == EXCLUSION_DAY, "Date du match exclu incohérente.")
            require(pair not in seen, "Match exclu dupliqué.")
            seen.add(pair)
            continue
        require(pair in pairs and pair not in seen, "Paire de clubs manquante ou dupliquée.")
        seen.add(pair)
        output.append(b.Match(SEASON, day, ids[pair[0]], ids[pair[1]], *score))
    require(seen - ({EXCLUSION} if code == "FL1" else set()) == pairs
            and len(output) == COUNTS[code], "Effectif final incorrect.")
    return output, fixture_ids


def preflight(store):
    manifest, manifest_sha = store.read(IDENTITIES)
    require(manifest_sha == IDENTITY_SHA and isinstance(manifest, dict)
            and manifest.get("schema") == 1 and manifest.get("season") == SEASON,
            "Registre final non figé.")
    registry, reg_sha = store.read(REGISTRY)
    require(reg_sha == manifest["registry_sha"] and isinstance(registry, list),
            "Registre des clubs modifié.")
    require(set(manifest["leagues"]) == set(COUNTS), "Ligues du registre incorrectes.")
    history, finals, hashes, team_ids, match_ids = {}, {}, {}, set(), set()
    for code, path in FINAL_PATHS.items():
        ident = manifest["leagues"][code]
        data, sha = store.read(path)
        require(sha == ident["archive_blob_sha"] and isinstance(data, dict),
                "Archive finale absente ou modifiée.")
        finals[code], mids = final_rows(code, data, ident, registry)
        tids = set(data["teams"])
        require(not (tids & team_ids or mids & match_ids), "Identifiant interligue dupliqué.")
        team_ids |= tids
        match_ids |= mids
        hashes[path] = sha
    require(len(team_ids) == 38, "Effectif de clubs incorrect.")
    for code in COUNTS:
        history[code] = []
        for season in b.ALLOWED:
            path = b.archive_path(code, season)
            envelope, sha = store.read(path)
            require(envelope is not None and sha is not None, "Archive d'apprentissage absente.")
            ms, _ = b.load_archive(lambda p: envelope if p == path else None, code, season, registry)
            history[code].extend(ms)
            hashes[path] = sha
    return history, finals, {**hashes, IDENTITIES: manifest_sha, REGISTRY: reg_sha}


def replay(history, final):
    require(all(x.season in b.ALLOWED and x.day < b.CUTOFF for x in history)
            and all(x.season == SEASON and b.CUTOFF <= x.day < date(2026, 7, 1)
                    for x in final), "Saison hors périmètre.")
    state = b.State()
    result = []
    for day, group in groupby(sorted(history + final, key=lambda m:(m.day,m.home,m.away)),
                             key=lambda m:m.day):
        ms = list(group)
        season = ms[0].season
        require(all(m.season == season for m in ms), "Saisons concurrentes.")
        state.prepare_day(season, day, {x for m in ms for x in (m.home, m.away)})
        elo = []
        for m in ms:
            elo.append(state.elo_probs(m))
            if season == SEASON:
                result.append((m, {"poisson": b.score_probs(*state.rates(m)),
                                   "frequences": state.baseline()}))
        state.update_day(ms, elo)
    require(len(result) == len(final), "Couverture incomplète.")
    return result


def calibration(probs, outcomes, code):
    n = len(probs)
    require(n > 0 and len(outcomes) == n, "Calibration vide.")
    bins = []
    sums = [0.] * 30
    for p in probs:
        require(len(p) == 3 and all(math.isfinite(x) and 0 <= x <= 1 for x in p)
                and abs(sum(p)-1) < 1e-9, "Probabilités incorrectes.")
        ix = tuple(i*10+min(9,int(p[i]*10)) for i in range(3))
        bins.append(ix)
        for i in range(3):
            sums[ix[i]] += p[i]

    def statistic(ys):
        observed = [0] * 30
        for ix, y in zip(bins, ys):
            observed[ix[y]] += 1
        return max(sum(abs(sums[j]-observed[j]) for j in range(i*10,i*10+10))/n
                   for i in range(3))

    observed = statistic(outcomes)
    rng = random.Random(SEEDS[code])
    simulations = []
    thresholds = [(p[0], p[0]+p[1]) for p in probs]
    for _ in range(DRAWS):
        ys = []
        for a, ab in thresholds:
            u = rng.random()
            ys.append(0 if u < a else 1 if u < ab else 2)
        simulations.append(statistic(ys))
    simulations.sort()
    limit = simulations[math.ceil(.95*DRAWS)-1]
    return {"max_ece": observed, "limit_95": limit, "pass": observed <= limit,
            "draws": DRAWS, "seed": SEEDS[code]}


def verdict(metrics, cal):
    gates = {k: metrics["delta_"+k] < 0 and metrics["delta_"+k+"_ci95"][1] < 0
             for k in ("brier","log_loss")}
    gates["calibration"] = cal["pass"]
    return gates, all(gates.values())


def evaluate(history, finals):
    result = {}
    for code in COUNTS:
        rows = replay(history[code], finals[code])
        metrics = b.metrics(rows, "poisson")
        baseline = b.metrics(rows, "frequences")
        cal = calibration([p["poisson"] for _,p in rows], [m.outcome for m,_ in rows], code)
        gates, passed = verdict(metrics, cal)
        result[code] = {"n": len(rows), "P0": metrics, "baseline": baseline,
                        "calibration_test": cal, "gates": gates, "passed": passed}
    return result


def run(store):
    require(store.read(REPORT) == (None,None) and store.read(CLAIM) == (None,None),
            "Examen déjà consommé ou rapport existant.")
    require(hashlib.sha256(Path(b.__file__).read_bytes()).hexdigest() == MODEL_SHA,
            "Modèle P0 modifié.")
    history, finals, hashes = preflight(store)
    require(store.read(REPORT) == (None,None) and store.read(CLAIM) == (None,None),
            "Examen déjà consommé ou rapport existant.")
    metadata = {"season": SEASON, "model": "P0", "model_sha256": MODEL_SHA,
                "exam_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                "input_blobs": hashes, "run_id": os.getenv("GITHUB_RUN_ID"),
                "started_at": datetime.now(timezone.utc).isoformat()}
    store.create(CLAIM, metadata)
    # Aucun calcul de performance avant le succès de la création atomique.
    result = evaluate(history, finals)
    store.create(REPORT, {**metadata, "leagues": result, "exclusion": EXCLUSION_REASON,
                          "odds": "non disponible", "predictions_published": False,
                          "completed_at": datetime.now(timezone.utc).isoformat()})


def main():
    try:
        require(os.getenv("GITHUB_REPOSITORY") == "MuslimTechdkr/value-edge"
                and os.getenv("GITHUB_REF") == "refs/heads/main"
                and os.getenv("GITHUB_EVENT_NAME") == "workflow_dispatch"
                and os.getenv("EXAM_ENABLED") == "true"
                and os.getenv("EXAM_AUTHORIZATION") == AUTH,
                "Examen non autorisé.")
        run(ExamStore(os.environ.pop("VALUE_EDGE_DATA_TOKEN")))
        print("Examen terminé. Rapport agrégé privé uniquement.")
        return 0
    except ExamError as exc:
        print(str(exc))
        return 1
    except Exception:
        print("Examen indisponible. Aucun contenu privé affiché ; vérifier le marqueur avant toute action.")
        return 1


if __name__ == "__main__":
    sys.exit(main())
