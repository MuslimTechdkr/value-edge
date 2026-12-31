"""Validation privée. Aucun endpoint final ou calendrier courant dans ce programme."""
import os
import sys
import json
import re
import base64
from history3a import HistoryStore, REGISTRY
from private_store import MAX_BYTES
from model3b import ALLOWED, LEAGUES, archive_path, evaluate, ValidationError

REPORT = "history/lot3b-validation.json"
READ_PATHS = {archive_path(c,s) for c in LEAGUES for s in ALLOWED} | {REGISTRY}


class ValidationStore(HistoryStore):
    def read(self,path):
        if path not in READ_PATHS:
            raise ValidationError("Lecture hors périmètre 3B")
        return super().read(path)

    # Interdire aussi les accès hérités hors liste, même par erreur d'intégration.
    def _read(self,path):
        raise ValidationError("Lecture héritée interdite en 3B")

    def read_latest(self):
        raise ValidationError("Calendrier interdit en 3B")

    def read_season(self, path):
        raise ValidationError("Saison football-data.org interdite en 3B")

    def read_turkey(self):
        raise ValidationError("Source hors périmètre")

    def write_latest(self, *args):
        raise ValidationError("Ecriture hors périmètre")

    def write_season(self, *args):
        raise ValidationError("Ecriture hors périmètre")

    def write(self,path,obj,sha):
        if path != REPORT:
            raise ValidationError("Ecriture hors périmètre")
        # Aucun résultat individuel, seulement le bilan agrégé de validation.
        raw=json.dumps(obj,ensure_ascii=False,separators=(",",":")).encode()
        if len(raw)>MAX_BYTES or self._token.encode() in raw:
            raise ValidationError("Rapport invalide")
        self.verify_private()
        item=self._request("/contents/"+REPORT+"?ref=main",missing_ok=True)
        if item is not None:
            if item.get("path")!=REPORT or not re.fullmatch(r"[a-f0-9]{40}",item.get("sha","")):
                raise ValidationError("Rapport antérieur invalide")
            sha=item["sha"]
        payload={"message":"Bilan privé de validation 3B","branch":"main","content":base64.b64encode(raw).decode()}
        if sha: payload["sha"]=sha
        self._request("/contents/"+REPORT,"PUT",payload)


def main():
    try:
        store=ValidationStore(os.environ.pop("VALUE_EDGE_DATA_TOKEN").strip())
        registry,_=store.read(REGISTRY)
        report=evaluate(lambda p:store.read(p)[0],registry)
        store.write(REPORT,report,None)
        print("Validation 3B terminée ; rapport agrégé dans le dépôt privé. Aucun examen final.")
        return 0
    except Exception:
        print("Validation 3B indisponible ; aucune donnée privée publiée.")
        return 1


if __name__=="__main__":
    sys.exit(main())
