"""Relevé manuel des matchs NHL de MoneyPuck vers le dépôt privé. Aucun calcul de performance, rien sur le site.

Données MoneyPuck.com : usage non commercial, avec mention de la source.
Seuls les fichiers proposés sur https://moneypuck.com/data.htm sont téléchargés.
"""
from collections import Counter
import csv
from datetime import datetime, timedelta, timezone
import io
import os
import sys
import tempfile
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
import zipfile

from private_store import NHL_REPORT, PrivateStore, StorageError, nhl_goalies_path, nhl_path

SOURCE = "MoneyPuck.com, usage non commercial"
TEAMS_URL = "https://moneypuck.com/moneypuck/playerData/careers/gameByGame/all_teams.csv"
GOALIES_URL = "https://peter-tanner.com/moneypuck/downloads/seasonPlayersSummary/goalies/{}.zip"
SEASONS = tuple(range(2018, 2027))  # année de début
CURRENT = 2026
LIMIT = 700_000_000
COLUMNS = "id|jour|domicile|exterieur|buts_dom|buts_ext|xg_dom|xg_ext|tirs_dom|tirs_ext|duree|phase_finale"
TEAM_COLUMNS = {"team", "opposingTeam", "season", "gameId", "gameDate", "home_or_away", "situation", "iceTime",
                "xGoalsFor", "xGoalsAgainst", "goalsFor", "goalsAgainst", "shotsOnGoalFor", "shotsOnGoalAgainst",
                "playoffGame"}
GOALIE_COLUMNS = {"playerId", "season", "gameId", "playerTeam", "situation", "icetime", "xGoals", "goals"}
OLD = {"S.J": "SJS", "T.B": "TBL", "L.A": "LAK", "N.J": "NJD"}


class NhlError(Exception):
    """Message fixe et publiable."""


def download(url):
    """Un seul téléchargement par fichier, dans un fichier temporaire effacé à la fin."""
    out = tempfile.TemporaryFile()
    try:
        with urlopen(Request(url, headers={"User-Agent": "Value-Edge (usage personnel, non commercial)"}), timeout=90) as r:
            size = 0
            while block := r.read(1 << 20):
                size += len(block)
                if size > LIMIT:
                    raise NhlError("Fichier source trop grand.")
                out.write(block)
    except HTTPError as e:
        raise NhlError(f"Téléchargement refusé par la source ({e.code}).") from None
    except (URLError, TimeoutError, OSError):
        raise NhlError("Source indisponible.") from None
    out.seek(0)
    return out


def table(stream, columns):
    reader = csv.DictReader(stream)
    missing = columns - set(reader.fieldnames or [])
    if missing:
        raise NhlError("Colonnes absentes de la source : " + ", ".join(sorted(missing)) + ".")
    return reader


def code(team):
    return OLD.get(team, team)


def games(stream):
    """Une ligne par match, vue de l'équipe à domicile."""
    out = {s: {} for s in SEASONS}
    for r in table(stream, TEAM_COLUMNS):
        season = int(r["season"])
        if season not in out or r["situation"] != "all" or r["home_or_away"] != "HOME":
            continue
        day = datetime.strptime(r["gameDate"], "%Y%m%d").date()
        home, away = code(r["team"]), code(r["opposingTeam"])
        score = [int(float(r[k])) for k in ("goalsFor", "goalsAgainst")]
        if r["gameId"] in out[season] or home == away or min(score) < 0:
            raise NhlError("Match incohérent dans la source.")
        out[season][r["gameId"]] = "|".join(map(str, (
            r["gameId"], day, home, away, *score, f"{float(r['xGoalsFor']):.2f}", f"{float(r['xGoalsAgainst']):.2f}",
            int(float(r["shotsOnGoalFor"])), int(float(r["shotsOnGoalAgainst"])), int(float(r["iceTime"])),
            int(float(r["playoffGame"])))))
    return out


def goalies(stream, season):
    """Une ligne par gardien et par match, toutes situations confondues."""
    rows = set()
    for r in table(stream, GOALIE_COLUMNS):
        if r["situation"] == "all" and int(r["season"]) == season and float(r["icetime"]) > 0:
            rows.add("|".join((r["gameId"], code(r["playerTeam"]), r["playerId"], str(int(float(r["icetime"]))),
                               f"{float(r['xGoals']):.2f}", str(int(float(r["goals"]))))))
    return sorted(rows)


def unzip(stream):
    with zipfile.ZipFile(stream) as z:
        names = [i for i in z.infolist() if i.filename.lower().endswith(".csv") and "__MACOSX" not in i.filename]
        if len(names) != 1 or names[0].file_size > LIMIT:
            raise NhlError("Archive des gardiens inattendue.")
        return io.StringIO(z.read(names[0]).decode("utf-8-sig"))


def save(store, path, data, season):
    old, sha = store.read_nhl(path)
    if old is not None and season != CURRENT:
        return  # saison passée : jamais réécrite
    if old != data:
        store.write_nhl(path, data, sha)


def run(store, get=download):
    report = {"source": SOURCE, "retrieved_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat(), "seasons": {}}
    with get(TEAMS_URL) as raw:
        found = games(io.TextIOWrapper(raw, encoding="utf-8-sig", newline=""))
    for season in SEASONS:
        rows = sorted(found[season].values(), key=lambda r: (r.split("|")[1], r))
        if not rows:
            raise NhlError("Saison NHL absente de la source.")
        with get(GOALIES_URL.format(season)) as raw:
            nets = goalies(unzip(raw), season)
        known = {r.split("|")[0] for r in nets}
        parts = [r.split("|") for r in rows]
        report["seasons"][str(season)] = {
            "games": len(rows), "playoffs": sum(p[11] == "1" for p in parts), "ties": sum(p[4] == p[5] for p in parts),
            "teams": len(Counter(p[2] for p in parts)), "without_goalie": sum(p[0] not in known for p in parts),
            "first": parts[0][1], "last": parts[-1][1]}
        save(store, nhl_path(season), {"source": SOURCE, "season": season, "columns": COLUMNS, "rows": rows}, season)
        save(store, nhl_goalies_path(season), {"source": SOURCE, "season": season, "columns":
             "match|equipe|gardien|temps|xg_contre|buts_contre", "rows": nets}, season)
    _, sha = store.read_nhl(NHL_REPORT)
    store.write_nhl(NHL_REPORT, report, sha)
    return report


def run_current(store, at, get=download):
    """Résultats de la saison en cours, relus seulement s'ils ont plus de cinq heures."""
    path = nhl_path(CURRENT)
    old, sha = store.read_nhl(path)
    if old and "read_at" in old and at - datetime.fromisoformat(old["read_at"]) < timedelta(hours=5):
        return
    with get(TEAMS_URL) as raw:
        rows = games(io.TextIOWrapper(raw, encoding="utf-8-sig", newline=""))[CURRENT]
    rows = sorted(rows.values(), key=lambda r: (r.split("|")[1], r))
    known = {r.split("|")[0] for r in rows}
    if not rows or old and not {r.split("|")[0] for r in old["rows"]} <= known:
        raise NhlError("Résultats précédents absents, ancien relevé conservé.")
    store.write_nhl(path, {"source": SOURCE, "season": CURRENT, "read_at": at.isoformat(), "columns": COLUMNS, "rows": rows}, sha)


def main():
    try:
        run(PrivateStore(os.environ.pop("VALUE_EDGE_DATA_TOKEN", "").strip()))
        print("Relevé NHL terminé. Bilan dans le dépôt privé.")
        return 0
    except (NhlError, StorageError) as exc:
        print("Relevé NHL impossible. " + str(exc))
        return 1
    except Exception:
        print("Relevé NHL impossible. Aucun détail privé affiché.")
        return 1


if __name__ == "__main__":
    sys.exit(main())
