"""Examen unique de P0 sur sept autres ligues. Règles : EXAMEN_LIGUES.md. Rapport privé."""
from collections import Counter
from datetime import date, datetime, timezone
import hashlib
from itertools import groupby
import json
import os
from pathlib import Path
import re
import sys
from urllib.request import Request, build_opener
from zoneinfo import ZoneInfo

import final_exam as f
import model3b as b
from history3a import REV, SOURCE
from private_store import NoRedirect, PrivateStore
from season_store import season_path

require, ExamError = f.require, f.ExamError
EURO = tuple(f"{y}-{(y+1) % 100:02d}" for y in range(2018, 2026))
# fichier OpenFootball, nom, clubs, graine
OPEN = {"PD": ("es.1", 20), "SA": ("it.1", 20), "BL1": ("de.1", 18),
        "PPL": ("pt.1", 18), "DED": ("nl.1", 18), "ELC": ("en.2", 24)}
SEASONS = {**{c: EURO for c in OPEN}, "BSA": ("2023", "2024", "2025", "2026")}
TEAMS = {**{c: v[1] for c, v in OPEN.items()}, "BSA": 20}
SEEDS = {"PD": 20261233, "SA": 20261234, "BL1": 20261235, "PPL": 20261236,
         "DED": 20261237, "ELC": 20261238, "BSA": 20261239}
OFFICIAL = {(c, "2025-26") for c in OPEN} | {("SA", "2024-25")} | {("BSA", s) for s in SEASONS["BSA"]}
STOPPED = {("DED", "2019-20"): 232}
PLAYOFFS = {("ELC", s): 5 for s in ("2021-22", "2022-23", "2023-24", "2024-25")}
ZONES = {"BSA": ZoneInfo("America/Sao_Paulo")}
# Anciens noms de l'archive -> nom actuel. Un club absent de cette liste garde un seul nom.
ALIASES = {
    "PD": {"Atlético Madrid": "Club Atlético de Madrid", "CD Alavés": "Deportivo Alavés",
           "Espanyol Barcelona": "RCD Espanyol de Barcelona", "RC Celta": "RC Celta de Vigo",
           "Rayo Vallecano": "Rayo Vallecano de Madrid", "Real Betis": "Real Betis Balompié",
           "Real Madrid": "Real Madrid CF", "Real Sociedad": "Real Sociedad de Fútbol",
           "Real Valladolid": "Real Valladolid CF"},
    "SA": {"Atalanta": "Atalanta BC", "Bologna FC": "Bologna FC 1909", "Hellas Verona": "Hellas Verona FC",
           "Inter": "FC Internazionale Milano", "Juventus": "Juventus FC", "Lazio Roma": "SS Lazio",
           "Sampdoria": "UC Sampdoria", "Sassuolo Calcio": "US Sassuolo Calcio"},
    "BL1": {"1899 Hoffenheim": "TSG 1899 Hoffenheim", "Bayer Leverkusen": "Bayer 04 Leverkusen",
            "Bayern München": "FC Bayern München", "Bor. Mönchengladbach": "Borussia Mönchengladbach",
            "Werder Bremen": "SV Werder Bremen"},
    "PPL": {"Boavista": "Boavista FC", "GD Estoril": "GD Estoril Praia", "Gil Vicente": "Gil Vicente FC",
            "SL Benfica": "Sport Lisboa e Benfica", "Sporting Braga": "Sporting Clube de Braga",
            "Sporting CP": "Sporting Clube de Portugal", "Vitória Guimarães": "Vitória SC"},
    "DED": {"AZ Alkmaar": "AZ", "FC Twente": "FC Twente '65", "Feyenoord": "Feyenoord Rotterdam",
            "NEC Nijmegen": "NEC", "PSV Eindhoven": "PSV", "Vitesse": "SBV Vitesse",
            "Willem II": "Willem II Tilburg", "sc Heerenveen": "SC Heerenveen"},
    "ELC": {**{n: n + " FC" for n in (
                "Birmingham City", "Blackburn Rovers", "Bristol City", "Cardiff City", "Charlton Athletic",
                "Derby County", "Ipswich Town", "Leeds United", "Luton Town", "Norwich City",
                "Nottingham Forest", "Preston North End", "Queens Park Rangers", "Rotherham United",
                "Sheffield United", "Sheffield Wednesday", "Stoke City", "West Bromwich Albion",
                "Wigan Athletic")},
            **{n: n + " AFC" for n in ("Huddersfield Town", "Hull City", "Swansea City")}},
}
FILES = {c: f"history/leagues/{c}.json" for c in SEASONS}
# Empreinte des données de chaque ligue, figée avant tout calcul de performance.
SHA = {
    "PD": "1049a0c94def23af35ab32ccc2f2db3e478dc0d1b1589b771d080e62402a804f",
    "SA": "2e5957aa7500bccd870655a9a04b8e1d5fe89951eb799b9146736d0471131b5f",
    "BL1": "21cae147d03fc6a389e34d6ab4f25b78b407b0c824b3a3320d6424b3b85dcdb7",
    "PPL": "cfc6f8ed29ab2e10fd4ac7219d0e1d82deeb41bf8043ea85e13713bbde1c9009",
    "DED": "70a7c0d501ac0c85bde996df5b4ba8c4be3b551fddb8aa697bf00a914cd63d5e",
    "ELC": "155fe060965a8e785f4c6165c50ecb393987586ff628a318a0c3918c2bc8e4fa",
    "BSA": "11420b0bea889742be7d376731153ab24faf7a692f95c26f70ad8afda307f4bf",
}
CLAIM, REPORT = "history/leagues/exam-claim.json", "history/leagues/exam-report.json"
AUTH = "LANCER EXAMEN DES LIGUES"


class LeagueStore(PrivateStore):
    """Lecture des saisons officielles ; création, jamais d'écrasement."""
    def read(self, path):
        require(path in OUTPUTS | INPUTS, "Lecture interdite.")
        return f.PrivateStore._read(self, path)

    def create(self, path, value):
        require(path in OUTPUTS, "Écriture interdite.")
        self._write(path, value, None, "Examen des autres ligues : création unique")


OUTPUTS = set(FILES.values()) | {CLAIM, REPORT}
INPUTS = {season_path(c, s) for c, s in OFFICIAL}


def fetch(code, season):
    url = f"https://raw.githubusercontent.com/{SOURCE}/{REV}/{season}/{OPEN[code][0]}.json"
    with build_opener(NoRedirect).open(Request(url, headers={"User-Agent": "Value-Edge"}), timeout=25) as r:
        return json.loads(r.read(2_000_000))


def row(season, day, home, away, score):
    require(home != away and len(score) == 2 and all(type(g) is int and 0 <= g < 30 for g in score),
            "Match ou score invalide.")
    return b.Match(season, day, home, away, *score)


def open_rows(code, season, payload, ids):
    """Archive OpenFootball : clubs par identifiant officiel s'il est connu, sinon par nom."""
    games = []
    for m in payload["matches"]:
        names = [ALIASES[code].get(m[k], m[k]) for k in ("team1", "team2")]
        score = m.get("score") or {}
        require(isinstance(score, dict), "Format de score inattendu.")
        games.append((date.fromisoformat(m["date"]), *(ids.get(n, "of:" + n) for n in names), score.get("ft")))
    games.sort(key=lambda g: g[0])
    kept, extra, pairs = [], [], set()
    for g in games:
        (extra if g[1:3] in pairs else kept).append(g)
        pairs.add(g[1:3])
    require(len(extra) == PLAYOFFS.get((code, season), 0)
            and all(e[0] > kept[-1][0] for e in extra), "Match en double.")
    missing = [g for g in kept if g[3] is None]
    n = TEAMS[code]
    require(len(kept) == n*(n-1) and len(kept) - len(missing) == STOPPED.get((code, season), n*(n-1)),
            "Archive incomplète.")
    return [row(season, *g) for g in kept if g[3] is not None]


def official_rows(code, season, data):
    require(isinstance(data, dict) and (data["source"], data["season"], data["league"]) ==
            ("football-data.org", season, code), "Provenance incorrecte.")
    zone = ZONES.get(code, timezone.utc)
    return [row(season, datetime.fromisoformat(r["kickoff"]).astimezone(zone).date(), *r["teams"], r["score"])
            for r in data["results"]]


def check(code, rows):
    """Contrôle de forme, sans aucun calcul de performance."""
    n, last, latest = TEAMS[code], None, SEASONS[code][-1]
    for season in SEASONS[code]:
        ms = [m for m in rows if m.season == season]
        require(len(ms) == STOPPED.get((code, season), n*(n-1)) and len({(m.home, m.away) for m in ms}) == len(ms)
                and len({k for m in ms for k in (m.home, m.away)}) == n, "Saison incomplète.")
        require(last is None or min(m.day for m in ms) > last, "Saisons qui se chevauchent.")
        last = max(m.day for m in ms)
        if season == latest:
            homes = Counter(m.home for m in ms)
            require(set(homes.values()) == {n-1}, "Calendrier d'examen déséquilibré.")
    require({m.season for m in rows} == set(SEASONS[code]), "Saison inattendue.")


def build(store, code, get=fetch):
    official = {s: store.read(season_path(code, s))[0] for s in SEASONS[code] if (code, s) in OFFICIAL}
    ids = {}
    for data in official.values():
        for ident, name in data["teams"].items():
            require(ids.setdefault(name, ident) == ident, "Club à deux identifiants.")
    rows = []
    for season in SEASONS[code]:
        rows += (official_rows(code, season, official[season]) if season in official
                 else open_rows(code, season, get(code, season), ids))
    rows.sort(key=lambda m: (m.day, m.home, m.away))
    check(code, rows)
    return {"schema": 1, "league": code, "exam_season": SEASONS[code][-1],
            "sources": [f"{SOURCE}@{REV}", "football-data.org"] if code in OPEN else ["football-data.org"],
            "rows": ["|".join(map(str, (m.season, m.day, m.home, m.away, m.hg, m.ag))) for m in rows]}


def digest(data):
    return hashlib.sha256(json.dumps(data, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def load(code, data):
    """Relit un fichier figé ; toute modification est refusée."""
    require(isinstance(data, dict) and digest(data) == SHA.get(code), "Historique de ligue absent ou modifié.")
    out = []
    for line in data["rows"]:
        season, day, home, away, hg, ag = line.split("|")
        out.append(b.Match(season, date.fromisoformat(day), home, away, int(hg), int(ag)))
    return out


def replay(rows, exam_season):
    """Même parcours que le premier examen : la journée est prédite avant la mise à jour."""
    state, result = b.State(), []
    for day, group in groupby(sorted(rows, key=lambda m: (m.day, m.home, m.away)), key=lambda m: m.day):
        ms = list(group)
        require(len({m.season for m in ms}) == 1, "Saisons concurrentes.")
        state.prepare_day(ms[0].season, day, {k for m in ms for k in (m.home, m.away)})
        if ms[0].season == exam_season:
            result += [(m, {"poisson": b.score_probs(*state.rates(m)), "frequences": state.baseline()}) for m in ms]
        state.update_day(ms, [state.elo_probs(m) for m in ms])
    return result


def judge(code, rows):
    n = TEAMS[code]
    result = replay(rows, SEASONS[code][-1])
    require(len(result) == n*(n-1), "Couverture incomplète.")
    f.SEEDS.setdefault(code, SEEDS[code])  # la fonction de calibration figée lit la graine par ligue
    metrics, baseline = b.metrics(result, "poisson"), b.metrics(result, "frequences")
    cal = f.calibration([p["poisson"] for _, p in result], [m.outcome for m, _ in result], code)
    gates, passed = f.verdict(metrics, cal)
    hits = {k: sum(max(range(3), key=lambda i: p[k][i]) == m.outcome for m, p in result)
            for k in ("poisson", "frequences")}
    return {"season": SEASONS[code][-1], "n": len(result), "P0": metrics, "baseline": baseline,
            "calibration_test": cal, "gates": gates, "passed": passed,
            "hits": hits["poisson"], "ref_hits": hits["frequences"]}


def run(store, get=fetch):
    require(store.read(REPORT) == (None, None) and store.read(CLAIM) == (None, None), "Examen déjà consommé.")
    require(hashlib.sha256(Path(b.__file__).read_bytes()).hexdigest() == f.MODEL_SHA, "Modèle P0 modifié.")
    require(set(SHA) == set(SEASONS), "Empreintes des données non figées.")
    history = {}
    for code in SEASONS:
        data = build(store, code, get)
        history[code] = load(code, data)
        saved, _ = store.read(FILES[code])
        if saved is None:
            store.create(FILES[code], data)
        else:
            load(code, saved)
    metadata = {"model": "P0", "model_sha256": f.MODEL_SHA, "inputs": SHA, "draws": f.DRAWS, "seeds": SEEDS,
                "exam_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                "rules_sha256": hashlib.sha256((Path(__file__).parent / "EXAMEN_LIGUES.md").read_bytes()).hexdigest(),
                "run_id": os.getenv("GITHUB_RUN_ID"), "started_at": datetime.now(timezone.utc).isoformat()}
    store.create(CLAIM, metadata)
    # Aucun calcul de performance avant la création du marqueur.
    result = {code: judge(code, rows) for code, rows in history.items()}
    store.create(REPORT, {**metadata, "leagues": result, "completed_at": datetime.now(timezone.utc).isoformat()})


def main():
    try:
        require(os.getenv("GITHUB_REPOSITORY") == "MuslimTechdkr/value-edge"
                and os.getenv("GITHUB_REF") == "refs/heads/main"
                and os.getenv("GITHUB_EVENT_NAME") == "workflow_dispatch"
                and os.getenv("EXAM_AUTHORIZATION") == AUTH, "Examen non autorisé.")
        run(LeagueStore(os.environ.pop("VALUE_EDGE_DATA_TOKEN", "").strip()))
        print("Examen des ligues terminé. Rapport privé uniquement.")
        return 0
    except ExamError as exc:
        print(str(exc))
        return 1
    except Exception:
        print("Examen indisponible. Aucun contenu privé affiché ; vérifier le marqueur avant toute action.")
        return 1


if __name__ == "__main__":
    sys.exit(main())
