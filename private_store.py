"""GitHub Contents API : données privées uniquement, aucun fichier local."""
import base64
import binascii
import json
import re
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, Request, build_opener

from season_store import BACKFILL, CODES, CURRENT, PRIOR, season_path

REPOSITORY = "MuslimTechdkr/value-edge-data"
BASE = "https://api.github.com/repos/" + REPOSITORY
LATEST_PATH = "data/latest.json"
TURKEY_PATH = "data/turkey_confirmed.json"
PREDICTIONS_PATH = "history/predictions/2026-27.json"
MAX_BYTES = 750000
PROBE_PATH = "history/football-data.org/probe-leagues.json"
SEASON_PATHS = {season_path(c, s) for c in CODES for s in (CURRENT, PRIOR)} | {season_path(c, s) for c, s in BACKFILL} | {PROBE_PATH}
LEAGUE_PATHS = {f"history/leagues/{c}.json" for c in {*CODES, *(c for c, _ in BACKFILL)} - {"PL", "FL1"}} | {
    "history/leagues/exam-claim.json", "history/leagues/exam-report.json"}
NBA_REPORT = "history/nba/report.json"
NBA_CLAIM, NBA_EXAM = "history/nba/exam-claim.json", "history/nba/exam-report.json"
NBA_FORECASTS = "history/nba/forecasts-2026.json"
NBA_INJURIES, NBA_ODDS = "history/nba/injuries-2026.json", "history/nba/odds-2026.json"
NBA_PATHS = {f"history/nba/{y}.json" for y in range(2018, 2027)} | {NBA_REPORT, NBA_INJURIES, NBA_ODDS, NBA_CLAIM, NBA_EXAM, NBA_FORECASTS} | {
    f"history/nba/players-{y}.json" for y in range(2019, 2027)}


def nba_path(season):
    return f"history/nba/{season}.json"


def nba_players_path(season):
    return f"history/nba/players-{season}.json"

def nhl_path(season):
    return f"history/nhl/{season}.json"


def nhl_goalies_path(season):
    return f"history/nhl/goalies-{season}.json"


NHL_REPORT = "history/nhl/report.json"
SAMPLE_ODDS = "history/odds/sample-2025-26.json"  # Odds-API.io, CC BY 4.0
NHL_LIVE = "history/nhl/live-2026.json"
NHL_CLAIM, NHL_EXAM = "history/nhl/exam-claim.json", "history/nhl/exam-report.json"
NHL_PATHS = {f(y) for y in range(2018, 2027) for f in (nhl_path, nhl_goalies_path)} | {NHL_REPORT, NHL_CLAIM, NHL_EXAM, NHL_LIVE}


XG_LEAGUES = {"PL": ("England", "Premier League"), "FL1": ("France", "Ligue 1"), "PD": ("Spain", "La Liga"),
              "SA": ("Italy", "Serie A"), "BL1": ("Germany", "Bundesliga"), "PPL": ("Portugal", "Primeira Liga"),
              "DED": ("Netherlands", "Eredivisie")}


def xg_path(code):
    return f"history/xg/{code}.json"


XG_PATHS = {xg_path(c) for c in XG_LEAGUES}

# football-data.co.uk, permission écrite du 1er janvier 2027 : usage privé, non commercial
UK_LEAGUES = {"PL": "E0", "FL1": "F1", "PD": "SP1", "SA": "I1", "BL1": "D1", "PPL": "P1", "DED": "N1", "ELC": "E1", "TSL": "T1"}
UK_REPORT = "history/uk/report.json"
UK_LIVE = "history/uk/live-TSL.json"  # saison en cours, deux relevés par semaine
UK_P1_CLAIM, UK_P1_EXAM = "history/uk/p1-claim.json", "history/uk/p1-report.json"
UK_CLAIM, UK_EXAM = "history/uk/exam-claim.json", "history/uk/exam-report.json"


def uk_path(code):
    return f"history/uk/{code}.json"


def uk_current_path(code):
    return f"history/uk/2026-27-{code}.json"


def stats_path(code):
    return f"history/stats/{code}.json"


STATS_LIVE = "history/stats/live.json"
SCORERS_PATH = "history/scorers/live.json"
STATS_PATHS = {stats_path(c) for c in ("PL", "PD", "SA", "BL1", "FL1")} | {STATS_LIVE, SCORERS_PATH}
UK_PATHS = {f(c) for c in UK_LEAGUES for f in (uk_path, uk_current_path)} | {
    UK_REPORT, UK_CLAIM, UK_EXAM, UK_LIVE, UK_P1_CLAIM, UK_P1_EXAM, SAMPLE_ODDS}


class StorageError(Exception):
    """Messages fixes, sans contenu de réponse ni identifiant."""


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


class PrivateStore:
    def __init__(self, token):
        if not isinstance(token, str) or not re.fullmatch(r"github_pat_[A-Za-z0-9_]+", token):
            raise StorageError("Jeton de données absent ou format non accepté")
        self._token = token
        self._opener = build_opener(NoRedirect)

    def _request(self, path, method="GET", payload=None, missing_ok=False):
        req = Request(BASE + path, method=method,
                      data=json.dumps(payload).encode() if payload is not None else None,
                      headers={"Authorization": "Bearer " + self._token,
                               "Accept": "application/vnd.github+json",
                               "X-GitHub-Api-Version": "2022-11-28",
                               "Content-Type": "application/json"})
        try:
            with self._opener.open(req, timeout=20) as response:
                raw = response.read(2_000_001)
            if len(raw) > 2_000_000:
                raise StorageError("Réponse GitHub trop grande")
            return json.loads(raw)
        except HTTPError as exc:
            if exc.code == 404 and missing_ok:
                return None
            raise StorageError(f"Accès au stockage refusé ou indisponible ({exc.code})") from None
        except (URLError, TimeoutError, OSError, ValueError):
            raise StorageError("Connexion au stockage indisponible") from None

    def verify_private(self):
        repo = self._request("")
        if (not isinstance(repo, dict) or repo.get("full_name") != REPOSITORY
                or repo.get("private") is not True or repo.get("visibility") != "private"
                or repo.get("default_branch") != "main"):
            raise StorageError("Stockage refusé : dépôt privé dédié et branche main requis")
        # Ne pas confondre un dépôt non initialisé avec un fichier encore absent.
        branch = self._request("/branches/main")
        if not isinstance(branch, dict) or branch.get("name") != "main":
            raise StorageError("Branche de stockage non disponible")

    def _read(self, path):
        if path not in {LATEST_PATH, TURKEY_PATH, PREDICTIONS_PATH} | SEASON_PATHS | LEAGUE_PATHS | NBA_PATHS | NHL_PATHS | XG_PATHS | UK_PATHS | STATS_PATHS:
            raise StorageError("Chemin de stockage non autorisé")
        self.verify_private()
        obj = self._request("/contents/" + path + "?ref=main", missing_ok=True)
        if obj is None:
            return None, None
        try:
            if (obj["type"] != "file" or obj["path"] != path or obj["encoding"] != "base64"
                    or not re.fullmatch(r"[a-f0-9]{40}", obj["sha"])):
                raise ValueError
            raw = base64.b64decode("".join(obj["content"].split()), validate=True)
            if len(raw) > MAX_BYTES:
                raise ValueError
            return json.loads(raw), obj["sha"]
        except (KeyError, TypeError, AttributeError, ValueError, binascii.Error):
            raise StorageError("Fichier privé illisible, aucune modification") from None

    def read_latest(self):
        return self._read(LATEST_PATH)

    def read_turkey(self):
        return self._read(TURKEY_PATH)[0]

    def read_turkey_live(self):
        return self._read(UK_LIVE)[0]

    def read_season(self, path):
        if path not in SEASON_PATHS:
            raise StorageError("Saison non autorisée")
        return self._read(path)

    def write_season(self, path, batch, previous_sha):
        if path not in SEASON_PATHS:
            raise StorageError("Saison non autorisée")
        self._write(path, batch, previous_sha, "Actualiser les résultats privés")

    def read_nba(self, path):
        if path not in NBA_PATHS:
            raise StorageError("Fichier NBA non autorisé")
        return self._read(path)

    def read_sample_odds(self):
        return self._read(SAMPLE_ODDS)[0]

    def write_nba(self, path, batch, previous_sha):
        if path not in NBA_PATHS:
            raise StorageError("Fichier NBA non autorisé")
        self._write(path, batch, previous_sha, "Relevé NBA privé")

    def read_nhl(self, path):
        if path not in NHL_PATHS:
            raise StorageError("Fichier NHL non autorisé")
        return self._read(path)

    def write_nhl(self, path, batch, previous_sha):
        if path not in NHL_PATHS:
            raise StorageError("Fichier NHL non autorisé")
        self._write(path, batch, previous_sha, "Relevé NHL privé")

    def read_xg(self, path):
        if path not in XG_PATHS:
            raise StorageError("Fichier xG non autorisé")
        return self._read(path)

    def write_xg(self, path, batch, previous_sha):
        if path not in XG_PATHS:
            raise StorageError("Fichier xG non autorisé")
        self._write(path, batch, previous_sha, "Buts attendus privés")

    def write_latest(self, batch, previous_sha):
        self._write(LATEST_PATH, batch, previous_sha, "Actualiser le calendrier privé")

    def _write(self, path, batch, previous_sha, message):
        raw = json.dumps(batch, ensure_ascii=False, indent=2).encode("utf-8") + b"\n"
        if len(raw) > MAX_BYTES:
            raise StorageError("Lot trop grand, ancien lot conservé")
        if self._token.encode() in raw:
            raise StorageError("Lot refusé pour protéger les identifiants")
        self.verify_private()
        payload = {"message": message, "branch": "main",
                   "content": base64.b64encode(raw).decode("ascii"),
                   "committer": {"name": "Value Edge", "email": "41898282+github-actions[bot]@users.noreply.github.com"}}
        if previous_sha is not None:
            if not re.fullmatch(r"[a-f0-9]{40}", previous_sha):
                raise StorageError("Version de stockage invalide")
            payload["sha"] = previous_sha
        self._request("/contents/" + path, "PUT", payload)


def read_for_app(token):
    """Lecture seule ; aucune clé fournisseur et aucune écriture."""
    return PrivateStore(token).read_latest()[0] if token else None


def read_predictions_for_app(token):
    """Lecture seule du registre des analyses."""
    return PrivateStore(token)._read(PREDICTIONS_PATH)[0] if token else None


def read_stats_for_app(token):
    """Lecture seule : fautes, tirs et cartons attendus."""
    return PrivateStore(token)._read(STATS_LIVE)[0] if token else None


def read_scorers_for_app(token):
    """Lecture seule : buteurs probables."""
    return PrivateStore(token)._read(SCORERS_PATH)[0] if token else None


def read_hockey_for_app(token):
    """Lecture seule des analyses NHL."""
    return PrivateStore(token)._read(NHL_LIVE)[0] if token else None


def read_basket_for_app(token):
    """Lecture seule : matchs NBA et prévisions."""
    if not token:
        return None
    store = PrivateStore(token)
    season, trial = store._read(nba_path(2026))[0], store._read(NBA_FORECASTS)[0] or {}
    return {"season": season, "games": trial.get("games", {}), "target": trial.get("target", 300), "updated": trial.get("updated"),
            "verdict": (trial.get("valide") or {}).get("verdict")}
