"""Lot 3A : archives OpenFootball CC0, contrôle privé, aucun modèle."""
import base64
import hashlib
import json
import os
import re
import sys
from collections import Counter, defaultdict
from datetime import date, datetime, timezone
from urllib.request import Request, build_opener
from private_store import PrivateStore, NoRedirect, MAX_BYTES
from season_store import CURRENT, PRIOR, season_path, freshness, season_status

SOURCE = "openfootball/football.json"
REV = "d2e7f3a19cc33c927bc094a6206e6251475cfa20"
PINNED_BLOBS = {"2018-19:PL":"334909dfb533959f15a6d2bf08a096adcfa7d21f","2018-19:FL1":"35d23884ffc7468eafd832e54e7c2958decf0633","2020-21:FL1":"f7fecceedcfc367bc252caf2de2bab0fd7fc95f4","2020-21:PL":"081509058af75c0c012d64e980dc4fa53720d933","2019-20:PL":"b107b3254c65b1f6fd3f99f6ca12ea2e5085b182","2019-20:FL1":"bdf6dde0982880d1c51bb28e4340f325f84e8e09","2021-22:PL":"5eadd9d91c71d45634f3969192ad908653681b23","2022-23:FL1":"5fae7b79a038f09f1ae982143cdd02dc111eb9f5","2021-22:FL1":"eff96e594a2651be60e09555a5f70aacf2be4716","2023-24:FL1":"a5c5c479bd14c4581931219a41687d9938e4dc1e","2022-23:PL":"0b6230e60d8cd7402810a5f515f6762d8b385b74","2023-24:PL":"f62b11dfaf06cffd1236c2777caebb880a0cfea1","2024-25:FL1":"8bc6ec90c62fa423386ec60473cfa6236419a636","2026-27:FL1":"ac75f05d04f914b95d2e70d7e267fd43c32e5d4f","2025-26:PL":"41e223ee5954e6b634beb4bc70d7188b3183c665","2026-27:PL":"60e281f0fcc51cfca1a901353666a688cf62a8ba","2025-26:FL1":"b6eec1251b125725d32efe85c8a969b68765d26a","2024-25:PL":"504f2e732fbc3c9caeb98e4382b13b094453b840"}
SEASONS = tuple(f"{y}-{(y+1)%100:02d}" for y in range(2018, 2027))
LEAGUES = {"PL": ("en.1.json", "English Premier League"), "FL1": ("fr.1.json", "French Ligue 1")}
COVID = {"2019-20": "perturbation majeure", "2020-21": "restrictions majeures",
         "2021-22": "période de transition à contrôler"}
REPORT = "history/lot3a-audit.json"
ALIASES = "history/team_aliases.json"
REGISTRY = "history/club_registry.json"
PROBE = "history/football-data.org/2025-26/probe.json"
ARCHIVES = {f"history/openfootball/{s}/{c}.json" for s in SEASONS for c in LEAGUES}


class HistoryError(Exception):
    pass


def role(season):
    if season not in SEASONS:
        raise HistoryError("Saison interdite")
    if season == "2026-27":
        return "current"
    if season == "2025-26":
        return "final_holdout"
    return "validation" if season in ("2023-24", "2024-25") else "fit"


def expected(code, season):
    if code == "FL1" and season == "2019-20":
        return 279  # saison arrêtée ; ne pas inventer les 101 rencontres non jouées
    return 306 if code == "FL1" and season >= "2023-24" else 380


class HistoryStore(PrivateStore):
    """Chemins fermés, aucun accès d'écriture au calendrier ni aux alias."""
    def read(self, path):
        if path not in ARCHIVES | {REPORT, ALIASES, REGISTRY, PROBE}:
            raise HistoryError("Chemin historique interdit")
        self.verify_private()
        obj = self._request("/contents/" + path + "?ref=main", missing_ok=True)
        if obj is None:
            return None, None
        try:
            if (obj["type"] != "file" or obj["path"] != path or obj["encoding"] != "base64"
                    or not re.fullmatch(r"[a-f0-9]{40}", obj["sha"])):
                raise ValueError
            raw = base64.b64decode("".join(obj["content"].split()), validate=True)
            if len(raw) > MAX_BYTES:
                raise ValueError
            return json.loads(raw), obj["sha"]
        except (KeyError, TypeError, AttributeError, ValueError):
            raise HistoryError("Archive privée invalide") from None

    def write(self, path, obj, sha):
        if path not in ARCHIVES | {REPORT, PROBE}:
            raise HistoryError("Écriture historique interdite")
        raw = json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode()
        if len(raw) > MAX_BYTES or self._token.encode() in raw:
            raise HistoryError("Taille ou confidentialité du lot invalide")
        self.verify_private()
        payload = {"message": "Lot 3A : archive privée", "branch": "main",
                   "content": base64.b64encode(raw).decode(),
                   "committer": {"name": "Value Edge", "email": "41898282+github-actions[bot]@users.noreply.github.com"}}
        if sha is not None:
            if not re.fullmatch(r"[a-f0-9]{40}", sha):
                raise HistoryError("Version historique invalide")
            payload["sha"] = sha
        self._request("/contents/" + path, "PUT", payload)


def source_read(code, season):
    if code not in LEAGUES or season not in SEASONS:
        raise HistoryError("Source hors périmètre")
    path = f"{season}/{LEAGUES[code][0]}"
    req = Request(f"https://api.github.com/repos/{SOURCE}/contents/{path}?ref={REV}",
                  headers={"Accept": "application/vnd.github+json", "User-Agent": "Value-Edge-3A"})
    # Aucun jeton de données dans les requêtes publiques.
    with build_opener(NoRedirect).open(req, timeout=25) as response:
        raw = response.read(2_000_001)
    if len(raw) > 2_000_000:
        raise HistoryError("Source trop grande")
    meta = json.loads(raw)
    if meta["type"] != "file" or meta["path"] != path or meta["encoding"] != "base64":
        raise HistoryError("Source inattendue")
    blob = base64.b64decode("".join(meta["content"].split()), validate=True)
    actual = hashlib.sha1(b"blob " + str(len(blob)).encode() + b"\0" + blob).hexdigest()
    if meta["sha"] != actual or actual != PINNED_BLOBS[f"{season}:{code}"] or len(blob) > MAX_BYTES:
        raise HistoryError("Empreinte source invalide")
    return {"source": SOURCE, "revision": REV, "path": path,
            "sha256": hashlib.sha256(blob).hexdigest(), "git_blob_sha": actual,
            "source_bytes_b64": base64.b64encode(blob).decode()}


def audit_archive(code, season, envelope, as_of):
    # Décode l'original, vérifie les empreintes avant toute utilisation.
    if (envelope["source"], envelope["revision"], envelope["path"]) != (
            SOURCE, REV, f"{season}/{LEAGUES[code][0]}"):
        raise HistoryError("Provenance non conforme")
    blob = base64.b64decode(envelope["source_bytes_b64"], validate=True)
    if (envelope["git_blob_sha"] != PINNED_BLOBS[f"{season}:{code}"] or
            hashlib.sha256(blob).hexdigest() != envelope["sha256"] or
            hashlib.sha1(b"blob "+str(len(blob)).encode()+b"\0"+blob).hexdigest() != envelope["git_blob_sha"]):
        raise HistoryError("Archive modifiée")
    data = json.loads(blob)
    year = int(season[:4])
    if data.get("name") != f"{LEAGUES[code][1]} {year}/{(year+1)%100:02d}":
        raise HistoryError("Compétition ou saison incohérente")
    rows = data["matches"]
    if not isinstance(rows, list):
        raise HistoryError("Structure archive invalide")
    pairs, names, valid_scores, bad, missing, future = set(), set(), [], 0, 0, 0
    for item in rows:
        try:
            h, a = item["team1"], item["team2"]
            if not all(isinstance(n, str) and n.strip() == n and n for n in (h, a)) or h == a:
                raise ValueError
            d = date.fromisoformat(item["date"])
            # 2019/20 PL repoussée jusqu'en juillet : accepter jusqu'en août de l'année suivante.
            if not date(year, 7, 1) <= d <= date(year+1, 8, 31) or (h, a) in pairs:
                raise ValueError
            pairs.add((h, a))
            names.update((h, a))
            score = item.get("score")
            ft = score.get("ft") if isinstance(score, dict) else None
            if ft is None:
                missing += 1
                continue
            if not isinstance(ft, list) or len(ft) != 2 or not all(type(n) is int and n >= 0 for n in ft):
                raise ValueError
            if d >= as_of:
                future += 1
                continue
            valid_scores.append((d, ft))
        except (KeyError, ValueError, TypeError, AttributeError):
            bad += 1
    exp = expected(code, season)
    full_size = 306 if code == "FL1" and season >= "2023-24" else 380
    team_count = 18 if full_size == 306 else 20
    # Un holdout incomplet est un blocage même si la couverture excède 90 %.
    complete = (len(valid_scores) == exp and bad == 0 and future == 0
                and len(names) == team_count and len(pairs) == full_size)
    # Pour l'examen final, aucune statistique de résultat ne sort du contrôle de qualité.
    out = {"role": role(season), "covid": COVID.get(season), "expected_played": exp,
           "scheduled": len(rows), "played": len(valid_scores), "unscored": missing,
           "invalid_or_duplicate": bad, "future_or_same_day_scores_excluded": future,
           "complete": complete, "team_count": len(names)}
    if role(season) == "fit":
        n = len(valid_scores)
        days = sorted({d for d, _ in valid_scores})
        out["descriptive_only"] = {"mean_total_goals": sum(sum(v) for _, v in valid_scores)/n if n else None,
            "home_win_rate": sum(v[0]>v[1] for _, v in valid_scores)/n if n else None,
            "longest_gap_days": max(((b-a).days for a,b in zip(days, days[1:])), default=None)}
    if role(season) == "current":
        out.update(freshness(max((d.isoformat() for d, _ in valid_scores), default=None), as_of))
    return out, names


def valid_review_date(value, as_of):
    try:
        return date.fromisoformat(value) <= as_of
    except (TypeError, ValueError):
        return False


def covid_comparison(seasons):
    baseline = seasons.get("2018-19", {}).get("descriptive_only", {})
    result = {}
    for season in COVID:
        stats = seasons.get(season, {}).get("descriptive_only", {})
        result[season] = {key: stats[key] - baseline[key] if
                          stats.get(key) is not None and baseline.get(key) is not None else None
                          for key in ("home_win_rate", "mean_total_goals", "longest_gap_days")}
    return result


def identity_report(names, latest, aliases, as_of, season_rosters=None):
    # Correspondances littérales = candidats, jamais preuve. Un alias est accepté seulement
    # si une personne a fourni deux références explicites ; absence du calendrier non bloquante.
    index = defaultdict(set)
    verified_ids = defaultdict(set)
    for code in LEAGUES:
        for match in latest.get("leagues", {}).get(code, {}).get("matches", []):
            for team in match.get("teams", []):
                n, ident = team.get("name"), team.get("id")
                if isinstance(n, str) and isinstance(ident, str) and re.fullmatch(r"fd:[0-9]+", ident):
                    index[(code, n)].add(ident)
                    verified_ids[(code, ident)].add(n)
    for code, roster in (season_rosters or {}).items():
        for ident, n in roster.items():
            if isinstance(n, str) and isinstance(ident, str) and re.fullmatch(r"fd:[0-9]+", ident):
                index[(code, n)].add(ident)
                verified_ids[(code, ident)].add(n)
    aliases = aliases if isinstance(aliases, list) else []
    rules = defaultdict(list)
    for a in aliases:
        if isinstance(a, dict) and a.get("league") in LEAGUES and isinstance(a.get("source_name"), str):
            rules[(a["league"], a["source_name"])].append(a)
    results = {}
    for code in LEAGUES:
        items = []
        for name in sorted(names[code]):
            candidate = sorted(index[(code, name)])
            rule = rules[(code, name)]
            entry = {"source_name": name, "exact_candidates": candidate, "status": "unresolved"}
            if len(rule) == 1:
                a = rule[0]
                ident = a.get("fd_id")
                if (a.get("confirmed") is True and isinstance(ident, str)
                    and isinstance(a.get("fd_name"), str) and bool(a["fd_name"].strip())
                    and bool(re.fullmatch(r"fd:[0-9]+", ident))
                    and (not verified_ids[(code, ident)] or a["fd_name"] in verified_ids[(code, ident)])
                    and isinstance(a.get("source_evidence"), str)
                    and a["source_evidence"].startswith("https://github.com/openfootball/")
                    and isinstance(a.get("fd_evidence"), str)
                    and a["fd_evidence"] == "https://api.football-data.org/v4/teams/" + ident.removeprefix("fd:")
                    and valid_review_date(a.get("checked_on"), as_of)):
                    entry.update(status="manual_confirmation_recorded", fd_id=ident)
            items.append(entry)
        results[code] = items
    return results


def validate_registry(registry, by_season):
    """Table explicite ; jamais deux identités internes pour un nom ou un club fournisseur."""
    if not isinstance(registry, list):
        raise HistoryError("Table de clubs absente")
    indexes, club_ids, provider_ids = {}, set(), set()
    for entry in registry:
        code, ident, names = entry["league"], entry["club_id"], entry["source_names"]
        if (code not in LEAGUES or not isinstance(ident, str) or
                not re.fullmatch(r"ve:"+code+r":[0-9]{3}", ident) or ident in club_ids
                or not isinstance(names, list) or not names):
            raise HistoryError("Identité interne invalide ou en double")
        club_ids.add(ident)
        provider = entry.get("fd_id")
        if provider is not None:
            if not isinstance(provider, str) or not re.fullmatch(r"fd:[0-9]+", provider) or provider in provider_ids:
                raise HistoryError("Un club fournisseur compte deux fois")
            provider_ids.add(provider)
        for name in names:
            if not isinstance(name, str) or not name or (code, name) in indexes:
                raise HistoryError("Un nom de club compte deux fois")
            indexes[(code, name)] = ident
    for (code, season), names in by_season.items():
        if any((code, n) not in indexes for n in names):
            raise HistoryError("Club absent de la table")
        ids = [indexes[(code, n)] for n in names]
        if len(set(ids)) != len(ids):
            raise HistoryError("Un club compte deux fois dans la même saison")
    return {"valid_structure": True, "clubs": len(club_ids),
            "pending_alias_groups": sum(len(r["source_names"]) > 1 and r.get("status") != "approved" for r in registry),
            "all_cross_source_ids_confirmed": False}


def run(store, as_of):
    report = {"lot": "3A", "as_of": as_of.isoformat(), "revision": REV, "leagues": {},
              "odds_status": "not_imported_permission_pending", "model_status": "not_started",
              "ready_for_final": False}
    names = defaultdict(set)
    by_season = {}
    # Lecture du calendrier actuel uniquement pour les identités. Pas de données vers les logs.
    latest, _ = store.read_latest()
    aliases, _ = store.read(ALIASES)
    registry, _ = store.read(REGISTRY)
    probe, _ = store.read(PROBE)
    report["previous_season_probe"] = probe
    rosters = defaultdict(dict)
    report["current_football_data"] = {}
    report["previous_football_data"] = {}
    for code in LEAGUES:
        current, _ = store.read_season(season_path(code, CURRENT))
        previous, _ = store.read_season(season_path(code, PRIOR))
        for data in (previous, current):
            if data:
                rosters[code].update(data["teams"])
        report["current_football_data"][code] = season_status(current, as_of)
        report["previous_football_data"][code] = {"source": "football-data.org",
            "available": previous is not None, "played": len(previous["results"]) if previous else None,
            "complete": bool(previous and len(previous["results"]) == expected(code, PRIOR)),
            "combined_with_openfootball": False}
        report["leagues"][code] = {}
        for season in SEASONS:
            path = f"history/openfootball/{season}/{code}.json"
            try:
                old, version = store.read(path)
                envelope = old if old is not None else source_read(code, season)
                info, season_names = audit_archive(code, season, envelope, as_of)
                if old is None:
                    store.write(path, envelope, version)
                names[code].update(season_names)
                by_season[(code, season)] = season_names
                report["leagues"][code][season] = info
            except Exception:
                # Erreurs privées catégorielles, aucune donnée ni traceback public.
                report["leagues"][code][season] = {"role": role(season), "complete": False,
                                                  "error": "archive_indisponible_ou_invalide"}
    try:
        report["club_registry"] = validate_registry(registry, by_season)
    except (HistoryError, KeyError, TypeError, ValueError):
        report["club_registry"] = {"valid_structure": False, "error": "table_absente_ou_invalide"}
    report["identity_review"] = identity_report(names, latest or {}, aliases, as_of, rosters)
    report["covid_comparison_vs_2018_19"] = {c: covid_comparison(report["leagues"][c]) for c in LEAGUES}
    report["holdout_complete"] = {c: report["leagues"][c]["2025-26"]["complete"] for c in LEAGUES}
    # Lot 3A ne peut jamais autoriser l'examen final ou la publication d'un modèle.
    _, version = store.read(REPORT)
    store.write(REPORT, report, version)
    return (not all(report["leagues"][c][s]["complete"] for c in LEAGUES for s in SEASONS[:-1])
            or not report["club_registry"]["valid_structure"]
            or any(v["stale"] for v in report["current_football_data"].values()))


def main():
    try:
        store = HistoryStore(os.environ["VALUE_EDGE_DATA_TOKEN"].strip())
        incomplete = run(store, datetime.now(timezone.utc).date())
        print("Lot 3A : rapport privé enregistré.")
        if incomplete:
            print("Lot 3A : archives historiques incomplètes, voir le rapport privé.")
            return 1
        print("Lot 3A : contrôle structurel terminé, revue des identités requise.")
        return 0
    except Exception:
        print("Lot 3A : échec de stockage ou de contrôle. Aucun détail privé publié.")
        return 1


if __name__ == "__main__":
    sys.exit(main())

