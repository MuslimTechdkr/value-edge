"""Anciennes saisons de football-data.co.uk : résultats, tirs et cotes moyennes, dans le dépôt privé.

Permission écrite de Joseph Buchdahl (football-data.co.uk), 1er janvier 2027 : usage privé et non commercial, sans
téléchargements lourds répétés. Chaque championnat est donc téléchargé une seule fois, puis plus jamais redemandé.
Aucun calcul de performance ici.
"""
import csv
from datetime import date, datetime, timezone
import io
import os
import sys
import time
from urllib.error import HTTPError, URLError
from urllib.request import Request, build_opener

from private_store import NoRedirect, PrivateStore, StorageError, UK_LEAGUES, UK_REPORT, uk_path

SEASONS = tuple(f"{y}-{(y + 1) % 100:02d}" for y in range(2018, 2026))
HOSTS = ("https://www.football-data.co.uk", "https://football-data.co.uk")
PAUSE = 4  # secondes entre deux fichiers
FIELDS = ("saison", "jour", "heure", "domicile", "exterieur", "buts_dom", "buts_ext", "tirs_dom", "tirs_ext",
          "cadres_dom", "cadres_ext", "ouv_1", "ouv_n", "ouv_2", "clo_1", "clo_n", "clo_2")
# Nombre de clubs par saison ; la Turquie a changé plusieurs fois de format.
TEAMS = {"PL": 20, "FL1": 20, "PD": 20, "SA": 20, "BL1": 18, "PPL": 18, "DED": 18, "ELC": 24}
OTHER = {("FL1", "2023-24"): 18, ("FL1", "2024-25"): 18, ("FL1", "2025-26"): 18}


class UkError(Exception):
    """Message fixe et publiable."""


def need(ok, message):
    if not ok:
        raise UkError(message)


def fetch(code, season):
    return download(f"/mmz4281/{season[2:4]}{season[5:7]}/{UK_LEAGUES[code]}.csv")


def download(path):
    for host in HOSTS:
        try:
            with build_opener(NoRedirect).open(Request(host + path, headers={"User-Agent": "Value-Edge"}), timeout=30) as r:
                raw = r.read(3_000_000)
            break
        except HTTPError as exc:
            if exc.code not in (301, 302, 307, 308) or host == HOSTS[-1]:
                raise UkError(f"Source indisponible ({exc.code}).") from None
        except (URLError, TimeoutError, OSError):
            raise UkError("Source injoignable.") from None
    for encoding in ("utf-8-sig", "cp1252"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    raise UkError("Encodage inconnu.")


def whole(value):
    return str(int(value)) if value and value.strip().isdigit() else ""


def odds(r, names):
    values = []
    for name in names:
        try:
            values.append(float(r.get(name) or 0))
        except ValueError:
            return ["", "", ""]
    return [f"{v:g}" for v in values] if all(v > 1 for v in values) else ["", "", ""]


def parse(code, season, text, least=201):
    rows, pairs = [], set()
    first, last = date(int(season[:4]), 7, 1), date(int(season[:4]) + 1, 8, 31)
    for r in csv.DictReader(io.StringIO(text)):
        home, away = (r.get("HomeTeam") or "").strip(), (r.get("AwayTeam") or "").strip()
        if not home and not away:
            continue
        need(home and away and home != away and "|" not in home + away, "Club illisible.")
        raw = (r.get("Date") or "").strip()
        try:
            day = datetime.strptime(raw, "%d/%m/%Y" if len(raw) == 10 else "%d/%m/%y").date()
        except ValueError:
            raise UkError("Date illisible.") from None
        need(first <= day <= last, "Date hors saison.")
        goals = [whole(r.get(k)) for k in ("FTHG", "FTAG")]
        need(all(goals), "Score absent.")
        need((home, away) not in pairs, "Match en double.")
        pairs.add((home, away))
        opening = odds(r, ("AvgH", "AvgD", "AvgA"))
        rows.append("|".join([season, day.isoformat(), (r.get("Time") or "").strip()[:5], home, away, *goals,
                              *(whole(r.get(k)) for k in ("HS", "AS", "HST", "AST")),
                              *(opening if opening[0] else odds(r, ("BbAvH", "BbAvD", "BbAvA"))),
                              *odds(r, ("AvgCH", "AvgCD", "AvgCA"))]))
    need(len(rows) >= least, "Saison trop courte.")
    return sorted(rows, key=lambda x: x.split("|")[:5])


def shape(rows):
    """Forme seulement, pour contrôler avant d'écrire les règles d'examen."""
    out = {}
    for season in SEASONS:
        ms = [r.split("|") for r in rows if r.startswith(season + "|")]
        out[season] = {"matchs": len(ms), "clubs": sorted({m[i] for m in ms for i in (3, 4)}),
                       "tirs": sum(bool(m[9]) for m in ms), "ouverture": sum(bool(m[11]) for m in ms),
                       "cloture": sum(bool(m[14]) for m in ms), "du": min(m[1] for m in ms), "au": max(m[1] for m in ms)}
    return out


def check(code, found):
    """Huit championnats au format connu : nombre de matchs exact. La Turquie est contrôlée à la main."""
    if code == "TSL":
        return
    for season, s in found.items():
        n = OTHER.get((code, season), TEAMS[code])
        need(len(s["clubs"]) == n, "Nombre de clubs inattendu.")
        need(s["matchs"] == n * (n - 1) or season == "2019-20" and code in ("FL1", "DED"), "Nombre de matchs inattendu.")


class UkStore(PrivateStore):
    def read(self, path):
        need(path in {uk_path(c) for c in UK_LEAGUES} | {UK_REPORT}, "Lecture interdite.")
        return self._read(path)

    def write(self, path, value, sha):
        need(path in {uk_path(c) for c in UK_LEAGUES} and sha is None or path == UK_REPORT, "Écriture interdite.")
        self._write(path, value, sha, "Enregistrer les anciennes saisons")


def run(store, at, get=fetch, sleep=time.sleep):
    """Rend les championnats en défaut. Un championnat déjà enregistré n'est jamais redemandé."""
    report, sha = store.read(UK_REPORT)
    report, trouble = report or {"schema": 1, "leagues": {}}, []
    for code in UK_LEAGUES:
        if store.read(uk_path(code))[0] is not None:
            continue
        try:
            rows = []
            for season in SEASONS:
                rows += parse(code, season, get(code, season))
                sleep(PAUSE)
            found = shape(rows)
            check(code, found)
            store.write(uk_path(code), {"schema": 1, "league": code, "source": "football-data.co.uk", "fields": FIELDS,
                                        "retrieved_at": at.isoformat(), "rows": rows}, None)
            report["leagues"][code] = found
        except UkError as exc:
            trouble.append(code)
            report["leagues"][code] = {"erreur": str(exc)}
    store.write(UK_REPORT, {**report, "updated": at.isoformat()}, sha)
    return trouble


def main():
    try:
        trouble = run(UkStore(os.environ.pop("VALUE_EDGE_DATA_TOKEN", "").strip()), datetime.now(timezone.utc).replace(microsecond=0))
        print("Anciennes saisons enregistrées." if not trouble else "Championnats à revoir : " + ", ".join(trouble))
        return 1 if trouble else 0
    except (UkError, StorageError) as exc:
        print("Anciennes saisons non enregistrées. " + str(exc))
    except Exception:
        print("Anciennes saisons non enregistrées. Aucun détail privé affiché.")
    return 1


if __name__ == "__main__":
    sys.exit(main())
