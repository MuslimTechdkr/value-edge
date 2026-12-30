"""Calendrier privé. Exécution à la demande dans GitHub Actions uniquement."""
import csv
import json
import os
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, Request, build_opener
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent
LATEST = ROOT / 'data/latest.json'
DAKAR = ZoneInfo("Africa/Dakar")
with (ROOT / "leagues.csv").open(encoding="utf-8") as stream:
    LEAGUES = {r["code_org"]: r["competition"] for r in csv.DictReader(stream)}
STATES = {"SCHEDULED": "Horaire à confirmer", "TIMED": "Programmé",
          "IN_PLAY": "En cours", "PAUSED": "Pause", "FINISHED": "Terminé",
          "CANCELLED": "Annulé", "POSTPONED": "Reporté", "SUSPENDED": "Suspendu",
          "AWARDED": "Attribué"}
EMPTY_TR = "calendrier non disponible"


def now():
    return datetime.now(DAKAR).replace(microsecond=0)


def stamp(value):
    if not isinstance(value, str):
        return None
    try:
        d = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return d.astimezone(DAKAR) if d.tzinfo else None
    except ValueError:
        return None


class FeedError(Exception):
    pass


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


class Client:
    def __init__(self, key):
        if not key or not key.isascii() or not key.isalnum():
            raise FeedError("Clé absente ou format incorrect. Vérifier FOOTBALL_DATA_API_KEY.")
        self._key = key
        self.calls = 0
        self.next_at = 0
        self.retries = 4
        self.opener = build_opener(NoRedirect)

    def read(self, suffix):
        if suffix != "" and suffix not in {
            f"/{c}/{resource}" for c in LEAGUES if c != "TSL"
            for resource in ("matches", "standings")
        }:
            raise FeedError("Ressource non autorisée")
        url = "https://api.football-data.org/v4/competitions" + suffix
        for attempt in range(3):
            if self.calls >= 23:
                raise FeedError("Quota interne atteint")
            time.sleep(max(0, self.next_at - time.monotonic()))
            self.calls += 1
            self.next_at = time.monotonic() + 8
            req = Request(url, headers={"X-Auth-Token": self._key, "Accept": "application/json"})
            try:
                with self.opener.open(req, timeout=12) as response:
                    raw = response.read(6000001)
                if len(raw) > 6000000:
                    raise FeedError("Réponse trop grande")
                obj = json.loads(raw)
                if not isinstance(obj, dict) or "errorCode" in obj:
                    raise FeedError("Réponse API inattendue")
                return obj
            except HTTPError as e:
                if e.code == 401:
                    raise FeedError("Authentification refusée (401)") from None
                if e.code == 429:
                    raise FeedError("Limite fournisseur atteinte (429)") from None
                if e.code < 500:
                    raise FeedError(f"Accès indisponible ({e.code})") from None
            except (URLError, TimeoutError, OSError, ValueError):
                pass
            if self.retries <= 0 or attempt == 2:
                break
            self.retries -= 1
            self.next_at = max(self.next_at, time.monotonic() + 8 * (attempt + 1))
        raise FeedError("Fournisseur indisponible")


def team_key(team):
    return "fd:" + str(team["id"]) if type(team.get("id")) is int else None


def standings(payload):
    result = {}
    for group in payload.get("standings") or []:
        if group.get("type") != "TOTAL":
            continue
        for row in group.get("table", []):
            key = team_key(row["team"])
            if key:
                result[key] = {f: row.get(f) for f in ("position", "points", "playedGames")}
    return result


def window(matches, code, day, ranks):
    """On conserve seulement le jour demandé et les six jours suivants."""
    items, seen = [], set()
    for raw in matches:
        dt = stamp(raw.get("utcDate"))
        if not dt or not day <= dt.date() < day + timedelta(days=7):
            continue
        if raw.get("competition", {}).get("code") != code:
            raise FeedError("Compétition incohérente")
        mid = raw.get("id")
        if type(mid) is not int or mid in seen:
            raise FeedError("Identifiant de match absent ou en double")
        seen.add(mid)
        sides = []
        for field in ("homeTeam", "awayTeam"):
            team = raw.get(field) or {}
            key = team_key(team)
            sides.append(dict(id=key, name=team.get("name"), rank=ranks.get(key, {})))
        if sides[0]["id"] and sides[0]["id"] == sides[1]["id"]:
            raise FeedError("Identités incompatibles")
        status = raw.get("status")
        score = (raw.get("score") or {}).get("fullTime") or {}
        final = [score.get("home"), score.get("away")]
        if status != "FINISHED" or not all(type(n) is int and n >= 0 for n in final):
            final = None
        referees = [r.get("name") for r in raw.get("referees") or []
                    if r.get("type") == "REFEREE" and r.get("name")]
        items.append(dict(id=f"fd:{mid}", code=code, day=dt.date().isoformat(),
                          time=dt.strftime("%H:%M") if status in
                          ("TIMED", "FINISHED", "IN_PLAY", "PAUSED") else None,
                          status=STATES.get(status, "non disponible"), teams=sides,
                          matchday=raw.get("matchday"), score=final,
                          updated=raw.get("lastUpdated") if stamp(raw.get("lastUpdated")) else None,
                          referee=next(iter(referees), None)))
    return sorted(items, key=lambda x: (x["day"], x["time"] or "99:99"))


def turkey(day):
    # Aucune heure déduite d'un fichier incomplet. Seules des affiches validées
    # dans le dépôt privé, avec provenance officielle, peuvent être incluses.
    path = ROOT / "data/turkey_confirmed.json"
    result = {"state": EMPTY_TR, "matches": [], "read": None}
    if not path.exists():
        return result
    for r in json.loads(path.read_text(encoding="utf-8")):
        dt, checked = stamp(r.get("kickoff")), stamp(r.get("checked"))
        from urllib.parse import urlsplit
        src = urlsplit(r.get("source", ""))
        if (r.get("confirmed") is not True or not dt or not checked or
                src.scheme != "https" or src.netloc not in {"www.tff.org", "tff.org"}
                or not src.path.strip("/") or not timedelta(0) <= now()-checked <= timedelta(hours=24)
                or not day <= dt.date() < day + timedelta(days=7)):
            continue
        if not all(isinstance(r.get(k), str) and r[k].strip() for k in
                   ("event_id", "home", "away", "home_id", "away_id")):
            continue
        if r["home_id"] == r["away_id"]:
            continue
        result["matches"].append(dict(id="tff:"+r["event_id"], code="TSL",
            day=dt.date().isoformat(), time=dt.strftime("%H:%M"), status="Date confirmée",
            teams=[dict(id="tff:"+r[k+"_id"], name=r[k], rank={}) for k in ("home","away")],
            matchday=None, score=None, updated=None, referee=None, source=r["source"], read=r["checked"]))
    if result["matches"]:
        result["state"] = "Confirmations partielles"
    return result


def collect(client):
    today = now().date()
    catalog = {c["code"]: c for c in client.read("")["competitions"]}
    result = {}
    warnings = []
    good = 0
    for code in LEAGUES:
        if code == "TSL":
            result[code] = turkey(today)
            continue
        entry = {"state": "Indisponible", "read": None, "matches": []}
        result[code] = entry
        c = catalog.get(code) or {}
        try:
            if c.get("plan") not in (None, "TIER_ONE") or not c:
                raise FeedError("Accès gratuit à vérifier")
            season = c.get("currentSeason") or {}
            if season.get("endDate") and season["endDate"] < today.isoformat():
                entry.update(state="Intersaison", read=now().isoformat())
                continue
            payload = client.read(f"/{code}/matches")
            read_at = now().isoformat()
            if not isinstance(payload.get("matches"), list) or not payload["matches"]:
                raise FeedError("Saison sans calendrier exploitable")
            good += 1
            ranks = {}
            try:
                ranks = standings(client.read(f"/{code}/standings"))
                if not ranks:
                    warnings.append(code+" · classement non disponible")
                else:
                    entry["rank_read"] = now().isoformat()
            except FeedError as e:
                if "(429)" in str(e) or "(401)" in str(e):
                    raise
                warnings.append(f"{code} · classement · {e}")
            entries = window(payload["matches"], code, today, ranks)
            entry.update(matches=entries, read=read_at, state="Calendrier reçu")
        except FeedError as e:
            if "(429)" in str(e) or "(401)" in str(e):
                raise
            warnings.append(f"{code} · {e}")
    if not good or today != now().date():
        raise FeedError("Lot inutilisable. Vérifier la clé, la date et l’accès gratuit.")
    return dict(day=today.isoformat(), created=now().isoformat(), leagues=result,
                warnings=warnings, requests=client.calls)


def main():
    batch = collect(Client(os.getenv("FOOTBALL_DATA_API_KEY", "").strip()))
    summary = ["## Value Edge · calendrier de Dakar", f"{batch['requests']} appels effectués",
               "", "| Ligue | État | Matchs sur 7 jours |", "|---|---|---:|"]
    for code, entry in batch["leagues"].items():
        summary.append(f"|{LEAGUES[code]}|{entry['state']}|{len(entry['matches'])}|")
    summary.extend([""]+batch["warnings"])
    print("\n".join(summary))
    if os.getenv("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as f:
            print("\n".join(summary), file=f)
    if batch["warnings"] and os.getenv("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a") as f:
            print("partial=true", file=f)
    LATEST.parent.mkdir(exist_ok=True)
    tmp = LATEST.with_suffix(".tmp")
    tmp.write_text(json.dumps(batch, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
    tmp.replace(LATEST)


if __name__ == "__main__":
    try:
        main()
    except FeedError as exc:
        sys.exit(str(exc))
    except Exception:
        sys.exit("Format ou connexion inattendu. Aucune donnée sensible journalisée.")
