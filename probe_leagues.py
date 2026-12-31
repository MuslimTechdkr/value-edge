"""Relevé manuel, une fois, des saisons passées des autres ligues. Aucun calcul de performance."""
import json
import os
import sys

from collect import Client, FeedError, now
from private_store import PROBE_PATH, PrivateStore, StorageError
from season_store import BACKFILL, SeasonError, clubs, ensure_no_loss, season_path, snapshot


def run(store, client, key):
    client.retries = 0
    report, stop = {"source": "football-data.org", "retrieved_at": now().isoformat(), "seasons": {}}, False
    for code, season in BACKFILL:
        name = f"{code} {season}"
        if stop:
            report["seasons"][name] = {"status": "not_attempted"}
            continue
        try:
            data = snapshot(code, season, client.read(f"/{code}/matches?season={season[:4]}"), now())
            if key in json.dumps(data):
                raise SeasonError("Lot refusé")
            path = season_path(code, season)
            old, sha = store.read_season(path)
            ensure_no_loss(old, data)
            store.write_season(path, data, sha)
            total, count = clubs(code)*(clubs(code)-1), len(data["results"])
            report["seasons"][name] = {"status": "complete" if count == total else "partial",
                                       "played": count, "expected": total}
        except FeedError as exc:
            reason = next((s for s in ("401", "403", "429", "404") if f"({s})" in str(exc)), "unavailable")
            report["seasons"][name] = {"status": reason}
            stop = reason in ("401", "429")
        except (SeasonError, StorageError) as exc:
            report["seasons"][name] = {"status": str(exc)}
        except Exception:
            report["seasons"][name] = {"status": "invalid"}
    _, sha = store.read_season(PROBE_PATH)
    store.write_season(PROBE_PATH, report, sha)
    return report


def main():
    try:
        key = os.environ.pop("FOOTBALL_DATA_API_KEY").strip()
        run(PrivateStore(os.environ.pop("VALUE_EDGE_DATA_TOKEN").strip()), Client(key), key)
        print("Relevé terminé. Bilan dans le dépôt privé.")
        return 0
    except Exception:
        print("Relevé indisponible. Aucun détail privé affiché.")
        return 1


if __name__ == "__main__":
    sys.exit(main())
