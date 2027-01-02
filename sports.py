"""Pages Basket et Hockey : mise en forme seulement. Aucun réseau, aucun calcul de modèle."""
from datetime import datetime, timezone
from html import escape

NB = "\u00a0"
NBA = {"Atlanta Hawks": "Atlanta", "Boston Celtics": "Boston", "Brooklyn Nets": "Brooklyn", "Charlotte Hornets": "Charlotte",
       "Chicago Bulls": "Chicago", "Cleveland Cavaliers": "Cleveland", "Dallas Mavericks": "Dallas", "Denver Nuggets": "Denver",
       "Detroit Pistons": "Detroit", "Golden State Warriors": "Golden State", "Houston Rockets": "Houston",
       "Indiana Pacers": "Indiana", "LA Clippers": "LA Clippers", "Los Angeles Lakers": "LA Lakers", "Memphis Grizzlies": "Memphis",
       "Miami Heat": "Miami", "Milwaukee Bucks": "Milwaukee", "Minnesota Timberwolves": "Minnesota",
       "New Orleans Pelicans": "New Orleans", "New York Knicks": "New York", "Oklahoma City Thunder": "Oklahoma City",
       "Orlando Magic": "Orlando", "Philadelphia 76ers": "Philadelphie", "Phoenix Suns": "Phoenix",
       "Portland Trail Blazers": "Portland", "Sacramento Kings": "Sacramento", "San Antonio Spurs": "San Antonio",
       "Toronto Raptors": "Toronto", "Utah Jazz": "Utah", "Washington Wizards": "Washington"}


def when(value):
    return datetime.fromisoformat(value).astimezone(timezone.utc)  # Dakar = UTC


def checked_hockey(ledger):
    """Refuse un registre incohérent plutôt que d'afficher une analyse douteuse."""
    if ledger is None:
        return None
    if ledger["schema"] != 1:
        raise ValueError
    for e in ledger["games"].values():
        if not 0 < e["p"] < 1 or not when(e["computed"]) < when(e["start"]) or (e["state"] == "termine") != (e["score"] is not None):
            raise ValueError
        if e.get("plus") and (not 0 < e["plus"]["p"] < 1 or len(e["plus"]["gardiens"]) != 2):
            raise ValueError
    return ledger


def percents(p):
    home = round(100 * p)
    return home, 100 - home


def hockey_days(ledger):
    """Matchs regroupés par jour de Dakar : à venir d'abord, puis les derniers joués."""
    games = sorted((ledger or {}).get("games", {}).values(), key=lambda e: (e["start"], e["home"]))
    coming, done = {}, {}
    for e in games:
        if e["state"] in ("avant", "fige"):
            coming.setdefault(when(e["start"]).date(), []).append(e)
        elif e["state"] == "termine":
            done.setdefault(when(e["start"]).date(), []).append(e)
    return coming, dict(sorted(done.items(), reverse=True)[:2])


def hockey_record(ledger):
    """Bilan hors tirs au but, comme à l'examen."""
    done = [e for e in (ledger or {}).get("games", {}).values() if e["state"] == "termine" and e["score"][0] != e["score"][1]]
    good = lambda p, e: (p > .5) == (e["score"][0] > e["score"][1])
    booked = [e for e in done if e.get("book")]
    return {"n": len(done), "hits": sum(good(e["p"], e) for e in done),
            "both": len(booked), "same": sum(good(e["p"], e) for e in booked), "book": sum(good(e["book"], e) for e in booked)}


def hockey_trial(ledger):
    """Essai avec absents et gardiens, comparé au modèle validé sur les mêmes matchs, hors tirs au but."""
    done = [e for e in (ledger or {}).get("games", {}).values() if e["state"] == "termine" and e.get("plus") and e["score"][0] != e["score"][1]]
    good = lambda p, e: (p > .5) == (e["score"][0] > e["score"][1])
    return len(done), sum(good(e["plus"]["p"], e) for e in done), sum(good(e["p"], e) for e in done)


def result(e):
    h, a = e["score"]
    if h == a:
        return f"{h}–{a}, tirs au but"
    return f"{h}–{a}, modèle : " + ("bon" if (e["p"] > .5) == (h > a) else "raté")


def absent(names):
    return ", ".join(f"{escape(n)} ({escape(str(pos or ''))}, {state})" for n, pos, state in names) or "aucun signalé"


def validated(nba):
    """Ne garde que les prévisions du modèle NBA validé (`v`) ; celles de l'ancien modèle sont seulement comptées à part."""
    if not nba:
        return nba
    games = nba["games"]
    return {**nba, "games": {k: {**e, "p": e["v"]} for k, e in games.items() if "v" in e},
            "before": basket_record({"games": {k: e for k, e in games.items() if "v" not in e}})}


def basket_days(nba):
    """Prochains matchs et derniers résultats, par jour, avec la prévision du modèle quand elle existe."""
    season, known = nba["season"], nba["games"]
    for e in known.values():
        if not 0 < e["p"] < 1 or not when(e["computed"]) < when(e["start"]):
            raise ValueError
    chance = lambda ident: known[ident]["p"] if ident in known and known[ident]["state"] != "reporte" else None
    teams = {k: NBA.get(v, v) for k, v in season["teams"].items()}
    coming, done = {}, {}
    for line in season.get("next", []):
        ident, _, start, home, away = line.split("|")
        t = when(start)
        coming.setdefault(t.date(), []).append((t, teams.get(home, "?"), teams.get(away, "?"), chance(ident)))
    last = sorted({r.split("|")[1] for r in season["rows"]})[-2:]
    for line in season["rows"]:
        ident, day, home, away, hp, ap, periods, *_ = line.split("|")
        if day in last:
            done.setdefault(day, []).append((teams.get(home, "?"), teams.get(away, "?"), int(hp), int(ap), int(periods) > 4, chance(ident)))
    order = lambda g: g[:3]
    return ({k: sorted(v, key=order) for k, v in sorted(coming.items())},
            {k: sorted(v, key=order) for k, v in sorted(done.items(), reverse=True)})


def basket_result(x, y, more, p):
    return f"{x}–{y}" + (" après prolongation" if more else "") + ("" if p is None else ", modèle : " + ("bon" if (p > .5) == (x > y) else "raté"))


def basket_record(nba):
    """Tous les matchs affichés et terminés, premier soir compris."""
    done = [e for e in ((nba or {}).get("games") or {}).values() if e["state"] == "termine"]
    return sum((e["p"] > .5) == (e["score"][0] > e["score"][1]) for e in done), len(done)
