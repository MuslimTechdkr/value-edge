"""Relevé manuel des saisons NBA vers le dépôt privé. Aucun calcul de performance, rien sur le site."""
from datetime import date, datetime, timedelta, timezone
import json
import os
import re
import sys
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, build_opener
from zoneinfo import ZoneInfo

from private_store import NBA_REPORT, NoRedirect, PrivateStore, StorageError, nba_path

SOURCE = "balldontlie.io"
URL = "https://api.balldontlie.io/v1/games?"
SEASONS = tuple(range(2019, 2027))  # année de début ; 2026 est la saison en cours. 2018 refusée au contrôle
CURRENT = 2026
EAST = ZoneInfo("America/New_York")  # le jour de match NBA est le jour américain
SPACING = 13  # secondes entre deux appels : l'offre gratuite en accepte 5 par minute
MAX_CALLS = 170
MAX_PAGES = 18


class NbaError(Exception):
    """Message fixe et publiable, jamais de contenu de réponse."""


class Client:
    def __init__(self, key):
        if not re.fullmatch(r"[A-Za-z0-9._-]{8,200}", key or ""):
            raise NbaError("Clé absente ou format incorrect. Vérifier BALLDONTLIE_API_KEY.")
        self._key, self.calls, self.next_at = key, 0, 0.0
        self.opener = build_opener(NoRedirect)

    def page(self, season, cursor=None, dates=()):
        query = [("seasons[]", season), ("per_page", 100), *dates] + ([("cursor", cursor)] if cursor else [])
        for attempt in range(4):
            if self.calls >= MAX_CALLS:
                raise NbaError("Limite interne d'appels atteinte.")
            time.sleep(max(0, self.next_at - time.monotonic()))
            self.calls += 1
            self.next_at = time.monotonic() + SPACING
            try:
                req = Request(URL + urlencode(query), headers={"Authorization": self._key, "Accept": "application/json",
                                                               "User-Agent": "Value-Edge"})
                with self.opener.open(req, timeout=20) as r:
                    raw = r.read(3_000_001)
                if len(raw) > 3_000_000:
                    raise NbaError("Réponse trop grande.")
                return json.loads(raw)
            except HTTPError as e:
                if e.code in (401, 403):
                    raise NbaError(f"Accès refusé par le fournisseur ({e.code}).") from None
                if e.code != 429 and e.code < 500:
                    raise NbaError(f"Demande refusée par le fournisseur ({e.code}).") from None
                self.next_at = time.monotonic() + 65
            except (URLError, TimeoutError, OSError, ValueError):
                self.next_at = time.monotonic() + 30
        raise NbaError("Fournisseur indisponible.")

    def season(self, season, dates=()):
        games, cursor, seen = [], None, set()
        for _ in range(MAX_PAGES):
            data = self.page(season, cursor, dates)
            games += data["data"]
            cursor = (data.get("meta") or {}).get("next_cursor")
            if not cursor:
                return games
            if cursor in seen:
                raise NbaError("Pagination incohérente.")
            seen.add(cursor)
        raise NbaError("Trop de pages.")


def snapshot(season, games, at):
    """Matchs terminés uniquement, une ligne par match ; les autres sont seulement comptés."""
    teams, rows, ids, waiting, soon, late = {}, [], set(), 0, [], 0
    today = at.astimezone(EAST).date()
    try:
        for g in games:
            if g["season"] != season or type(g["id"]) is not int or g["id"] in ids:
                raise ValueError
            ids.add(g["id"])
            day = date.fromisoformat(g["date"][:10])
            if not date(season, 9, 15) <= day <= date(season + 1, 10, 31):
                raise ValueError
            sides = []
            for key in ("home_team", "visitor_team"):
                t = g[key]
                if type(t["id"]) is not int or not isinstance(t["full_name"], str):
                    raise ValueError
                if teams.setdefault(str(t["id"]), t["full_name"]) != t["full_name"]:
                    raise ValueError
                sides.append(t["id"])
            if sides[0] == sides[1]:
                raise ValueError
            if g["status"] != "Final" or g.get("postponed"):
                waiting += 1
                if not g.get("postponed"):
                    # Match d'un jour passé sans score final : les prévisions du jour attendront.
                    late += today - timedelta(days=3) <= day < today
                    if today <= day <= today + timedelta(days=2) and g.get("datetime"):
                        start = datetime.fromisoformat(g["datetime"].replace("Z", "+00:00")).astimezone(timezone.utc)
                        soon.append("|".join(map(str, (g["id"], day, start.isoformat(), *sides))))
                continue
            score = [g["home_team_score"], g["visitor_team_score"]]
            if (not all(type(s) is int and 40 <= s <= 250 for s in score) or score[0] == score[1]
                    or day > at.date() or type(g["period"]) is not int):
                raise ValueError
            rows.append("|".join(map(str, (g["id"], day, *sides, *score, g["period"], int(bool(g["postseason"])),
                                           (g.get("ist_stage") or "").replace("|", " ")))))
    except (KeyError, TypeError, ValueError, AttributeError):
        raise NbaError("Saison incohérente.") from None
    rows.sort(key=lambda r: (r.split("|")[1], int(r.split("|")[0])))
    return {"source": SOURCE, "season": season, "retrieved_at": at.isoformat(),
            "columns": "id|jour|domicile|exterieur|points_dom|points_ext|periodes|phase_finale|coupe",
            "teams": teams, "not_final": waiting, "late": late, "next": sorted(soon), "rows": rows}


def recent(at):
    """Dix jours passés et trois à venir : deux pages au lieu de quatorze."""
    today = at.astimezone(EAST).date()
    return (("start_date", today - timedelta(days=10)), ("end_date", today + timedelta(days=3)))


def merge(old, new, at):
    """Garde les anciens résultats ; dans la fenêtre relue, le nouveau relevé fait foi."""
    start = recent(at)[0][1].isoformat()
    ids = {r.split("|")[0] for r in new["rows"]}
    rows = [r for r in old["rows"] if r.split("|")[0] not in ids]
    if any(r.split("|")[1] >= start for r in rows):
        raise NbaError("Résultats précédents absents, ancien relevé conservé.")
    rows += new["rows"]
    rows.sort(key=lambda r: (r.split("|")[1], int(r.split("|")[0])))
    return {**new, "teams": {**old["teams"], **new["teams"]}, "rows": rows, "full_at": old["full_at"]}


def summary(data):
    parts = [r.split("|") for r in data["rows"]]
    return {"status": "ok", "teams": len(data["teams"]), "played": len(parts), "not_final": data["not_final"],
            "postseason": sum(p[7] == "1" for p in parts), "cup": sum(bool(p[8]) for p in parts),
            "first": min((p[1] for p in parts), default=None), "last": max((p[1] for p in parts), default=None)}


def run(store, client, secret, at):
    old, sha = store.read_nba(NBA_REPORT)
    report = {"source": SOURCE, "retrieved_at": at.isoformat(), "seasons": dict((old or {}).get("seasons", {}))}
    failed = None
    for season in SEASONS:
        path = nba_path(season)
        kept, kept_sha = store.read_nba(path)
        if kept is not None and season != CURRENT:
            continue  # saison passée déjà relevée : jamais réécrite
        try:
            # Relecture complète une fois par jour, fenêtre courte le reste du temps.
            short = bool(kept) and "full_at" in kept and at - datetime.fromisoformat(kept["full_at"]) < timedelta(hours=20)
            data = snapshot(season, client.season(season, recent(at)) if short else client.season(season), at)
            data = merge(kept, data, at) if short else {**data, "full_at": at.isoformat()}
            if secret in json.dumps(data):
                raise NbaError("Lot refusé.")
            if kept is not None and not {r.split("|")[0] for r in kept["rows"]} <= {r.split("|")[0] for r in data["rows"]}:
                raise NbaError("Résultats précédents absents, ancien relevé conservé.")
            store.write_nba(path, data, kept_sha)
            report["seasons"][str(season)] = summary(data)
        except (NbaError, StorageError) as exc:
            failed = str(exc)
            report["seasons"][str(season)] = {"status": failed}
            if "refus" in failed or "indisponible" in failed or "Limite" in failed:
                break
    store.write_nba(NBA_REPORT, report, sha)
    return failed


def main():
    try:
        key = os.environ.pop("BALLDONTLIE_API_KEY", "").strip()
        failed = run(PrivateStore(os.environ.pop("VALUE_EDGE_DATA_TOKEN", "").strip()), Client(key), key,
                     datetime.now(timezone.utc).replace(microsecond=0))
        print("Relevé NBA incomplet. " + failed if failed else "Relevé NBA terminé. Bilan dans le dépôt privé.")
        return 1 if failed else 0
    except (NbaError, StorageError) as exc:
        print("Relevé NBA impossible. " + str(exc))
        return 1
    except Exception:
        print("Relevé NBA impossible. Aucun détail privé affiché.")
        return 1


if __name__ == "__main__":
    sys.exit(main())
