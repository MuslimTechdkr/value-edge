"""Buts attendus (xG) vers le dépôt privé, une fois par jour. Aucune clé, aucun calcul de performance.

Source : XG Mind, Open Historical Football Match & xG Dataset, licence CC BY 4.0, publiée avec 30 jours de retard.
"""
import csv
from datetime import date, datetime, timedelta, timezone
import io
import os
import sys
from urllib.error import HTTPError, URLError
from urllib.request import Request, build_opener

from private_store import NoRedirect, PrivateStore, StorageError, XG_LEAGUES, xg_path

URL = "https://raw.githubusercontent.com/ddzyx/xgmind-football-xg-dataset/main/data/european_football_xg_matches.csv"
SOURCE = "XG Mind, CC BY 4.0"
FIRST = date(2023, 7, 1)
EVERY = timedelta(hours=20)


class XgError(Exception):
    """Message fixe et publiable."""


def fetch():
    try:
        with build_opener(NoRedirect).open(Request(URL, headers={"User-Agent": "Value-Edge"}), timeout=60) as r:
            raw = r.read(40_000_001)
    except (HTTPError, URLError, TimeoutError, OSError):
        raise XgError("Source des xG indisponible.") from None
    if len(raw) > 40_000_000:
        raise XgError("Fichier des xG trop grand.")
    return raw.decode("utf-8-sig")


def split(text):
    wanted = {v: k for k, v in XG_LEAGUES.items()}
    out = {k: set() for k in XG_LEAGUES}
    try:
        for r in csv.DictReader(io.StringIO(text)):
            code = wanted.get((r["country"], r["league"]))
            day = date.fromisoformat(r["match_date"][:10])
            if code is None or day < FIRST:
                continue
            score = [int(float(r[k])) for k in ("home_score", "away_score")]
            xg = [float(r[k]) for k in ("xg_home", "xg_away")]
            if not (all(0 <= g < 30 for g in score) and all(0 <= v < 15 for v in xg)) or "|" in r["home_team"] + r["away_team"]:
                raise ValueError
            out[code].add("|".join(map(str, (day, r["home_team"], r["away_team"], *score, *(f"{v:.2f}" for v in xg)))))
    except (KeyError, TypeError, ValueError):
        raise XgError("Format des xG inattendu.") from None
    if any(len(v) < 800 for v in out.values()):
        raise XgError("Fichier des xG incomplet.")
    return {k: sorted(v) for k, v in out.items()}


def read(data):
    """Lignes privées -> (jour, domicile, extérieur, score, xG)."""
    out = []
    for line in data["rows"]:
        day, home, away, hg, ag, xh, xa = line.split("|")
        out.append((date.fromisoformat(day), home, away, (int(hg), int(ag)), (float(xh), float(xa))))
    return out


def run(store, at, get=fetch):
    kept = {code: store.read_xg(xg_path(code)) for code in XG_LEAGUES}
    if all(d and at - datetime.fromisoformat(d["retrieved_at"]) < EVERY for d, _ in kept.values()):
        return False
    for code, rows in split(get()).items():
        old, sha = kept[code]
        if old and len(rows) < len(old["rows"]) * .98:
            raise XgError("Moins de xG qu'avant, ancien relevé conservé.")
        store.write_xg(xg_path(code), {"source": SOURCE, "league": code, "retrieved_at": at.isoformat(),
                                       "columns": "jour|domicile|exterieur|buts|buts|xg|xg", "rows": rows}, sha)
    return True


def main():
    try:
        done = run(PrivateStore(os.environ.pop("VALUE_EDGE_DATA_TOKEN", "").strip()),
                   datetime.now(timezone.utc).replace(microsecond=0))
        print("Buts attendus enregistrés." if done else "Buts attendus déjà à jour.")
        return 0
    except (XgError, StorageError) as exc:
        print("Buts attendus non mis à jour. " + str(exc))
        return 1
    except Exception:
        print("Buts attendus non mis à jour. Aucun détail privé affiché.")
        return 1


if __name__ == "__main__":
    sys.exit(main())
