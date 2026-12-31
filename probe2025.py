"""Contrôle explicite et manuel de l'accès 2025/26 ; aucune fusion des sources."""
import json
import os
import sys
from collect import Client, FeedError, now
from history3a import HistoryStore, PROBE
from season_store import PRIOR, season_path, snapshot, ensure_no_loss, SeasonError


CODES = {"PL": 20, "FL1": 18}


def run(store, client, key):
    report = {"source": "football-data.org", "season": PRIOR, "retrieved_at": now().isoformat(), "leagues": {}}
    client.retries = 0
    stop = False
    for code, n in CODES.items():
        if stop:
            report["leagues"][code] = {"status": "not_attempted"}
            continue
        try:
            data = snapshot(code, PRIOR, client.read(f"/{code}/matches?season=2025"), now())
            path = season_path(code, PRIOR)
            old, sha = store.read_season(path)
            ensure_no_loss(old, data)
            if key in json.dumps(data):
                raise SeasonError("Lot refusé")
            store.write_season(path, data, sha)
            count = len(data["results"])
            report["leagues"][code] = {"status": "complete" if count == n*(n-1) else "partial", "played": count}
        except FeedError as exc:
            msg = str(exc)
            reason = next((s for s in ("401","403","429","404") if f"({s})" in msg), "unavailable")
            report["leagues"][code] = {"status": reason}
            stop = reason in ("401", "429")
        except Exception:
            report["leagues"][code] = {"status": "invalid_or_storage_failure"}
    _, sha = store.read(PROBE)
    store.write(PROBE, report, sha)
    return all(v["status"] == "complete" for v in report["leagues"].values())


def main():
    try:
        key = os.environ.pop("FOOTBALL_DATA_API_KEY")
        store = HistoryStore(os.environ.pop("VALUE_EDGE_DATA_TOKEN"))
        ok = run(store, Client(key), key)
        print("Vérification historique terminée. Résultat dans le dépôt privé.")
        return 0 if ok else 1
    except Exception:
        print("Vérification historique indisponible. Aucun détail privé publié.")
        return 1


if __name__ == "__main__":
    sys.exit(main())
