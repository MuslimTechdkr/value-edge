"""Fautes, tirs et cartons des saisons 2018-19 à 2026-27 (jusqu'à fin décembre 2026), dans le dépôt privé. Un seul téléchargement.

Source : github.com/datasets/football-datasets, domaine public (PDDL 1.0), d'après football-data.co.uk. Version fixée par son empreinte.
Le site football-data.co.uk n'est pas sollicité.
"""
import csv
from datetime import date, datetime, timezone
import io
import os
import sys
from urllib.error import HTTPError, URLError
from urllib.request import Request, build_opener

from private_store import NoRedirect, PrivateStore, StorageError, stats_path
import stats_model as m

VERSION = "16e062d0ce9c78034578bc319a8859abcbfc22db"
FOLDERS = {"PL": "premier-league", "PD": "la-liga", "SA": "serie-a", "BL1": "bundesliga", "FL1": "ligue-1"}
SEASONS = tuple(range(2018, 2027))
FIELDS = ("saison", "jour", "domicile", "exterieur", "fautes_dom", "fautes_ext", "tirs_dom", "tirs_ext", "cartons_dom", "cartons_ext")


class StatsError(Exception):
    """Message fixe et publiable."""


def need(ok, message):
    if not ok:
        raise StatsError(message)


def fetch(code, year):
    url = f"https://raw.githubusercontent.com/datasets/football-datasets/{VERSION}/datasets/{FOLDERS[code]}/season-{year % 100:02d}{(year + 1) % 100:02d}.csv"
    try:
        with build_opener(NoRedirect).open(Request(url, headers={"User-Agent": "Value-Edge"}), timeout=30) as r:
            return r.read(3_000_000).decode("utf-8-sig")
    except (HTTPError, URLError, TimeoutError, OSError, UnicodeDecodeError):
        raise StatsError("Source indisponible.") from None


def lines(text, season):
    """Une ligne par match complet. Carton : jaune ou rouge, chacun compte un."""
    rows = []
    for r in csv.DictReader(io.StringIO(text)):
        home, away = (r.get("HomeTeam") or "").strip(), (r.get("AwayTeam") or "").strip()
        values = [(r.get(k) or "").strip() for k in ("HF", "AF", "HS", "AS", "HY", "AY", "HR", "AR")]
        if not home or not away or not all(v.isdigit() for v in values):
            continue
        need("|" not in home + away, "Club illisible.")
        raw = (r.get("Date") or "").strip()
        try:
            day = date.fromisoformat(raw) if "-" in raw else datetime.strptime(raw, "%d/%m/%Y" if len(raw) == 10 else "%d/%m/%y").date()
        except ValueError:
            raise StatsError("Date illisible.") from None
        hf, af, hs, as_, hy, ay, hr, ar = map(int, values)
        rows.append("|".join(map(str, (season, day.isoformat(), home, away, hf, af, hs, as_, hy + hr, ay + ar))))
    return sorted(rows)


class StatsStore(PrivateStore):
    def read(self, code):
        return self._read(stats_path(code))[0]

    def create(self, code, value):
        self._write(stats_path(code), value, None, "Enregistrer fautes, tirs et cartons")


def run(store, at, get=fetch):
    done = []
    for code in m.LEAGUES:
        if store.read(code) is not None:
            continue
        rows = []
        for year in SEASONS:
            season = f"{year}-{(year + 1) % 100:02d}"
            found = lines(get(code, year), season)
            need(len(found) >= (100 if year == SEASONS[-1] else 270), "Saison trop courte.")
            rows += found
        need(len({tuple(r.split("|")[i] for i in (0, 2, 3)) for r in rows}) == len(rows), "Match en double.")
        store.create(code, {"schema": 1, "league": code, "source": "datasets/football-datasets, PDDL 1.0, d'après football-data.co.uk",
                            "version": VERSION, "fields": FIELDS, "retrieved_at": at.isoformat(), "rows": rows})
        done.append(code)
    return done


def main():
    try:
        done = run(StatsStore(os.environ.pop("VALUE_EDGE_DATA_TOKEN", "").strip()), datetime.now(timezone.utc).replace(microsecond=0))
        print("Statistiques enregistrées." if done else "Statistiques déjà enregistrées.")
        return 0
    except (StatsError, StorageError) as exc:
        print("Statistiques non enregistrées. " + str(exc))
    except Exception:
        print("Statistiques non enregistrées. Aucun détail privé affiché.")
    return 1


if __name__ == "__main__":
    sys.exit(main())
