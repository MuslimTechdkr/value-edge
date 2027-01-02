"""Calendrier à usage personnel, dépôt public. Exécution toutes les heures ou à la demande dans GitHub Actions uniquement."""
import csv
import json
import os
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener
from zoneinfo import ZoneInfo
import turkey_live
from private_store import PrivateStore, StorageError
from season_store import BACKFILL, CURRENT, CODES, SeasonError, season_path, snapshot, ensure_no_loss, season_status

ROOT = Path(__file__).resolve().parent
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
        } | {f"/{c}/matches?season=2025" for c in CODES} | {f"/{c}/matches?season={s[:4]}" for c, s in BACKFILL} | {
                f"/{c}/scorers?limit=20" for c in CODES}:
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


def trusted_tr(m, at):
    """Fédération turque (24 h) ou football-data.co.uk (cinq jours, deux relevés par semaine)."""
    read = stamp(m.get("read"))
    return (trusted_tff(m.get("source"), read, at)
            or m.get("source") == turkey_live.SOURCE and bool(read) and timedelta(0) <= at-read <= turkey_live.KEEP)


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
                          and trusted_tr(m, at)])


def turkey(day, records=None):
    # Aucune heure déduite d'un fichier incomplet. Seules des affiches validées
    # dans le fichier de confirmations, avec provenance officielle, peuvent être incluses.
    result = {"state": EMPTY_TR, "matches": [], "read": None}
    if records is None:
        return result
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


def validate_snapshot(batch):
    """Contrat vérifié en mémoire, avant tout enregistrement (sans afficher le lot)."""
    try:
        day = stamp(batch["created"]).date()
        if (batch["day"] != day.isoformat() or set(batch["leagues"]) != set(LEAGUES)
                or type(batch["requests"]) is not int or not 0 <= batch["requests"] <= 23
                or not isinstance(batch["warnings"], list)):
            raise ValueError
        seen = set()
        for code, entry in batch["leagues"].items():
            if not isinstance(entry["matches"], list):
                raise ValueError
            origin = stamp(entry["read"]).date() if entry.get("stale") else day
            for event in entry["matches"]:
                if (event["code"] != code or event["id"] in seen
                        or not origin.isoformat() <= event["day"] < (origin+timedelta(days=7)).isoformat()
                        or len(event["teams"]) != 2):
                    raise ValueError
                if code == "TSL" and not (event.get("confirmed") is True and event.get("time")
                        and trusted_tr(event, stamp(batch["created"]))):
                    raise ValueError
                if event["score"] is not None and event["status"] != "Terminé":
                    raise ValueError
                seen.add(event["id"])
        return batch
    except (KeyError, TypeError, AttributeError, ValueError, OverflowError):
        raise FeedError("Lot privé invalide, ancien relevé conservé") from None


# Un essai par heure, un relevé réel toutes les 2 h environ : un départ sauté
# par GitHub est rattrapé à l'essai suivant sans multiplier les appels.
REUSE = timedelta(minutes=50)
RETRY = timedelta(minutes=25)


def fresh(entry, at):
    read = stamp(entry.get("read"))
    return bool(read and entry.get("state") in ("Calendrier reçu", "Intersaison")
                and not entry.get("stale") and not entry.get("rank_error")
                and read.date() == at.date()
                and timedelta(0) <= at-read < REUSE
                and (at.hour < 6 or read.hour >= 6))


def nothing_to_do(batch, at):
    """Départ planifié inutile : tout est frais, ou un essai vient d'avoir lieu (panne partielle)."""
    if batch is None:
        return False
    made = stamp(batch.get("created"))
    if not made or made.date() != at.date():
        return False
    return (timedelta(0) <= at-made < RETRY
            or all(fresh(batch["leagues"].get(k, {}), at) for k in LEAGUES if k != "TSL"))


def backup(code, old, reason, warnings):
    if stamp(old.get("read")):
        warnings.append(f"{code} · {reason} · ancien relevé conservé")
        return dict(old, stale=True)
    warnings.append(f"{code} · {reason}")
    return {"state": "Indisponible", "read": None, "matches": []}


def read_league(client, code, info, day, old, warnings, history=None):
    if not info or info.get("plan") not in (None, "TIER_ONE"):
        raise FeedError("Accès gratuit à vérifier")
    season = info.get("currentSeason") or {}
    if season.get("endDate") and season["endDate"] < day.isoformat():
        return dict(state="Intersaison", read=now().isoformat(), matches=[])
    payload = client.read(f"/{code}/matches")
    # Nouvelle saison annoncée sans calendrier (Brésil en décembre et janvier) : intersaison, pas une panne.
    if payload.get("matches") == [] and ((season.get("startDate") or "") > day.isoformat()
                                         or code == "BSA" and day.month in (12, 1)):
        return dict(state="Intersaison", read=now().isoformat(), matches=[])
    if not isinstance(payload.get("matches"), list) or not payload["matches"]:
        raise FeedError("Saison sans calendrier exploitable")
    if history is not None and code in CODES:
        try:
            kept = history(code, payload)
            if kept is True:
                warnings.append(f"{code} · historique privé · saison trop ancienne")
            elif kept in KEPT:
                warnings.append(f"{code} · historique privé · {kept}")
        except (SeasonError, StorageError):
            warnings.append(f"{code} · historique privé · ancien relevé conservé")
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


def collect(client, previous=None, turkey_records=None, history=None, turkey_season=None):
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
                live = turkey_live.entry(turkey_season, today, now()) if isinstance(turkey_season, dict) else None
                result[code] = live or turkey(today, turkey_records)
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
            result[code] = read_league(client, code, catalog.get(code), today, old, warnings, history)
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


PUBLIC_STATES = {"Calendrier reçu", "Intersaison", "Indisponible", EMPTY_TR,
                 "Confirmations partielles"}


# Historique d'une ligue refusé une fois : la version de moins de douze heures reste utilisée, sans alerte.
GRACE = timedelta(hours=12)
KEPT = ("relevé récent conservé, réponse incohérente", "relevé récent conservé, enregistrement impossible")


def freshness_advisory(warning):
    return warning in {f"{code} · historique privé · {x}" for code in CODES for x in ("saison trop ancienne", *KEPT)}


def history_saver(store, secrets):
    """Enregistre les résultats d'une saison. Un refus passager est toléré tant que l'ancien relevé est récent."""
    def save(code, payload):
        path = season_path(code, CURRENT)
        old, sha = store.read_season(path)
        read = stamp((old or {}).get("retrieved_at"))
        recent = read is not None and timedelta(0) <= now() - read < GRACE
        try:
            new = snapshot(code, CURRENT, payload, now())
            ensure_no_loss(old, new)
        except SeasonError:
            if recent:
                return KEPT[0]
            raise
        serialized = json.dumps(new, ensure_ascii=False)
        if any(s in serialized for s in secrets):
            raise SeasonError("Lot refusé pour protéger les identifiants")
        new["freshness"] = season_status(new, now().date())
        try:
            store.write_season(path, new, sha)
        except StorageError:
            if recent:
                return KEPT[1]
            raise
        return new["freshness"]["stale"]
    return save


def blocking_warnings(warnings):
    return [warning for warning in warnings if not freshness_advisory(warning)]


def report(batch, at):
    # Liste fermée : jamais de noms, dates de rencontres, scores, comptages ou messages libres.
    summary = ["## Value Edge · État de la collecte", "", "| Championnat | État |",
               "|---|---|"]
    for code, name in LEAGUES.items():
        entry = batch["leagues"].get(code, {})
        state = entry.get("state")
        state = state if isinstance(state, str) and state in PUBLIC_STATES else "Indisponible"
        if entry.get("stale"):
            state = "Ancien relevé conservé"
        if entry.get("rank_error"):
            state += " · classement indisponible"
        warnings = [w for w in batch["warnings"] if isinstance(w, str) and w.startswith(code + " ·")]
        if any(w.endswith("saison trop ancienne") and freshness_advisory(w) for w in warnings):
            state += " · avertissement : historique trop ancien"
        if any(w.endswith(KEPT) and freshness_advisory(w) for w in warnings):
            state += " · historique récent conservé"
        warnings = blocking_warnings(warnings)
        if warnings:
            # Les catégories sont constantes : même un message hostile ne peut fuir.
            for marker, reason in (("(401)", "authentification refusée (401)"),
                                   ("(403)", "accès refusé (403)"),
                                   ("(429)", "quota fournisseur (429)"),
                                   ("Quota interne", "quota interne"),
                                   ("Accès gratuit", "championnat inaccessible"),
                                   ("Fournisseur indisponible", "source indisponible"),
                                   ("saison trop ancienne", "historique trop ancien")):
                if any(marker in w for w in warnings):
                    state += " · " + reason
                    break
            else:
                state += " · erreur de collecte"
        summary.append(f"|{name}|{state}|")
    summary += ["", "Couverture partielle." if blocking_warnings(batch["warnings"]) else "Aucune erreur signalée."]
    if any(freshness_advisory(w) for w in batch["warnings"]):
        summary.append("Avertissement de fraîcheur : non bloquant (trêves et intersaison incluses).")
    return "\n".join(summary)


def main():
    token = os.environ.pop("VALUE_EDGE_DATA_TOKEN", "").strip()
    key = os.environ.pop("FOOTBALL_DATA_API_KEY", "").strip()
    store = PrivateStore(token)
    previous, version = store.read_latest()
    if previous is not None:
        validate_snapshot(previous)
    if os.getenv("GITHUB_EVENT_NAME") == "schedule" and nothing_to_do(previous, now()):
        print("Calendrier déjà à jour, rien à relever.")
        if os.getenv("GITHUB_OUTPUT"):
            with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as f:
                print("skipped=true", file=f)
        return
    records = store.read_turkey()
    batch = validate_snapshot(collect(Client(key), previous["leagues"] if previous else {}, records, history_saver(store, (key, token)), store.read_turkey_live()))
    serialized = json.dumps(batch, ensure_ascii=False)
    if key in serialized or token in serialized:
        raise FeedError("Lot refusé pour protéger les identifiants")
    store.write_latest(batch, version)
    text = report(batch, now())
    if os.getenv("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as f:
            print(text, file=f)
    else:
        print(text)
    print("Calendrier privé enregistré.")
    if blocking_warnings(batch["warnings"]) and os.getenv("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as f:
            print("partial=true", file=f)


if __name__ == "__main__":
    try:
        main()
    except (FeedError, StorageError) as exc:
        # Les messages sont produits par le code, jamais par les corps de réponse.
        sys.exit(str(exc))
    except Exception:
        sys.exit("Format ou connexion inattendu. Aucune donnée sensible journalisée.")


