"""Contrôle des saisons football-data.org, sans réseau ni stockage public."""
from datetime import date, datetime, timedelta

CODES = {"PL": 20, "FL1": 18, "PD": 20, "SA": 20, "BL1": 18, "PPL": 18, "DED": 18, "ELC": 24}
# Saisons antérieures relevées une fois, à la demande. PL et FL1 2025/26 n'y figurent
# pas : leurs fichiers sont figés par l'examen final et ne doivent plus être réécrits.
BACKFILL = [(c, "2025-26") for c in ("PD", "SA", "BL1", "PPL", "DED", "ELC")] + [("SA", "2024-25")] \
    + [("BSA", y) for y in ("2026", "2025", "2024", "2023")]
OTHER_CLUBS = {"BSA": 20}  # relevé passé seulement, pas de saison en cours
SOURCE = "football-data.org"
CURRENT = "2026-27"
PRIOR = "2025-26"
STALE = timedelta(days=14)  # seuil opérationnel de fraîcheur, pas une note de confiance


class SeasonError(Exception):
    """Messages fixes uniquement."""


def clubs(code):
    return CODES[code] if code in CODES else OTHER_CLUBS[code]


def season_path(code, season):
    if not (code in CODES and season in (CURRENT, PRIOR) or (code, season) in BACKFILL):
        raise SeasonError("Saison hors périmètre")
    return f"history/football-data.org/{season}/{code}.json"


def parse_time(value):
    d = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if d.tzinfo is None:
        raise ValueError
    return d


def snapshot(code, season, payload, at):
    """Ne conserve que les résultats FINISHED passés, avec identifiants et provenance."""
    season_path(code, season)
    y = int(season[:4])
    # Saison européenne à cheval sur deux années, ou saison civile (Brésil).
    first, last = ((date(y, 7, 1), date(y+1, 8, 31)) if "-" in season else (date(y, 1, 1), date(y+1, 3, 31)))
    teams, results, pairs, ids = {}, [], set(), set()
    try:
        for raw in payload["matches"]:
            if raw.get("stage", "REGULAR_SEASON") != "REGULAR_SEASON":
                continue  # barrages et phases finales : hors championnat
            if raw["competition"]["code"] != code or int(raw["season"]["startDate"][:4]) != y:
                raise ValueError
            dt = parse_time(raw["utcDate"])
            if not first <= dt.date() <= last:
                raise ValueError
            mid = raw["id"]
            if type(mid) is not int or mid <= 0 or mid in ids:
                raise ValueError
            ids.add(mid)
            sides = []
            for key in ("homeTeam", "awayTeam"):
                t = raw[key]
                if type(t["id"]) is not int or t["id"] <= 0 or not isinstance(t["name"], str) or not t["name"].strip():
                    raise ValueError
                ident = "fd:" + str(t["id"])
                if ident in teams and teams[ident] != t["name"]:
                    raise ValueError
                teams[ident] = t["name"]
                sides.append(ident)
            pair = tuple(sides)
            if pair[0] == pair[1] or pair in pairs:
                raise ValueError
            pairs.add(pair)
            if raw["status"] != "FINISHED":
                continue
            ft = raw["score"]["fullTime"]
            score = [ft["home"], ft["away"]]
            if dt >= at or not all(type(n) is int and n >= 0 for n in score):
                raise ValueError
            results.append({"id": "fd:"+str(mid), "teams": sides, "kickoff": dt.isoformat(),
                            "score": score, "source": SOURCE, "updated": raw.get("lastUpdated")})
        n = clubs(code)
        if len(teams) != n or len(pairs) != n*(n-1):
            raise ValueError
    except (KeyError, TypeError, ValueError, AttributeError, IndexError):
        raise SeasonError("Saison incomplète ou incohérente") from None
    return {"source": SOURCE, "season": season, "league": code, "retrieved_at": at.isoformat(),
            "endpoint": f"https://api.football-data.org/v4/competitions/{code}/matches"
                        + ("" if season == CURRENT else f"?season={y}"),
            "teams": teams, "scheduled_count": len(pairs), "results": results}


def ensure_no_loss(old, new):
    if old is not None:
        if (old.get("source"),old.get("season"),old.get("league")) != (new["source"],new["season"],new["league"]):
            raise SeasonError("Provenance incompatible")
        if not {r["id"] for r in old["results"]} <= {r["id"] for r in new["results"]}:
            raise SeasonError("Résultats précédents absents, ancien relevé conservé")


def freshness(last, as_of):
    try:
        gap = (as_of - date.fromisoformat(last)).days
        return {"last_scored_date": last, "age_days": gap, "stale": gap < 0 or gap > STALE.days}
    except (ValueError, TypeError):
        return {"last_scored_date": None, "age_days": None, "stale": True}


def season_status(data, as_of):
    if data is None:
        return {"source": SOURCE, "available": False, "stale": True}
    results = data["results"]
    last = max((r["kickoff"][:10] for r in results if r["kickoff"][:10] < as_of.isoformat()), default=None)
    return {"source": SOURCE, "available": True, "played": len(results),
            "retrieved_at": data["retrieved_at"], **freshness(last, as_of)}
