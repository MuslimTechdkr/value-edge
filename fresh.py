"""Après une mise à jour du dépôt, Streamlit relit app.py mais garde les autres fichiers en mémoire.

Sans ce nettoyage, la nouvelle page cherche des fonctions absentes de l'ancien code (panne du 31/12/2026).
"""
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent
_seen = None


def drop_old_modules(root=ROOT):
    """Oublie les modules du site si un fichier a changé depuis le dernier passage. Vrai si nettoyage fait."""
    global _seen
    stamp = tuple(sorted((p.name, p.stat().st_mtime_ns, p.stat().st_size) for p in root.glob("*.py")))
    changed, _seen = _seen is not None and stamp != _seen, stamp
    if changed:
        for name, module in list(sys.modules.items()):
            file = getattr(module, "__file__", None)
            if name not in ("__main__", __name__) and file and Path(file).resolve().parent == root:
                sys.modules.pop(name, None)
    return changed
