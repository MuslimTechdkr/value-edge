"""Cotes de clôture NBA et NHL, décembre 2025 à juin 2026, dans le dépôt privé. Un seul téléchargement.

Source : échantillon gratuit publié par Odds-API.io, licence CC BY 4.0.
Crédit : "Closing odds data from Odds-API.io (https://odds-api.io/historical-odds-api), licensed under CC BY 4.0."
Aucun calcul de performance ici.
"""
from collections import Counter, defaultdict
import csv
from datetime import datetime, timezone
import io
import os
from statistics import median
import sys
from urllib.error import HTTPError, URLError
from urllib.request import Request, build_opener
import zipfile

from private_store import NoRedirect, PrivateStore, SAMPLE_ODDS, StorageError

URL = "https://odds-api.io/datasets/odds-api-io-closing-odds-sample-2025-26-v1.1.0.zip"
NEEDED = {"event_id", "league", "kickoff_utc", "home_team", "away_team", "home_score", "away_score", "bookmaker", "line",
          "price_home", "price_draw", "price_away"}
FIELDS = ("ligue", "debut_utc", "domicile", "exterieur", "score_dom", "score_ext", "chance_dom", "bookmakers")


class SampleError(Exception):
    """Message fixe et publiable."""


def need(ok, message):
    if not ok:
        raise SampleError(message)


def fetch():
    try:
        with build_opener(NoRedirect).open(Request(URL, headers={"User-Agent": "Value-Edge"}), timeout=60) as r:
            return r.read(20_000_000)
    except HTTPError as exc:
        raise SampleError(f"Source indisponible ({exc.code}).") from None
    except (URLError, TimeoutError, OSError):
        raise SampleError("Source injoignable.") from None


def table(raw):
    """Lignes du fichier CSV de l'archive qui contient les colonnes attendues."""
    try:
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            for info in z.infolist():
                if info.filename.lower().endswith(".csv") and info.file_size < 50_000_000:
                    rows = csv.DictReader(io.StringIO(z.read(info).decode("utf-8-sig")))
                    if NEEDED <= set(rows.fieldnames or ()):
                        return list(rows)
    except (zipfile.BadZipFile, UnicodeDecodeError, RuntimeError):
        pass
    raise SampleError("Archive illisible.")


def price(value):
    try:
        x = float(value)
    except (TypeError, ValueError):
        return None
    return x if x > 1 else None


def games(rows):
    """Une ligne par match de NBA ou NHL : chance médiane à domicile, marge retirée chez chaque bookmaker.

    Un prix avec une ligne (écart de points, total) ou un nul (temps réglementaire) est laissé de côté.
    """
    info, chances = {}, defaultdict(dict)
    for r in rows:
        league = next((x for x in ("NBA", "NHL") if x in (r["league"] or "").upper()), None)
        home, away = price(r["price_home"]), price(r["price_away"])
        if not league or not home or not away or (r["line"] or "").strip() or price(r["price_draw"]):
            continue
        names = r["home_team"].strip(), r["away_team"].strip()
        need(all(names) and "|" not in "".join(names), "Équipe illisible.")
        scores = [str(r[k]).strip().split(".")[0] for k in ("home_score", "away_score")]
        need(all(s.isdigit() for s in scores), "Score illisible.")
        line = (league, r["kickoff_utc"].strip(), *names, *scores)
        need(info.setdefault(r["event_id"], line) == line, "Match incohérent.")
        chances[r["event_id"]][r["bookmaker"]] = (1 / home) / (1 / home + 1 / away)
    return sorted("|".join([*info[k], f"{median(v.values()):.4f}", str(len(v))]) for k, v in chances.items())


class SampleStore(PrivateStore):
    def read(self):
        return self._read(SAMPLE_ODDS)[0]

    def create(self, value):
        self._write(SAMPLE_ODDS, value, None, "Enregistrer les cotes passées NBA et NHL")


def run(store, at, get=fetch):
    if store.read() is not None:
        return False
    rows = table(get())
    found = games(rows)
    count = Counter(x.split("|")[0] for x in found)
    need(count["NBA"] > 300 and count["NHL"] > 300, "Trop peu de matchs.")
    store.create({"schema": 1, "source": "Odds-API.io, CC BY 4.0, https://odds-api.io/historical-odds-api", "fields": FIELDS,
                  "retrieved_at": at.isoformat(), "count": dict(count), "rows": found})
    return True


def main():
    try:
        done = run(SampleStore(os.environ.pop("VALUE_EDGE_DATA_TOKEN", "").strip()), datetime.now(timezone.utc).replace(microsecond=0))
        print("Cotes passées enregistrées." if done else "Cotes passées déjà enregistrées.")
        return 0
    except (SampleError, StorageError) as exc:
        print("Cotes passées non enregistrées. " + str(exc))
    except Exception:
        print("Cotes passées non enregistrées. Aucun détail privé affiché.")
    return 1


if __name__ == "__main__":
    sys.exit(main())
