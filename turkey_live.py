"""Süper Lig en cours : résultats et prochains matchs de football-data.co.uk, dans le dépôt privé.

Permission écrite du 1er janvier 2027, sans téléchargements lourds répétés : le fichier de la saison est pris deux fois par
semaine (mardi et vendredi), comme il est mis à jour. Si les matchs du week-end ne sont pas encore publiés le vendredi après-midi,
seul le petit fichier des prochains matchs est relu une fois le soir.
"""
import csv
from datetime import date, datetime, timedelta, timezone
import io
import os
import sys
from zoneinfo import ZoneInfo

from private_store import PrivateStore, StorageError, UK_LIVE
from uk_data import UkError, download, need, parse

CODE, SEASON = "TSL", "2026-27"
SOURCE = "https://www.football-data.co.uk/turkeym.php"
LONDON = ZoneInfo("Europe/London")  # fuseau de la source, vérifié sur les horaires d'été et d'hiver de 2022 à 2026
SLOTS = ((1, 14), (4, 14))          # mardi et vendredi, 14 h UTC
EVENING = (4, 18)                   # vendredi, 18 h UTC : prochains matchs seulement
RETRY = timedelta(hours=6)
KEEP = timedelta(days=5)            # un relevé plus ancien n'est plus affiché


def moment(value):
    return datetime.fromisoformat(value)


def last_slot(at, slots):
    """Dernier rendez-vous passé."""
    found = [datetime(d.year, d.month, d.day, hour, tzinfo=timezone.utc) for back in range(8)
             for d in [(at - timedelta(days=back)).date()] for weekday, hour in slots if d.weekday() == weekday]
    return max(s for s in found if s <= at)


def due(live, at):
    """« saison », « matchs » ou None."""
    if not live:
        return "saison"
    tried = moment(live["tried"])
    if tried < last_slot(at, SLOTS) or not live["ok"] and at - tried >= RETRY:
        return "saison"
    evening = last_slot(at, (EVENING,))
    if (at - evening < timedelta(hours=6) and moment(live["fixtures_tried"]) < evening
            and not any(moment(r.split("|")[0]) > at for r in live["fixtures"])):
        return "matchs"
    return None


def kickoff(day, clock):
    """Heure de Londres -> UTC (heure de Dakar)."""
    hour, minute = map(int, clock.split(":"))
    return datetime(day.year, day.month, day.day, hour, minute, tzinfo=LONDON).astimezone(timezone.utc)


def coming(text):
    """Lignes « coup d'envoi UTC|domicile|extérieur » ; un match sans heure est laissé de côté."""
    rows = set()
    for r in csv.DictReader(io.StringIO(text)):
        if (r.get("Div") or "").strip() != "T1":
            continue
        home, away, clock = ((r.get(k) or "").strip() for k in ("HomeTeam", "AwayTeam", "Time"))
        need(home and away and home != away and "|" not in home + away, "Club illisible.")
        if not clock:
            continue
        try:
            day = datetime.strptime(r["Date"].strip(), "%d/%m/%Y").date()
            rows.add(f"{kickoff(day, clock).isoformat()}|{home}|{away}")
        except (ValueError, AttributeError):
            raise UkError("Date illisible.") from None
    return sorted(rows)


def pairs(rows):
    return {tuple(r.split("|")[3:5]) for r in rows}


def season(live):
    """Même forme que les saisons football-data.org. Un score sur tapis vert, sans statistique de jeu, n'est pas gardé."""
    results = []
    for line in live["results"]:
        r = line.split("|")
        if any(r[7:11]) and r[2]:
            results.append({"id": ident(r[3], r[4]), "teams": ["uk:" + r[3], "uk:" + r[4]], "score": [int(r[5]), int(r[6])],
                            "kickoff": kickoff(date.fromisoformat(r[1]), r[2]).isoformat()})
    return {"teams": {"uk:" + n: n for p in pairs(live["results"]) for n in p}, "results": results}


def ident(home, away):
    return f"uk:{home}-{away}"


def entry(live, day, at):
    """Championnat prêt pour le calendrier : sept jours, score ajouté quand il est publié."""
    read = moment(live["read"])
    if not timedelta(0) <= at - read <= KEEP:
        return None
    scores = {r["id"]: r["score"] for r in season(live)["results"]}
    matches = []
    for line in live["fixtures"]:
        kick, home, away = line.split("|")
        kick, key = moment(kick), ident(home, away)
        if day <= kick.date() < day + timedelta(days=7):
            score = scores.get(key) if kick < at else None
            matches.append(dict(id=key, code=CODE, day=kick.date().isoformat(), time=kick.strftime("%H:%M"),
                                status="Terminé" if score else "Programmé", score=score, matchday=None, updated=None, referee=None,
                                teams=[dict(id="uk:" + n, name=n, rank={}) for n in (home, away)],
                                source=SOURCE, read=live["fixtures_read"], confirmed=True))
    return {"state": "Calendrier reçu", "read": at.isoformat(), "matches": matches}


class TurkeyStore(PrivateStore):
    def read(self):
        return self._read(UK_LIVE)

    def write(self, value, sha):
        self._write(UK_LIVE, value, sha, "Relever la Süper Lig")


def run(store, at, get=download):
    """Rend le relevé fait, ou None. Un défaut garde l'ancien relevé et il est retenté six heures plus tard."""
    live, sha = store.read()
    what, stamp = due(live, at), at.isoformat()
    if not what:
        return None
    new = dict(live or {"schema": 1, "season": SEASON, "results": [], "fixtures": [], "read": None, "fixtures_read": None})
    new["fixtures_tried"] = stamp
    if what == "saison":
        new.update(tried=stamp, ok=False)
    try:
        if what == "saison":
            rows = parse(CODE, SEASON, get("/mmz4281/2627/T1.csv"), least=1)
            need(pairs(new["results"]) <= pairs(rows), "Résultats précédents absents.")
        # Un match déjà commencé reste dans la liste une semaine, pour recevoir son score.
        kept = [r for r in new["fixtures"] if at - timedelta(days=8) < moment(r.split("|")[0]) <= at]
        fixtures = sorted({*kept, *coming(get("/fixtures.csv"))})
        if what == "saison":
            new.update(results=rows, read=stamp, ok=True)
        new.update(fixtures=fixtures, fixtures_read=stamp)
    except UkError:
        if live:
            store.write(new, sha)
        raise
    store.write(new, sha)
    return what


def main():
    try:
        done = run(TurkeyStore(os.environ.pop("VALUE_EDGE_DATA_TOKEN", "").strip()), datetime.now(timezone.utc).replace(microsecond=0))
        print("Süper Lig relevée." if done else "Süper Lig déjà à jour.")
        return 0
    except (UkError, StorageError) as exc:
        print("Süper Lig non mise à jour. " + str(exc))
    except Exception:
        print("Süper Lig non mise à jour. Aucun détail privé affiché.")
    return 1


if __name__ == "__main__":
    sys.exit(main())
