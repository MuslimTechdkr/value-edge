"""Saison en cours de huit championnats chez football-data.co.uk, pour le modèle P1. Dépôt privé.

Même accord et même rythme que la Süper Lig : un fichier par championnat, mardi et vendredi seulement.
"""
from datetime import datetime, timedelta, timezone
import os
import sys
import time

from private_store import PrivateStore, StorageError, UK_LEAGUES, uk_current_path
import stats_data
import stats_model
from turkey_live import RETRY, SEASON, SLOTS, last_slot, moment, pairs
from uk_data import PAUSE, UkError, download, need, parse

CODES = tuple(c for c in UK_LEAGUES if c != "TSL")


def due(saved, at):
    if not saved:
        return True
    tried = moment(saved.get("tried") or saved["read"])
    return tried < last_slot(at, SLOTS) or not saved.get("ok", True) and at - tried >= RETRY


class LiveStore(PrivateStore):
    def read(self, code):
        return self._read(uk_current_path(code))

    def write(self, code, value, sha):
        self._write(uk_current_path(code), value, sha, "Relever la saison en cours")


def run(store, at, get=download, sleep=time.sleep):
    """Rend (championnats relevés, championnats en défaut). Un défaut garde l'ancien relevé, nouvel essai six heures après."""
    done, trouble = [], []
    for code in CODES:
        saved, sha = store.read(code)
        if not due(saved, at):
            continue
        if done or trouble:
            sleep(PAUSE)
        new = {**(saved or {"schema": 1, "season": SEASON, "league": code, "results": [], "read": None}), "tried": at.isoformat()}
        try:
            text = get(f"/mmz4281/2627/{UK_LEAGUES[code]}.csv")
            rows = parse(code, SEASON, text, least=1)
            need(pairs(new["results"]) <= pairs(rows), "Résultats précédents absents.")
            new.update(results=rows, read=at.isoformat(), ok=True)
            if code in stats_model.LEAGUES:
                try:
                    new["stats"] = stats_data.lines(text, SEASON)
                except stats_data.StatsError:
                    pass  # les cotes restent utiles sans les fautes et les cartons
            done.append(code)
        except UkError:
            new["ok"] = False
            trouble.append(code)
        if new["read"]:
            store.write(code, new, sha)
    return done, trouble


def main():
    try:
        done, trouble = run(LiveStore(os.environ.pop("VALUE_EDGE_DATA_TOKEN", "").strip()),
                            datetime.now(timezone.utc).replace(microsecond=0))
        print("Saisons en cours relevées." if done else "Saisons en cours déjà à jour.")
        if trouble:
            print("Championnats gardés en l'état : " + ", ".join(trouble))
        return 1 if trouble else 0
    except StorageError as exc:
        print("Saisons en cours non mises à jour. " + str(exc))
    except Exception:
        print("Saisons en cours non mises à jour. Aucun détail privé affiché.")
    return 1


if __name__ == "__main__":
    sys.exit(main())
