"""Calendrier à usage personnel, dépôt public. Exécution toutes les deux heures ou à la demande dans GitHub Actions uniquement."""
import csv
import json
import os
import sys
import time
from datetime import datetime, timedelta
from html import escape
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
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
        self.next_at = time.monotonic() + 8  # Espacer également deux lots consécutifs.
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
    items, seen = [], {}
    for raw in matches:
        dt = stamp(raw.get("utcDate"))
        if not dt:
            raise FeedError("Date de match invalide")
        if not day <= dt.date() < day + timedelta(days=7):
            continue
        if raw.get("competition", {}).get("code") != code:
            raise FeedError("Compétition incohérente")
        mid = raw.get("id")
        if mid in seen and seen[mid] == raw:
            continue
        if type(mid) is not int or mid in seen:
            raise FeedError("Identifiant de match absent ou en double")
        seen[mid] = raw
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


def trusted_tff(url, verified, at):
    if not isinstance(url, str) or not verified:
        return False
    try:
        src = urlsplit(url)
    except ValueError:
        return False
    return (src.scheme == "https" and src.netloc in {"www.tff.org", "tff.org"}
            and bool(src.path.strip("/"))
            and timedelta(0) <= at-verified <= timedelta(hours=24))


def unique_events(items):
    by_id, by_pair = {}, {}
    for m in items:
        pair = (m["code"], m["day"], *(t["id"] or t["name"] for t in m["teams"]))
        if m["id"] in by_id and by_id[m["id"]] != m:
            raise FeedError("Horaires ou identités en conflit")
        if all(pair[2:]) and pair in by_pair and by_pair[pair] != m["id"]:
            raise FeedError("Deux identifiants pour la même affiche")
        by_id[m["id"]] = m
        by_pair[pair] = m["id"]
    return list(by_id.values())


def visible_turkey(events, at):
    return unique_events([m for m in events if m.get("confirmed") is True
                          and m.get("time") and m.get("code") == "TSL"
                          and trusted_tff(m.get("source"), stamp(m.get("read")), at)])


def turkey(day):
    # Aucune heure déduite d'un fichier incomplet. Seules des affiches validées
    # dans le fichier de confirmations, avec provenance officielle, peuvent être incluses.
    path = ROOT / "data/turkey_confirmed.json"
    result = {"state": EMPTY_TR, "matches": [], "read": None}
    if not path.exists():
        return result
    records = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(records, list):
        raise FeedError("Format turc invalide")
    for r in records:
        dt, checked = stamp(r.get("kickoff")), stamp(r.get("checked"))
        if (r.get("confirmed") is not True or not dt
                or not trusted_tff(r.get("source"), checked, now())
                or not day <= dt.date() < day + timedelta(days=7)):
            continue
        if not all(isinstance(r.get(k), str) and r[k].strip() for k in
                   ("event_id", "home", "away", "home_id", "away_id")):
            continue
        if r["home_id"].strip() == r["away_id"].strip():
            continue
        result["matches"].append(dict(id="tff:"+r["event_id"], code="TSL",
            day=dt.date().isoformat(), time=dt.strftime("%H:%M"), status="Date confirmée",
            teams=[dict(id="tff:"+r[k+"_id"], name=r[k], rank={}) for k in ("home","away")],
            matchday=None, score=None, updated=None, referee=None, source=r["source"], read=r["checked"], confirmed=True))
    if result["matches"]:
        result["matches"] = visible_turkey(result["matches"], now())
        result["read"] = max(stamp(m["read"]) for m in result["matches"]).isoformat()
        result["state"] = "Confirmations partielles"
    return result


def cached_leagues():
    if not LATEST.exists():
        return {}
    try:
        saved = json.loads(LATEST.read_text(encoding="utf-8"))
        if set(saved["leagues"]) != set(LEAGUES):
            raise FeedError("Cache incomplet, vérifier le dernier lot")
        return saved["leagues"]
    except (KeyError, TypeError, OSError, ValueError):
        raise FeedError("Cache illisible, fichier conservé") from None


# Inférieur aux 2 h entre deux lancements : un lancement retardé par GitHub
# ne doit pas faire sauter la mise à jour suivante.
REUSE = timedelta(minutes=30)


def fresh(entry, at):
    read = stamp(entry.get("read"))
    return bool(read and entry.get("state") in ("Calendrier reçu", "Intersaison")
                and not entry.get("stale") and not entry.get("rank_error")
                and read.date() == at.date()
                and timedelta(0) <= at-read < REUSE
                and (at.hour < 6 or read.hour >= 6))


def backup(code, old, reason, warnings):
    if stamp(old.get("read")):
        warnings.append(f"{code} · {reason} · ancien relevé conservé")
        return dict(old, stale=True)
    warnings.append(f"{code} · {reason}")
    return {"state": "Indisponible", "read": None, "matches": []}


def read_league(client, code, info, day, old, warnings):
    if not info or info.get("plan") not in (None, "TIER_ONE"):
        raise FeedError("Accès gratuit à vérifier")
    season = info.get("currentSeason") or {}
    if season.get("endDate") and season["endDate"] < day.isoformat():
        return dict(state="Intersaison", read=now().isoformat(), matches=[])
    payload = client.read(f"/{code}/matches")
    if not isinstance(payload.get("matches"), list) or not payload["matches"]:
        raise FeedError("Saison sans calendrier exploitable")
    entry = dict(read=now().isoformat(), state="Calendrier reçu", matches=[])
    try:
        ranks = standings(client.read(f"/{code}/standings"))
        if not ranks:
            raise FeedError("non disponible")
        entry["rank_read"] = now().isoformat()
    except (FeedError, KeyError, AttributeError, ValueError, TypeError) as error:
        if isinstance(error, FeedError) and ("(429)" in str(error) or "(401)" in str(error)):
            raise
        entry["rank_error"] = True
        entry["rank_read"] = old.get("rank_read")
        ranks = {t["id"]: t["rank"] for m in old.get("matches", []) for t in m["teams"]
                 if t.get("id") and t.get("rank") and stamp(entry["rank_read"])}
        reason = str(error) if isinstance(error, FeedError) else "format invalide"
        warnings.append(f"{code} · classement · {reason}" + (" · ancien relevé" if ranks else ""))
    entry["matches"] = unique_events(window(payload["matches"], code, day, ranks))
    return entry


def collect(client, previous=None):
    at = now()
    today = at.date()
    previous = previous or {}
    result, warnings = {}, []
    needs = [k for k in LEAGUES if k != "TSL" and not fresh(previous.get(k, {}), at)]
    catalog = {}
    if needs:
        catalog = {c["code"]: c for c in client.read("")["competitions"]}
    stopped = None
    for code in LEAGUES:
        old = previous.get(code, {})
        if code == "TSL":
            try:
                result[code] = turkey(today)
            except (FeedError, AttributeError, OSError, ValueError, TypeError, KeyError):
                warnings.append("TSL · fichier invalide, dates non confirmées masquées")
                result[code] = dict(state=EMPTY_TR, read=None, matches=[])
            continue
        if code not in needs:
            result[code] = old
            continue
        try:
            if stopped:
                raise FeedError(stopped)
            result[code] = read_league(client, code, catalog.get(code), today, old, warnings)
        except (FeedError, AttributeError, ValueError, TypeError, KeyError) as error:
            reason = str(error) if isinstance(error, FeedError) else "format invalide"
            if "(429)" in reason or "(401)" in reason:
                stopped = reason
            result[code] = backup(code, old, reason, warnings)
    if today != now().date():
        raise FeedError("Jour modifié pendant la collecte, ancien lot conservé")
    if not any(stamp(e.get("read")) for k, e in result.items() if k != "TSL"):
        raise FeedError("Aucune ligue accessible. " + " | ".join(warnings))
    unique_events([m for entry in result.values() for m in entry["matches"]])
    return dict(day=today.isoformat(), created=now().isoformat(), leagues=result,
                warnings=warnings, requests=client.calls)


def upcoming(batch, at):
    events = []
    for code, entry in batch["leagues"].items():
        read = stamp(entry.get("read"))
        if entry.get("stale") or not read or read.date() != at.date():
            continue
        matches = visible_turkey(entry["matches"], at) if code == "TSL" else entry["matches"]
        for m in matches:
            if m["time"] and m["status"] in {"Programmé", "Date confirmée"}:
                kick = datetime.fromisoformat(m["day"] + "T" + m["time"]).replace(tzinfo=DAKAR)
                if kick > at and all(t.get("name") for t in m["teams"]):
                    events.append((kick, m))
    return sorted(events, key=lambda pair: pair[0])[:5]


def report(batch, at):
    summary = ["## Value Edge · heure de Dakar", f"{batch['requests']} appels effectués",
               "", "| Ligue | État | Dernier relevé | Matchs sur 7 jours |", "|---|---|---|---:|"]
    for code, entry in batch["leagues"].items():
        read = stamp(entry["read"])
        state = "Ancien relevé" if entry.get("stale") else entry["state"]
        label = read.strftime("%d/%m/%Y %H:%M") if read else "non disponible"
        count = len(entry["matches"]) if read else "—"
        summary.append(f"|{LEAGUES[code]}|{state}|{label}|{count}|")
    summary += ["", "### Prochains matchs avec horaire confirmé"]
    fixtures = upcoming(batch, at)
    for kick, m in fixtures:
        teams = " – ".join(escape(t["name"]).replace("\n", " ") for t in m["teams"])
        summary.append(f"- {kick:%d/%m/%Y %H:%M} · {LEAGUES[m['code']]} · {teams}")
    if not fixtures:
        summary.append("Aucune rencontre à venir avec horaire confirmé dans le lot à jour.")
    summary += ["", "### Alertes", *("- "+message for message in batch["warnings"])]
    if not batch["warnings"]:
        summary.append("Aucune erreur de collecte signalée.")
    return "\n".join(summary)


def save(batch):
    LATEST.parent.mkdir(exist_ok=True)
    tmp = LATEST.with_suffix(".tmp")
    tmp.write_text(json.dumps(batch, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
    tmp.replace(LATEST)


def main():
    if sys.argv[1:] == ["--summary"]:
        text = report(json.loads(LATEST.read_text(encoding="utf-8")), now())
        if os.getenv("GITHUB_STEP_SUMMARY"):
            with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as f:
                print(text, file=f)
        else:
            print(text)
        return
    key = os.environ.pop("FOOTBALL_DATA_API_KEY", "").strip()
    batch = collect(Client(key), cached_leagues())
    if key in json.dumps(batch, ensure_ascii=False):
        raise FeedError("Lot refusé pour protéger les identifiants")
    save(batch)
    print(f"Calendrier enregistré. Appels : {batch['requests']}. Alertes : {len(batch['warnings'])}.")
    if batch["warnings"] and os.getenv("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a") as f:
            print("partial=true", file=f)


if __name__ == "__main__":
    try:
        main()
    except FeedError as exc:
        sys.exit(str(exc))
    except Exception:
        sys.exit("Format ou connexion inattendu. Aucune donnée sensible journalisée.")
