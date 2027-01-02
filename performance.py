"""Lecture et bilan des analyses enregistrées. Aucun réseau, aucune écriture."""
from datetime import datetime, timedelta

WARNING = ("Le modèle se trompe environ une fois sur deux. Ce sont des estimations, "
           "pas des conseils de pari.")
STATES = {"avant", "fige", "termine", "reporte"}
OUTCOMES = ("victoire à domicile", "match nul", "victoire à l'extérieur")


def checked(ledger):
    """Refuse un registre incohérent plutôt que d'afficher une analyse douteuse."""
    if ledger is None:
        return None
    if ledger["schema"] != 1:
        raise ValueError
    for e in ledger["matches"].values():
        if (e["state"] not in STATES or len(e["probs"]) != 3 or not all(0 <= p <= 1 for p in e["probs"])
                or abs(sum(e["probs"]) - 1) > .001
                or not datetime.fromisoformat(e["computed"]) < datetime.fromisoformat(e["kickoff"])
                or (e["state"] == "termine") != (e["result"] is not None)):
            raise ValueError
    return ledger


def percents(probs):
    """Pourcentages entiers dont la somme fait toujours 100."""
    raw = [p * 100 / sum(probs) for p in probs]
    out = [int(x) for x in raw]
    for i in sorted(range(3), key=lambda i: out[i] - raw[i])[:100 - sum(out)]:
        out[i] += 1
    return out


def is_open(ledger, code):
    return bool(ledger and ledger["leagues"].get(code, {}).get("open"))


def is_trial(ledger, code):
    """Examen raté, analyses affichées « à l'essai » et comptées à part."""
    return bool(ledger and ledger["leagues"].get(code, {}).get("trial"))


def find(ledger, item):
    if not (is_open(ledger, item["code"]) or is_trial(ledger, item["code"])):
        return None
    e = ledger["matches"].get(item["id"])
    return e if e and e["day"] == item["day"] and e["state"] != "reporte" else None


def outcome(score):
    return 0 if score[0] > score[1] else 1 if score[0] == score[1] else 2


def pick(probs):
    return max(range(3), key=lambda i: probs[i])


def sentence(e):
    best = pick(e["probs"])
    if e["state"] == "termine":
        good = outcome(e["result"]) == best
        return ("✓ Bon résultat" if good else "✗ Raté") + f" · le modèle voyait : {OUTCOMES[best]}."
    top = max(e["probs"])
    name = (e["home"], "le match nul", e["away"])[best]
    if top < .45:
        return "Match très ouvert, aucune issue ne se détache."
    return f"{'Léger avantage' if top < .55 else 'Avantage'} : {name}."


def why_missing(ledger, item):
    if not ledger or not ledger["leagues"]:
        return "Analyse non disponible pour le moment."
    if not (is_open(ledger, item["code"]) or is_trial(ledger, item["code"])):
        if ledger["leagues"].get(item["code"], {}).get("exam") == "rate":
            return "Pas d'analyse : le modèle a raté son examen sur ce championnat."
        return "Pas d'analyse : le modèle n'a pas été testé sur ce championnat."
    return "Pas d'analyse enregistrée avant ce match. Elle n'est jamais ajoutée après coup."


def ahead(ledger, at):
    return sum(e["state"] == "avant" and datetime.fromisoformat(e["kickoff"]) > at and is_open(ledger, e["code"])
               for e in ledger["matches"].values()) if ledger else 0


def old(ledger, at):
    return at - datetime.fromisoformat(ledger["updated"]) > timedelta(hours=24)


def short_day(value):
    return datetime.fromisoformat(value).strftime("%d/%m/%Y") if value else "non disponible"


def rate(k, n):
    return f"{round(100 * k / n)} %" if n else "—"


def live(ledger, trial=None):
    """Bilan des ligues ouvertes, ou de la seule ligue à l'essai demandée."""
    done = [e for e in ledger["matches"].values() if e["state"] == "termine"
            and (e["code"] == trial if trial else not is_trial(ledger, e["code"]))] if ledger else []
    done.sort(key=lambda e: (e["kickoff"], e["id"]), reverse=True)
    last = []
    for e in done[:20]:
        best = pick(e["probs"])
        good = outcome(e["result"]) == best
        last.append((f"{'✓' if good else '✗'} {e['home']} {e['result'][0]}–{e['result'][1]} {e['away']}",
                     f"prévu\u00a0: {('1', 'nul', '2')[best]} ({percents(e['probs'])[best]}\u00a0%)"))
    return {"n": len(done), "last": last,
            "hits": sum(outcome(e["result"]) == pick(e["probs"]) for e in done),
            "ref_hits": sum(outcome(e["result"]) == pick(e["ref"]) for e in done)}


DOUBLE = 75  # double chance affichée à partir de laquelle elle est en jaune et comptée au bilan
DOUBLE_PAST = {"season": "2024-25 et 2025-26", "hits": 2561, "n": 2993}  # test rétrospectif du modèle P1, huit championnats


def side(e):
    """Équipe la plus probable, sans compter le nul : 0 domicile, 2 extérieur."""
    return 0 if e["probs"][0] >= e["probs"][2] else 2


def double(e, team=None):
    """Chance affichée que l'équipe gagne ou fasse match nul. Par défaut, la plus probable des deux."""
    return 100 - percents(e["probs"])[2 - (side(e) if team is None else team)]


def double_record(ledger):
    """Doubles chances nettes des ligues ouvertes, telles qu'annoncées avant le match."""
    done = [e for e in (ledger or {}).get("matches", {}).values() if e["state"] == "termine" and not is_trial(ledger, e["code"]) and double(e) >= DOUBLE]
    return sum(outcome(e["result"]) in (1, side(e)) for e in done), len(done)


SURE = 65  # chance affichée à partir de laquelle un favori entre dans « Les plus sûrs »
SURE_PAST = {"season": "2024-25 et 2025-26", "hits": 706, "n": 900}  # test rétrospectif du modèle P1, huit championnats


def sure(ledger, at):
    """Favoris nets à venir, hors ligues à l'essai : jour -> analyses, la plus nette d'abord."""
    days = {}
    for e in (ledger or {}).get("matches", {}).values():
        if (e["state"] == "avant" and datetime.fromisoformat(e["kickoff"]) > at and is_open(ledger, e["code"])
                and max(percents(e["probs"])) >= SURE):
            days.setdefault(e["day"], []).append(e)
    return {d: sorted(days[d], key=lambda e: (-max(e["probs"]), e["kickoff"], e["id"])) for d in sorted(days)}


def sure_record(ledger):
    """Bons résultats et total de ces favoris, tels qu'annoncés avant le match."""
    done = [e for e in (ledger or {}).get("matches", {}).values() if e["state"] == "termine" and not is_trial(ledger, e["code"])
            and max(percents(e["probs"])) >= SURE]
    return sum(outcome(e["result"]) == pick(e["probs"]) for e in done), len(done)


def new_exam(ledger):
    """Examen du modèle P1, août à décembre 2026."""
    return list(ledger.get("exam_p1", {}).items()) if ledger else []


def exam(ledger):
    return list(ledger.get("exam", {}).items()) if ledger else []
