"""Value Edge · lecture privée côté serveur, sans requête sportive."""
from datetime import date, timedelta
import os
from pathlib import Path
import streamlit as st
import fresh
fresh.drop_old_modules()
import combos
import journal
import markets
import scorers
import sports
import stats_live
import stats_model
from private_store import (read_basket_for_app, read_for_app, read_hockey_for_app, read_predictions_for_app, read_scorers_for_app, read_stats_for_app,
                           StorageError)
import performance as perf
import promises
import views as v
from views import txt
from collect import LEAGUES, EMPTY_TR, stamp, now, visible_turkey, unique_events, blocking_warnings, FeedError

from nhl_live import NAMES as NHL

st.set_page_config(page_title="Value Edge", page_icon="📈", layout="centered")
st.html(Path(__file__).with_name("style.css"))
ND = v.ND
MONTHS = "janvier février mars avril mai juin juillet août septembre octobre novembre décembre".split()
DAYS = "Lundi Mardi Mercredi Jeudi Vendredi Samedi Dimanche".split()
TODAY = now().date()


def label(d):
    return f"{DAYS[d.weekday()]} {d.day} {MONTHS[d.month-1]}"


def instant(value):
    dt = stamp(value)
    return dt.strftime("%d/%m/%Y à %H h %M") if dt else ND


@st.cache_data(ttl=300, show_spinner="Lecture du calendrier…")
def remembered(kind, token):
    """Cinq minutes de mémoire : un filtre touché ne relance pas de lecture privée."""
    return {"calendrier": read_for_app, "analyses": read_predictions_for_app, "hockey": read_hockey_for_app,
            "basket": read_basket_for_app, "statistiques": read_stats_for_app, "buteurs": read_scorers_for_app}[kind](token)


def stored(kind):
    # Le jeton fait partie de la clé : l'ajouter ou le changer agit immédiatement.
    return remembered(kind, os.getenv("VALUE_EDGE_READ_TOKEN", "").strip())


def read_analyses():
    """Une panne des analyses ne masque jamais le calendrier."""
    try:
        return perf.checked(stored("analyses"))
    except (KeyError, TypeError, ValueError, OSError, StorageError, AttributeError):
        return None


def read_other(kind, check=lambda x: x):
    """Une panne d'un sport ne masque jamais les autres."""
    try:
        return check(stored(kind))
    except (KeyError, TypeError, ValueError, OSError, StorageError, AttributeError):
        return None


def read_batch():
    try:
        batch = stored("calendrier")
        if batch is None:
            return None, "Le premier calendrier est en attente de collecte ou de configuration privée."
        if set(batch["leagues"]) != set(LEAGUES) or not stamp(batch["created"]):
            raise ValueError
        for code, entry in batch["leagues"].items():
            if code == "TSL":
                entry["matches"] = visible_turkey(entry.get("matches", []), now())
                if not entry["matches"] and entry.get("state") != "Calendrier reçu":
                    entry.update(state=EMPTY_TR, read=None)
                continue
            entry["matches"] = unique_events(entry.get("matches", []))
            read = stamp(entry.get("read"))
            if read and read.date() != TODAY:
                entry["stale"] = True
        batch.setdefault("warnings", [])
        if batch["day"] != TODAY.isoformat():
            return batch, "Calendrier à actualiser. Archive du " + instant(batch["created"])+"."
        return batch, None
    except (KeyError, TypeError, ValueError, OSError, FeedError, StorageError, AttributeError):
        return None, "Calendrier illisible. Relance les contrôles GitHub Actions."


TR_SOURCE = "football-data.co.uk"
TRIAL_NOTE = ("Examen raté de peu : 46 bons résultats sur 100, contre 42 en choisissant toujours l'équipe à domicile. "
              "L'avantage est trop petit pour être sûr. Ces matchs ne comptent pas dans les combinés.")
SHORT_MONTHS = "JANV. FÉVR. MARS AVRIL MAI JUIN JUIL. AOÛT SEPT. OCT. NOV. DÉC.".split()
HOME = 6  # matchs montrés sur l'accueil ; tous les autres sont dans l'onglet Matchs


def section(title, side=""):
    st.html(v.section(title, side))


def small(text):
    st.html(f'<div class="q-small">{txt(v.fine(text))}</div>')


def when_day(day):
    """« aujourd'hui » ou « dimanche 3 janvier »."""
    return "aujourd’hui" if day == TODAY else label(day).lower()


def day_of(value):
    return date.fromisoformat(value)


def hour(value):
    return stamp(value).strftime("%H:%M")


def rated(good, total):
    return f"{good} sur {total}, {perf.rate(good, total)}".replace(" %", v.NB + "%")


def names_of(e):
    return [journal.short(e["home"]), journal.short(e["away"])]


def tappable(key, html, text, names, action, *args):
    """Carte entière tactile : le bouton du bas couvre toute la carte."""
    with st.container(key=key):
        st.html(html)
        if st.button(f"{text} *{journal.plain(' – '.join(names))}*", key="b-" + key, width="stretch"):
            action(*args)


# --- Analyse détaillée ---

def double_rows(e):
    """Double chance de chaque équipe, puis la variante avec au moins deux buts pour la plus probable."""
    names = {i: journal.short(e[k]) for i, k in ((0, "home"), (2, "away"))}
    first = perf.side(e)
    html = "".join(v.row(f"{names[i]} ou nul", f"{perf.double(e, i)}{v.NB}%") for i in (first, 2 - first))
    if markets.usable(ledger, e):
        html += v.row(f"{names[first]} ou nul, et 2 buts ou plus", f"{100 * markets.double_and_goals(e['goals'], first == 0):.0f}{v.NB}%")
    return html


def no_market():
    return v.block("Modèle vs marché", f'<div class="q-small">Cotes du marché {ND}s pour ce match. Rien n\'est estimé à la place.</div>')


@st.dialog("Analyse du match")
def details(item, info):
    names = [journal.short(t["name"]) for t in item["teams"]]
    score, trial = item.get("score"), perf.is_trial(ledger, item["code"])
    e = perf.find(ledger, item)
    mark = (v.MEASURED if trial else v.VALID) if e else ""
    html = (f'<div class="q-when"><span>{txt(LEAGUES[item["code"]])}</span><b>{txt(label(day_of(item["day"])))}, {txt(item.get("time") or "heure à confirmer")}</b></div>'
            + v.teams(names))
    if score:
        html += f'<div class="q-score"><b>{score[0]}–{score[1]}</b></div>'
    st.html(html)
    fields = v.row("Statut", item["status"])
    if e:
        parts, best = perf.percents(e["probs"]), journal.favourite(e)
        st.html(v.block("Probabilités 1/N/2", v.outcomes((names[0], "Nul", names[1]), parts, best)
                        + f'<p>{txt(perf.sentence({**e, "home": names[0], "away": names[1]}))}</p>', mark))
        st.html(v.block("Double chance", double_rows(e)))
        st.html(no_market())
        fields += (v.row("Buts attendus", " – ".join(v.comma(f"{g:.1f}") for g in e["goals"])) + v.row("Analyse calculée", instant(e["computed"]))
                   + v.row("Résultats jusqu'au", perf.short_day(e["results_until"])))
    else:
        st.html(v.card(txt(perf.why_missing(ledger, item))))
    for team in item["teams"]:
        r = team["rank"]
        pos, pts, played = (r.get(k) for k in ("position", "points", "playedGames"))
        fields += v.row(journal.short(team["name"]), f"{pos}e, {pts} pts, {played} matchs" if all(n is not None for n in [pos, pts, played]) else ND)
    fields += v.row("Journée", item.get("matchday")) + v.row("Absences, compositions", ND)
    if item.get("referee"):
        fields += v.row("Arbitre", item["referee"])
    st.html(v.block("Informations du match", fields))
    if trial:
        st.html(v.card(f"{v.MEASURED}<p>{txt(TRIAL_NOTE)}</p>"))
    if e and any(e["promoted"]):
        small("Nouveau club dans ce championnat cette saison : peu de résultats connus, analyse moins précise.")
    if e:
        small(perf.WARNING + " Le modèle ne connaît ni les absences, ni les compositions, ni la cote de ce match.")
    if item["code"] == "TSL":
        st.link_button("Source : " + TR_SOURCE, item["source"])
    small((TR_SOURCE if item["code"] == "TSL" else "football-data.org") + ", match mis à jour le " + instant(item.get("updated"))
          + ". Relevé le " + instant(item.get("read") or info.get("read"))
          + ". Classement relevé le " + instant(info.get("rank_read")) + ".")


def moved(names, before, after):
    """Effet des absents et des gardiens, en clair."""
    gap = after - before
    if not gap:
        return "Les absents et les gardiens ne changent presque rien ici."
    return f"{names[0] if gap > 0 else names[1]} gagne {abs(gap)} point{'s' if abs(gap) > 1 else ''} par rapport au modèle validé."


@st.dialog("Analyse du match")
def details_hockey(e):
    names, parts = [NHL[e["home"]], NHL[e["away"]]], sports.percents(e["p"])
    st.html(f'<div class="q-when"><span>NHL</span><b>{txt(label(sports.when(e["start"]).date()))}, {hour(e["start"])}</b></div>' + v.teams(names))
    st.html(v.block("Probabilités", v.outcomes(names, parts, 0 if e["p"] >= .5 else 1), v.VALID))
    plus = e.get("plus")
    nets = [f"{x[0]}, {x[1]}" if x else "pas encore annoncé" for x in plus["gardiens"]] if plus else [ND, ND]
    if plus:
        new = sports.percents(plus["p"])
        with_nets = any(plus["gardiens"])
        st.html(v.block("Avec absents et gardiens" if with_nets else "Avec les absents", v.outcomes(names, new, 0 if plus["p"] >= .5 else 1)
                        + f'<p>{txt(moved(names, parts[0], new[0]))}</p>' + "".join(v.row("Gardien, " + n, g) for n, g in zip(names, nets)), v.MEASURED))
    if e.get("book"):
        st.html(v.block("Modèle vs marché", v.versus([e["home"], e["away"]], parts, sports.percents(e["book"]))
                        + '<div class="q-small">Selon le bookmaker, marge retirée. Le marché compte aussi les tirs au but, pas le modèle. Un écart ne prouve pas que le modèle a raison.</div>'))
    else:
        st.html(no_market())
    st.html(v.block("Absents", "".join(f'<div class="q-abs"><b>{txt(n)}</b><span>{sports.absent(x)}</span></div>' for n, x in zip(names, e["absent"]))))
    st.html(v.block("Informations du match", v.row("Statut", "Débuté" if e["state"] == "fige" else "Avant-match") 
                    + v.row("Analyse calculée", instant(e["computed"]))))
    small(("Le chiffre validé ne connaît ni les absents ni les gardiens. Le chiffre « Mesuré » devine la composition, retire les joueurs signalés absents et tient compte du gardien quand il est annoncé. "
           "Son gain est petit. " if plus else "Le modèle ne connaît ni les absents ni le gardien titulaire : regarde-les avant de te faire un avis. ") + "Ce n'est pas un conseil de pari.")


@st.dialog("Analyse du match")
def details_basket(t, home, away, p):
    names, parts = [home, away], sports.percents(p)
    st.html(f'<div class="q-when"><span>NBA</span><b>{txt(label(t.date()))}, {t.strftime("%H:%M")}</b></div>' + v.teams(names))
    st.html(v.block("Probabilités", v.outcomes(names, parts, 0 if p >= .5 else 1), NBA_MARK))
    at_home, chances = markets.basketball(p)
    st.html(v.block("Écart au score", "".join(v.row(f"{names[0 if at_home else 1]} gagne de {n} ou plus", f"{100 * x:.0f}{v.NB}%")
                                              for n, x in zip((4, 7, 10), chances.values())), v.MEASURED))
    st.html(no_market())
    st.html(v.block("Informations du match", v.row("Statut", "Débuté" if t <= now() else "Avant-match") + v.row("Absents connus", "pris en compte par le modèle")))
    small("Le modèle se trompe environ une fois sur trois. Ce n'est pas un conseil de pari.")


# --- Cartes de match ---

def tile(item, place):
    """Carte d'un match de foot : équipes, victoire, nul, double chance, ou score."""
    e, info = perf.find(ledger, item), coverage[item["code"]]
    names = [journal.short(t["name"]) for t in item["teams"]]
    when = item.get("time") or "Heure à confirmer"
    if item["status"] != "Programmé":
        when = item["status"]
    if info.get("stale"):
        when += ", archive"
    parts = perf.percents(e["probs"]) if e else None
    best = journal.favourite(e) if e else None
    score = f"{item['score'][0]}–{item['score'][1]}" if item.get("score") else None
    extra = verdict = ""
    if score and e and e["state"] == "termine":
        real = perf.outcome(e["result"])
        verdict = v.badge("Réussi") if real == best else v.badge("Échec", "rouge")
        if real == 1 != best:
            verdict += v.badge("Double chance réussie", "bleu")
    elif e and not score:
        both = perf.double(e)
        extra = v.double(names[0 if perf.side(e) == 0 else 1], both, both >= perf.DOUBLE)
    tappable(f"carte-{place}-{item['id']}", v.match(LEAGUES[item["code"]], when, names, parts, best, extra, score, verdict),
             "Voir l'analyse" if e else "Voir la fiche", names, details, item, info)


def tile_hockey(e, place):
    names, parts = [NHL[e["home"]], NHL[e["away"]]], sports.percents(e["p"])
    when = hour(e["start"]) + (", débuté" if e["state"] == "fige" else "")
    tappable(f"carte-{place}-nhl-{e['start']}-{e['home']}", v.match("NHL", when, names, parts, 0 if e["p"] >= .5 else 1),
             "Bookmaker et absents", names, details_hockey, e)


def tile_basket(t, home, away, p, place):
    when = t.strftime("%H:%M") + (", débuté" if t <= now() else "")
    tappable(f"carte-{place}-nba-{t.isoformat()}-{home}", v.match("NBA", when, [home, away], sports.percents(p), 0 if p >= .5 else 1),
             "Voir l'analyse", [home, away], details_basket, t, home, away, p)


# --- Combinés et favoris ---

def pick_of(x):
    home, away = journal.short(x["home"]), journal.short(x["away"])
    return (home, f"Nul {home} – {away}", away)[x["pick"]], f"{home} – {away}"


def show_combos(day):
    """Les deux combinés, tout de suite lisibles : chance, cote juste et équipes choisies."""
    found = ((ledger or {}).get("combos") or {}).get(day.isoformat(), {})
    if not found:
        return
    section("Combinés, " + when_day(day))
    details_ = ""
    for kind, name in combos.KINDS.items():
        c = found.get(kind)
        if not c:
            continue
        st.html(v.combo(name, c["state"], combos.chance(c["p"]), combos.odds(c["p"]), [(x["p"], pick_of(x)[0]) for x in c["legs"]], kind == "jour"))
        details_ += f'<h3 class="q-h3">{txt(name)}</h3>'
        for x in sorted(c["legs"], key=lambda x: x["kickoff"]):
            pick, game = pick_of(x)
            details_ += (f'<div class="q-res"><div><b>{txt(pick)}</b><small>{hour(x["kickoff"])}, {txt(game)}{", hockey" if x["code"] == "NHL" else ""}</small></div>'
                         f'<span>{combos.chance(x["p"])}</span></div>')
    with st.expander("Voir les matchs des combinés"):
        st.html(details_)
    if any(x["code"] == "NHL" for c in found.values() for x in c["legs"]):
        small("Au hockey, l'équipe doit gagner avant les tirs au but.")
    small("Cote calculée par le modèle. Un bookmaker paie moins, donc un combiné fait perdre à la longue. "
          "Ce n'est pas un conseil de pari.")


def sure_line(e):
    """Un favori net : heure, équipes, chance."""
    best = journal.favourite(e)
    return v.line(hour(e["kickoff"]), names_of(e), best // 2 if best != 1 else None, perf.percents(e["probs"])[best])


def show_sure():
    """Favoris les plus nets du prochain jour, les jours suivants repliés."""
    days = perf.sure(ledger, now())
    if not days:
        return
    first, *later = days
    section("Les plus sûrs, " + when_day(day_of(first)))
    st.html(v.card("".join(map(sure_line, days[first]))))
    if later:
        with st.expander("Voir les jours suivants"):
            st.html("".join(f'<h3 class="q-h3">{label(day_of(d))}</h3>' + "".join(map(sure_line, days[d])) for d in later))
    good, total = perf.sure_record(ledger)
    past = perf.SURE_PAST
    small(f"Favoris à {perf.SURE}{v.NB}% ou plus. Testé sur deux saisons passées : {perf.rate(past['hits'], past['n'])} de réussite, donc environ un raté sur cinq. "
          + (f"En direct : {good} sur {total}. " if total else "") + "Leurs cotes sont petites : rien ne prouve que parier dessus rapporte.")


def favourites(games):
    """Favoris des prochains matchs d'un sport, le plus net d'abord : (équipe à domicile, équipe à l'extérieur, chance à domicile)."""
    if games:
        section("Les favoris")
        found = sorted(((max(p, 1 - p), h if p >= .5 else a) for h, a, p in games), key=lambda x: (-x[0], x[1]))
        st.html('<div class="q-chips">' + "".join(f'<span{" class=q-on" if round(100 * p) >= 60 else ""}>{txt(n)} <b>{100 * p:.0f}</b></span>' for p, n in found) + "</div>")
        small("Chance de gagner, en %. En vert à partir de 60.")


# --- Marchés ---

def market_lines(kind, e):
    """Lignes d'un match pour le marché choisi."""
    at = hour(e["kickoff"])
    home, away = map(txt, names_of(e))
    if kind == "Buts":
        return [(at, f"{home}<br>{away}", markets.football(e["goals"]).values())]
    if kind == "Par équipe":
        return [(at, home, markets.team(e["goals"][0]).values()), ("", away, markets.team(e["goals"][1]).values())]
    first, chances = markets.handicap(e["goals"])
    best, other_ = (home, away) if first else (away, home)
    return [(at, f"<b>{best}</b><br>{other_}", chances.values())]


MARKETS = {  # titre, colonnes, seuils du vert, aide
    "Buts": ("Buts du match", ("Plus de 1,5 but", "Plus de 2,5 buts", "Les deux marquent"), (85, 65, 65),
             "Chance du « oui », en %. Un 30 veut dire 70 % de chances que non. « Les deux marquent » est le moins fiable : à peine mieux que la moyenne du championnat."),
    "Par équipe": ("Buts d'une seule équipe", ("Plus de 0,5 but", "Plus de 1,5 but", "Plus de 2,5 buts"), (85, 65, 65),
                   "Chance, en %, que l'équipe marque à elle seule au moins 1, 2 ou 3 buts. « Plus de 2,5 » dépasse rarement 65 : même les très grandes équipes y arrivent peu."),
    "Handicap": ("Handicap au foot", ("Favori -1,5", "Favori -2,5", "L'autre +1,5"), (65, 65, 85),
                 "En gras, le favori. -1,5 : il gagne par 2 buts ou plus. -2,5 : par 3 buts ou plus. L'autre +1,5 : l'autre équipe gagne, fait nul ou perd d'un seul but."),
}


def show_football_market(kind):
    title, heads, nets, help_ = MARKETS[kind]
    days = markets.coming(ledger, now())
    first, *later = days or [None]
    section(title + (", " + when_day(day_of(first)) if first else ""))
    if first:
        st.html(v.grid(heads, [x for e in days[first] for x in market_lines(kind, e)], nets, kind == "Buts"))
        if later:
            with st.expander("Voir les jours suivants"):
                for d in later:
                    st.html(f'<h3 class="q-h3">{label(day_of(d))}</h3>' + v.grid(heads, [x for e in days[d] for x in market_lines(kind, e)], nets, kind == "Buts"))
    else:
        st.html(v.card("Aucun match analysé pour l'instant."))
    small(help_ + " En vert : avis net.")


def show_scorers():
    """Joueurs qui ont le plus de chances de marquer. Mesuré, pas validé."""
    book = read_other("buteurs")
    try:
        days, (good, total) = scorers.coming(book, now()), scorers.record(book)
    except (KeyError, TypeError, ValueError, AttributeError):
        days, good, total = {}, 0, 0

    def lines(found):
        return "".join(v.line(hour(g["kickoff"]), [x["name"]], 0, round(100 * x["p"]), f"<small>{txt(' – '.join(names_of(g)))}</small>") for g, x in found)
    first, *later = days or [None]
    section("Buteurs probables" + (", " + when_day(day_of(first)) if first else ""), v.MEASURED)
    st.html(v.card("<b>Jamais sûr.</b> Même le meilleur buteur marque environ un match sur deux. "
                   "Le modèle ne sait pas qui est blessé, suspendu ou remplaçant : vérifie la composition."))
    if first:
        st.html(v.card(lines(days[first])))
        if later:
            with st.expander("Voir les jours suivants"):
                st.html("".join(f'<h3 class="q-h3">{label(day_of(d))}</h3>' + lines(days[d]) for d in later))
    else:
        st.html(v.card("Aucun joueur au-dessus de 35 % pour l'instant."))
    small("Chance de marquer au moins un but, en %. Seuls les joueurs à 35 % ou plus sont proposés. En vert à partir de 50, en bleu en dessous.")
    st.html(v.block("Ce que valent ces chances", v.row("Test, Premier League 2024-25 et 2025-26", rated(*scorers.PAST))
                    + v.row("En direct", f"{good} sur {total}" if total else "aucun match terminé")))
    small("Annoncé en moyenne 43 %, réel 41 %. Testé en Angleterre seulement ; les autres championnats ne sont pas vérifiés. "
          "La cote juste est 100 divisé par le chiffre. Rien ne prouve que parier dessus rapporte, et ce n'est pas un conseil de pari.")


def show_stats():
    """Fautes, tirs et cartons du match. Mesuré, pas validé."""
    book = read_other("statistiques")
    try:
        days, tally = stats_live.coming(book, now()), stats_live.record(book)
        if book and book["model_sha256"] != stats_live.sha():
            raise ValueError
    except (KeyError, TypeError, ValueError, AttributeError):
        days, tally = {}, stats_live.record(None)
    titles = {"fautes": "Fautes", "tirs": "Tirs", "cartons": "Cartons"}

    def rows(games, pairs):
        return [(hour(g["kickoff"]), "<br>".join(map(txt, names_of(g))), [stats_model.over(k, g["mean"][k], x) for k, x in pairs]) for g in games]
    main = [(k, x.main) for k, x in stats_model.STATS.items()]
    first, *later = days or [None]
    section("Fautes, tirs, cartons" + (", " + when_day(day_of(first)) if first else ""), v.MEASURED)
    st.html(v.card("Total des deux équipes. Angleterre, Espagne, Italie, Allemagne et France."))
    nets = (markets.CLEAR, 80, markets.CLEAR)  # plus de 24,5 tirs arrive déjà sept fois sur dix cette saison
    if first:
        heads = [f"Plus de {v.comma(x)} {titles[k].lower()}" for k, x in main]
        st.html(v.grid(heads, rows(days[first], main), nets, True))
        with st.expander("Autres lignes, ce jour"):
            for k, x in stats_model.STATS.items():
                st.html(f'<h3 class="q-h3">{titles[k]}</h3>' + v.grid([f"Plus de {v.comma(n)}" for n in x.lines], rows(days[first], [(k, n) for n in x.lines]),
                                                                       (80 if k == "tirs" else markets.CLEAR,) * 3, True))
        if later:
            with st.expander("Voir les jours suivants"):
                for d in later:
                    st.html(f'<h3 class="q-h3">{label(day_of(d))}</h3>' + v.grid(heads, rows(days[d], main), nets, True))
    else:
        st.html(v.card("Aucun match analysé pour l'instant."))
    small("Chance du « oui », en %. Un 30 veut dire 70 % de chances que non. En vert : avis net, à partir de 65 % (80 % pour les tirs, car plus de 24,5 est fréquent). Un carton jaune ou rouge compte un : "
          "vérifie la règle de ton bookmaker. Les tirs comptent tous les tirs, cadrés ou non.")
    html = ""
    for k, title in titles.items():
        good, total = tally[k]
        html += (f'<h3 class="q-h3">{title}</h3>' + v.row("Test", rated(*stats_model.PAST[k])) + v.row("Cette saison, avant la mise en ligne", rated(*stats_model.NEW[k]))
                 + v.row("En direct", f"{good} sur {total}" if total else "aucun avis net terminé"))
    st.html(v.block("Ce que valent ces chances", html))
    small("Avis nets seulement, sur les lignes 24,5 fautes, 24,5 tirs et 4,5 cartons. Test sur 2024-25 et 2025-26. Le modèle ne connaît ni l'arbitre ni les compositions. "
          "Les corners sont presque imprévisibles : rien n'est affiché. Aucune comparaison avec les cotes : rien ne prouve que parier dessus rapporte.")


def show_nba_market():
    section("Écart en NBA", v.MEASURED)
    rows = []
    for t, h, a, p in [x for found in basket_coming.values() for x in found if x[3] is not None and x[0] > now()]:
        home, chances = markets.basketball(p)
        best, loser = (h, a) if home else (a, h)
        rows.append((t.strftime("%H:%M"), f"<b>{txt(best)}</b><br>contre {txt(loser)}", chances.values()))
    if rows:
        st.html(v.grid(("De 4 ou plus", "De 7 ou plus", "De 10 ou plus"), rows, (markets.CLEAR,) * 3))
        small("Chance que l'équipe en gras gagne avec cet écart, en %. « 7 ou plus » correspond au handicap -6,5. En vert : avis net.")
    else:
        st.html(v.card("Les matchs du soir arrivent dans la journée, environ toutes les trois heures."))


def show_market(kind):
    """Marchés calculés à partir des prévisions déjà affichées ailleurs."""
    if kind in ("Stats", "Buteurs"):
        (show_stats if kind == "Stats" else show_scorers)()
        return
    if kind == "NBA":
        show_nba_market()
    else:
        show_football_market(kind)
    live_ = {**markets.football_record(ledger), "NBA": markets.basketball_record((nba or {}).get("games"))}
    titles = {"Buts": {"+2,5": "Plus ou moins de 2,5 buts", "2 marquent": "Les deux marquent"}, "Par équipe": {"equipe +1,5": "Plus de 1,5 but"},
              "Handicap": {"favori -1,5": "Favori -1,5", "autre +1,5": "L'autre +1,5"}, "NBA": {"NBA": "Écart de 7 points"}}[kind]
    html = ""
    for name, title in titles.items():
        mark = v.MEASURED if name in ("2 marquent", "NBA") else ""
        html += (f'<h3 class="q-h3">{title} {mark}</h3>' + v.row("Test", rated(*markets.PAST[name]))
                 + v.row("En direct", f"{live_[name][0]} sur {live_[name][1]}" if live_[name][1] else "aucun avis net terminé"))
    st.html(v.block("Ce que valent ces chances", html))
    small(f"Chances de {markets.CLEAR} % ou plus seulement. Test sur 2024-25 et 2025-26"
          + (", avec les blessés connus avant le match. " if kind == "NBA" else ". ")
          + "La cote juste est 100 divisé par le chiffre. Rien ne prouve que parier dessus rapporte, et ce n'est pas un conseil de pari.")


# --- Bilan ---

def history(rows):
    """Réussite par jour tant que l'historique a moins de trois semaines, puis par semaine. Huit colonnes au plus."""
    weekly = promises.weeks(rows)
    if len(weekly) >= 3:
        return "Par semaine", [(f"{w.day}/{w.month}", x["hits"], x["n"]) for w, x in reversed(weekly[:8])]
    days = {}
    for day, _, good in rows:
        days.setdefault(day, []).append(good)
    return "Par jour", [(f"{d.day}/{d.month}", sum(days[d]), len(days[d])) for d in sorted(days)[-7:]]


def show_record(kicker, hits, n, rows, compare=""):
    """Performance, graphique et promesses d'un sport."""
    if not n:
        st.html(v.block("Performance, en direct", '<div class="q-small">Aucun match analysé n\'est encore terminé. Chaque analyse est enregistrée avant '
                        "le coup d'envoi, puis comparée au résultat, réussite ou échec.</div>"))
        return
    name, found = history(rows)
    chart = f'<div class="q-small">{name}, réussite en %</div>{v.columns(found)}' if n >= v.LEAST else ""
    st.html(v.performance(hits, n, kicker, chart + compare))
    if n < 100:
        small("Moins de 100 matchs : trop peu pour juger le modèle.")
    x = promises.summary(rows)
    if x:
        st.html(v.block("Promesses tenues ?", v.row("Annoncé par le modèle", f"{100 * x['told']:.0f}{v.NB}%") + v.row("Réel", f"{100 * x['real']:.0f}{v.NB}%")
                        + v.row("Bons résultats", f"{x['hits']} sur {x['n']}") + v.row("Fourchette normale", f"entre {x['normal'][0]} et {x['normal'][1]}")
                        + v.row("Avis", x["view"])))
        with st.expander("Semaine par semaine"):
            st.html("".join(v.row(f"Semaine du {w.day} {MONTHS[w.month - 1]}", f"{y['hits']} sur {y['n']}, annoncé {100 * y['told']:.0f}{v.NB}%") for w, y in promises.weeks(rows)))
    if len(rows) >= promises.LEAST:
        bands = [(name, y["told"], y["real"]) for name, y in promises.bands(rows) if y]
        st.html(v.block("Calibration, cette saison", v.calibration(bands)))


def show_results(items):
    """Cinq derniers résultats, la suite repliée."""
    if items:
        st.html(v.block("Derniers résultats", v.results(items[:5])))
        if len(items) > 5:
            with st.expander("Voir plus de résultats"):
                st.html(v.results(items[5:]))


def football_results():
    done = [e for e in (ledger or {}).get("matches", {}).values() if e["state"] == "termine" and not perf.is_trial(ledger, e["code"])]
    out = []
    for e in sorted(done, key=lambda e: (e["kickoff"], e["id"]), reverse=True)[:20]:
        best, real = perf.pick(e["probs"]), perf.outcome(e["result"])
        names = names_of(e)
        under = f"Prévu : {(names[0], 'nul', names[1])[best]}, {perf.percents(e['probs'])[best]}{v.NB}%" + (". Double chance réussie" if real == 1 != best else "")
        out.append((" – ".join(names), f"{e['result'][0]}–{e['result'][1]}", real == best, under))
    return out


def hockey_line(e):
    (h, a), tie = e["score"], e["score"][0] == e["score"][1]
    return (f"{NHL[e['home']]} – {NHL[e['away']]}", f"{h}–{a}", None if tie else (e["p"] > .5) == (h > a),
            "Tirs au but, non compté" if tie else f"Prévu : {NHL[e['home'] if e['p'] > .5 else e['away']]}, {max(sports.percents(e['p']))}{v.NB}%")


def basket_line(x):
    h, a, hp, ap, more, p = x
    under = ", ".join(t for t in ("après prolongation" if more else "", f"prévu : {h if p > .5 else a}, {max(sports.percents(p))}{v.NB}%" if p is not None else "") if t)
    return f"{h} – {a}", f"{hp}–{ap}", None if p is None else (p > .5) == (hp > ap), under[:1].upper() + under[1:]


def footer():
    if batch:
        small("Dernier relevé : " + instant(batch["created"]) + ", heure de Dakar.")
    st.markdown(":small[[Football data provided by the Football-Data.org API](https://www.football-data.org/). "
                "Cotes, tirs et Süper Lig : [football-data.co.uk](https://www.football-data.co.uk/). "
                "Buts attendus : [XG Mind](https://xgmind.com/), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), adaptés.]")


def basket_sources():
    if nba:
        small("Le chiffre en vert est la chance, en %, de l'équipe favorite. Prévisions calculées le jour du match, avec les absents connus. Heures de Dakar, résultats classés par jour américain. Ce n'est pas un conseil de pari.")
        small("Sources : BALLDONTLIE (matchs), SportsDataverse, CC BY 4.0, d'après ESPN (joueurs, absents). Dernier relevé : " + instant(nba["season"].get("retrieved_at")) + ".")


def hockey_sources():
    if nhl:
        small("Le chiffre en vert est la chance, en %, de l'équipe favorite, si le match ne va pas aux tirs au but. Le modèle ne connaît ni les absents ni le gardien titulaire : "
              "regarde-les avant de te faire un avis. Il se trompe environ quatre fois sur dix. Ce n'est pas un conseil de pari.")
        small("Sources : MoneyPuck.com (résultats, xG), SportsDataverse, CC BY 4.0, d'après ESPN et la NHL (calendrier, feuilles de match, absents, cotes), PuckAPI (gardiens annoncés). "
              "Dernier calcul : " + instant(nhl["updated"]) + ".")


def basket_notice():
    text = v.fine("Nouveau modèle, examen réussi le 2 janvier 2027 sur 862 matchs jamais utilisés (2018-19) : 592 bons favoris, contre 503 sans modèle, et des pourcentages justes. "
                  "Ces matchs sont anciens : un contrôle en direct continue sur 300 matchs, et le badge sera retiré s'il échoue.")
    if NBA_MARK != v.VALID:
        text = v.fine("Ce modèle a réussi son examen sur d'anciens matchs, mais raté son contrôle en direct sur 300 matchs : prends ses pourcentages avec prudence.")
    st.html(v.card(f"{NBA_MARK}<p>{text}</p>"))


def no_hockey():
    if not nhl:
        small("Analyses NHL en attente du premier relevé.")
    else:
        st.html(v.card("<b>Pas de match analysé pour l'instant.</b> Les matchs du soir arrivent chaque matin."))


def summary_card(day, chances, mark):
    """Nombre d'analyses du jour et de probabilités nettes, comptées sur les matchs affichés."""
    st.html(v.summary("Analyses du jour" if day == TODAY else "Analyses, " + label(day).lower(), mark,
                      ((len(chances), "Matchs analysés"), (sum(c >= 70 for c in chances), f"Probabilités ≥ 70{v.NB}%"))))


# --- Données ---

batch, issue = read_batch()
ledger = read_analyses()
coverage = batch["leagues"] if batch else {}
matches = [m for x in coverage.values() for m in x["matches"]]
nba, nhl = read_other("basket"), read_other("hockey", sports.checked_hockey)
try:
    nba = sports.validated(nba)
    basket_coming, basket_done = sports.basket_days(nba)
except (KeyError, TypeError, ValueError, AttributeError):
    nba, basket_coming, basket_done = None, {}, {}
hockey_coming, hockey_done = sports.hockey_days(nhl)
# Les combinés du jour, ou à défaut du prochain jour de match, dès l'ouverture.
next_combos = min((day_of(d) for d in ((ledger or {}).get("combos") or {}) if d >= TODAY.isoformat()), default=None)
ahead = perf.ahead(ledger, now())


NBA_MARK = v.VALID if not (nba or {}).get("verdict") or nba["verdict"]["passed"] else v.MEASURED


def header():
    st.html(v.top(f"{TODAY.day} {SHORT_MONTHS[TODAY.month - 1]} {TODAY.year}", now().strftime("%H:%M")))


def warnings():
    if issue:
        st.warning(issue)
    elif blocking_warnings(batch["warnings"]):
        st.warning("Couverture partielle : " + ", ".join(blocking_warnings(batch["warnings"])))
    archived = [f"{LEAGUES[k]}, {instant(x.get('read'))}" for k, x in coverage.items() if x.get("stale")]
    if archived:
        st.warning("Relevés conservés, à vérifier : " + " / ".join(archived))
    if ahead and perf.old(ledger, now()):
        st.warning("Analyses à actualiser. Dernier calcul le " + instant(ledger["updated"]) + ".")


def next_title(day):
    section("Matchs à venir" if day == TODAY else "Matchs, " + label(day).lower(), "Heure de Dakar" if day == TODAY else "")


def home_football():
    """Vue du jour, combinés, favoris nets, puis les prochains matchs."""
    sure_of = [m for m in matches if perf.find(ledger, m) and not perf.is_trial(ledger, m["code"]) and m["day"] >= TODAY.isoformat()]
    day = min((m["day"] for m in sure_of), default=None)
    if day:
        summary_card(day_of(day), [max(perf.percents(perf.find(ledger, m)["probs"])) for m in sure_of if m["day"] == day], v.VALID)
    if next_combos:
        show_combos(next_combos)
    show_sure()
    todo = [m for m in sure_of if not m.get("score") and stamp(perf.find(ledger, m)["kickoff"]) > now()]
    day = min((m["day"] for m in todo), default=None)
    if day:
        todo = sorted((m for m in todo if m["day"] == day), key=lambda m: (m["time"] or "99:99", m["code"], m["id"]))
        next_title(day_of(day))
        for m in todo[:HOME]:
            tile(m, "accueil")
        small((f"{len(todo) - HOME} autres matchs ce jour dans l'onglet Matchs. " if len(todo) > HOME else "Les autres jours sont dans l'onglet Matchs. ") + f"En vert : issue à {v.GREEN} % ou plus, en bleu : favori sous {v.GREEN} %. " + perf.WARNING)
    elif not next_combos:
        st.html(v.card("<b>Aucune analyse à venir pour l'instant.</b> Le calendrier complet est dans l'onglet Matchs."))


def home_basket():
    day = next((d for d, games in basket_coming.items() if d >= TODAY and any(p is not None for *_, p in games)), None)
    if not nba:
        small("Matchs NBA non disponibles.")
    if day:
        games = [x for x in basket_coming[day] if x[3] is not None]
        summary_card(day, [max(sports.percents(x[3])) for x in games], NBA_MARK)
        favourites([(h, a, p) for _, h, a, p in games])
    elif nba:
        st.html(v.card("Les matchs du soir arrivent dans la journée, environ toutes les trois heures."))
    basket_notice()
    if day:
        next_title(day)
        for x in games[:HOME]:
            tile_basket(*x, "accueil")
        if len(games) > HOME:
            small(f"{len(games) - HOME} autres matchs dans l'onglet Matchs.")
    basket_sources()


def home_hockey():
    day = next((d for d in hockey_coming if d >= TODAY), None)
    if not day:
        no_hockey()
    if day:
        games = hockey_coming[day]
        summary_card(day, [max(sports.percents(e["p"])) for e in games], v.VALID)
        favourites([(NHL[e["home"]], NHL[e["away"]], e["p"]) for e in games])
        next_title(day)
        for e in games[:HOME]:
            tile_hockey(e, "accueil")
        if len(games) > HOME:
            small(f"{len(games) - HOME} autres matchs dans l'onglet Matchs.")
    hockey_sources()


def all_football():
    """Calendrier complet : choix du jour, filtres, analyses, ligues mesurées et autres matchs."""
    dates = [TODAY + timedelta(days=n) for n in range(7)]
    older = {date.fromisoformat(m["day"]) for m in matches if date.fromisoformat(m["day"]) < TODAY}
    dates.extend(sorted(older, reverse=True))
    # Sans match aujourd'hui, ouvrir directement sur le prochain jour de match.
    busy = {m["day"] for m in matches}
    start_at = next((i for i, d in enumerate(dates[:7]) if d.isoformat() in busy), 0)
    selected = st.selectbox("Date à Dakar", dates, index=start_at, label_visibility="collapsed",
                            format_func=lambda d: "Aujourd’hui, " + label(d).lower() if d == TODAY
                            else ("Archive, " + label(d).lower() + " " + str(d.year) if d < TODAY else label(d)))
    slots = {"Toutes les heures": (0, 24), "Avant midi": (0, 12), "12 h – 18 h": (12, 18), "Dès 18 h": (18, 24)}
    with st.popover("Filtrer les matchs", width="stretch"):
        league = st.selectbox("Championnat", ["ALL", *LEAGUES],
                              format_func=lambda c: LEAGUES.get(c, "Tous les championnats"))
        slot = st.selectbox("Heure", list(slots))
    start, end = slots[slot]
    show = [m for m in matches if m["day"] == selected.isoformat() and league in ("ALL", m["code"])
            and (slot == "Toutes les heures" or (m["time"] and start <= int(m["time"][:2]) < end))]
    show.sort(key=lambda m: (m["time"] or "99:99", m["code"], m["id"]))
    trial = [m for m in show if perf.is_trial(ledger, m["code"]) and perf.find(ledger, m)]
    analysed = [m for m in show if perf.find(ledger, m) and m not in trial]
    if analysed:
        for match in analysed:
            tile(match, "matchs")
        small(f"1 : l'équipe à domicile gagne. N : match nul. 2 : l'équipe à l'extérieur gagne. En vert : issue à {v.GREEN} % ou plus, en bleu : favori sous {v.GREEN} %. « Ou nul » est la double chance, en vert à partir de {perf.DOUBLE} %. Touche un match pour tout voir. " + perf.WARNING)
        if league == "ALL" and slot == "Toutes les heures" and selected != next_combos:
            show_combos(selected)
    elif show or not ahead:
        names = [LEAGUES[c] for c in LEAGUES if perf.is_open(ledger, c)]
        st.html(v.card("<b>Pas d'analyse fiable ce jour.</b> " + (txt("Championnats analysés : " + ", ".join(names) + ".") if names else "")))
    if trial:
        section(", ".join(dict.fromkeys(LEAGUES[m["code"]] for m in trial)), v.MEASURED)
        st.html(v.card(txt(TRIAL_NOTE)))
        for match in trial:
            tile(match, "matchs")
    others = [m for m in show if m not in analysed and m not in trial]
    if others:
        section("Ailleurs, sans analyse" if analysed or trial else "Les matchs")
        for match in others:
            tile(match, "matchs")
    no_tr = coverage.get("TSL", {}).get("state") != "Calendrier reçu"
    if not show and league == "TSL" and not no_tr:
        small("Aucune rencontre ce jour. Les matchs turcs du week-end arrivent le vendredi.")
    if not show and league != "TSL":
        state = coverage.get(league, {}).get("state")
        small("Calendrier non disponible." if not batch or state == "Indisponible"
              else "Intersaison : prochaine édition à confirmer." if state == "Intersaison"
              else "Aucune rencontre pour ces filtres dans les données reçues.")
    if no_tr and league in ("TSL", "ALL") and not any(m["code"] == "TSL" and m["day"] == selected.isoformat() for m in matches):
        small("Süper Lig : " + EMPTY_TR.lower() + ".")


def all_basket():
    if not nba:
        small("Matchs NBA non disponibles.")
    basket_notice()
    for day, games in basket_coming.items():
        section(label(day), "Heure de Dakar")
        for x in games:
            if x[3] is not None:
                tile_basket(*x, "matchs")
        plain = "".join(v.row(f"{h} – {a}", t.strftime("%H:%M")) for t, h, a, p in games if p is None)
        if plain:
            st.html(v.card('<div class="q-small">Sans analyse pour l\'instant</div>' + plain))
    for day, games in basket_done.items():
        section("Résultats, " + label(day_of(day)).lower())
        st.html(v.card(v.results(map(basket_line, games))))
    basket_sources()


def all_hockey():
    if not hockey_coming:
        no_hockey()
    for day, games in hockey_coming.items():
        section(label(day), "Heure de Dakar")
        for e in games:
            tile_hockey(e, "matchs")
    for day, games in hockey_done.items():
        section("Résultats, " + label(day).lower())
        st.html(v.card(v.results(map(hockey_line, games))))
    hockey_sources()


def record_football():
    live = perf.live(ledger)
    compare = v.row("Sans modèle (issue la plus fréquente)", f"{live['ref_hits']} / {live['n']}")
    show_record("Performance, saison", live["hits"], live["n"], promises.football(ledger), compare)
    st.html(v.block("Calibration, test sur deux saisons", v.calibration([(name, told, real) for (*_, name), (_, told, real) in zip(promises.BANDS, promises.PAST)])))
    small("Saisons 2024-25 et 2025-26, huit championnats. Bleu : chance annoncée. Vert : ce qui est arrivé. Un vert plus long veut dire que le modèle était trop prudent. "
          f"En direct, aucun avis avant {promises.LEAST} matchs : l'écart vient surtout du hasard. « Pas d'écart net » ne prouve pas que les chances sont parfaites.")
    show_results(football_results())
    good, total = perf.double_record(ledger)
    st.html(v.block("Double chance", v.row(f"En direct, à {perf.DOUBLE}{v.NB}% ou plus", f"{good} sur {total}" if total else "aucun match terminé")
                    + v.row("Test " + perf.DOUBLE_PAST["season"], rated(perf.DOUBLE_PAST["hits"], perf.DOUBLE_PAST["n"]))))
    good, total = perf.sure_record(ledger)
    st.html(v.block("Les plus sûrs", v.row("En direct", f"{good} sur {total}" if total else "aucun match terminé")
                    + v.row("Test " + perf.SURE_PAST["season"], rated(perf.SURE_PAST["hits"], perf.SURE_PAST["n"]))))
    for code in LEAGUES:
        if perf.is_trial(ledger, code):
            test = perf.live(ledger, code)
            st.html(v.block(f"{LEAGUES[code]}, en direct", v.row("Bons résultats du modèle", f"{test['hits']} sur {test['n']}" if test["n"] else "aucun match terminé")
                            + (v.row("Issue la plus fréquente", f"{test['ref_hits']} sur {test['n']}") if test["n"] else ""), v.MEASURED))


def record_basket():
    good, total = sports.basket_record(nba)
    basket_notice()
    st.html(v.block("Calibration, examen", v.calibration([("Moins de 60 %", .551, .561), ("60 à 70 %", .647, .661), ("70 à 80 %", .750, .743), ("80 % ou plus", .854, .880)]), v.VALID))
    small("862 matchs de 2018-19, avec la liste des blessés connue avant le match. Bleu : chance annoncée au favori. Vert : ce qui est arrivé.")
    show_record("Performance, saison", good, total, promises.two_way((nba or {}).get("games")))
    good, total = (nba or {}).get("before", (0, 0))
    if total:
        small(f"Ancien modèle, jusqu'au 2 janvier 2027 : {good} bons résultats sur {total}. Il a raté deux examens de précision et n'est plus affiché.")
    show_results([basket_line(x) for games in basket_done.values() for x in games if x[5] is not None])


def record_hockey():
    tally = sports.hockey_record(nhl)
    compare = v.row(f"Bookmaker, mêmes {tally['both']} matchs", f"{tally['book']} contre {tally['same']} pour le modèle") if tally["both"] else ""
    show_record("Performance, saison", tally["hits"], tally["n"], promises.two_way((nhl or {}).get("games")), compare)
    n, new, old = sports.hockey_trial(nhl)
    st.html(v.block("Avec absents et gardiens", v.row("Bons résultats", f"{new} sur {n}" if n else "aucun match terminé")
                    + (v.row("Modèle validé, mêmes matchs", f"{old} sur {n}") if n else "") + v.row("Test, 2023-24 et 2024-25", "1479 contre 1469 sur 2465"), v.MEASURED))
    show_results([hockey_line(e) for games in hockey_done.values() for e in games])


def record_combos():
    for kind, name in combos.KINDS.items():
        won, total = combos.record(ledger, kind)
        past_won, past = combos.PAST[kind]
        st.html(v.block(name, v.row("En direct", f"{won} gagné{'s' if won > 1 else ''} sur {total}" if total else "aucun terminé")
                        + v.row(f"Test foot et hockey {combos.PAST['season']}", f"{past_won} gagnés sur {past}")))
    small("Chaque combiné est figé avant son premier match, puis compté, gagné ou perdu. Un combiné fait perdre à la longue chez un bookmaker.")


def record_exams():
    """Examens des modèles : réussis d'un côté, ratés de l'autre."""
    fresh_exam = perf.new_exam(ledger)
    exam = [(c, {**x, "season": "août-déc. 2026"}) for c, x in fresh_exam] or perf.exam(ledger)
    if not exam:
        small("Résultats de l'examen non disponibles.")
    for passed, title, mark in ((True, "Examen réussi", v.VALID), (False, "Examen raté", v.MEASURED)):
        lines = [(LEAGUES[code], x["hits"] / x["n"], x["ref_hits"] / x["n"]) for code, x in exam if x["passed"] is passed and x["n"]]
        if passed and nhl:
            lines.append(("NHL", nhl["exam"]["hits"] / nhl["exam"]["n"], nhl["exam"]["ref_hits"] / nhl["exam"]["n"]))
        if passed:
            lines.append(("NBA", 592 / 862, 503 / 862))
        if lines:
            st.html(v.block(title, v.calibration(lines, ("Modèle", "Sans modèle")), mark))
    seasons = ", ".join(dict.fromkeys(x["season"] for _, x in exam))
    small((f"Foot : {seasons}. " if seasons else "") + "NHL : 2025-26 et 2026-27. NBA : 2018-19, nouveau modèle ; l'ancien avait raté deux examens. Bleu : bons résultats du modèle. Vert : sans modèle, en choisissant toujours l'issue la plus fréquente. "
          "Examen passé une seule fois par championnat, sur des matchs jamais utilisés pour régler le modèle. "
          + ("Au foot, c'est le nouveau modèle, sur des matchs joués avant sa mise en service. " if fresh_exam else "")
          + "Rien ne prouve que le modèle fait mieux que les cotes des bookmakers.")


def show_infos():
    section("Championnats de foot")
    lines = ""
    for code, name in LEAGUES.items():
        entry = coverage.get(code, {})
        state = entry.get("state", EMPTY_TR if code == "TSL" else ND)
        if state == "Calendrier reçu":
            state = f"{len(entry['matches'])} sur 7 jours"
        if entry.get("stale"):
            state = "Archive du " + instant(entry.get("read"))
        if perf.is_open(ledger, code):
            state += ", analysé"
        elif perf.is_trial(ledger, code):
            state += ", mesurée"
        elif ledger and ledger["leagues"].get(code, {}).get("exam") == "rate":
            state += ", examen raté"
        lines += v.row(name, state)
    st.html(v.card(lines))
    st.caption("Les horaires et les résultats peuvent être transmis avec retard. En Süper Lig, les matchs et les résultats sont relevés le mardi et le vendredi (source : football-data.co.uk).")
    section("Modèles")
    st.html(v.card(f'<div class="q-row"><span>Foot, modèle P1 (Championship à part)</span>{v.VALID}</div><div class="q-row"><span>NHL</span>{v.VALID}</div><div class="q-row"><span>NBA</span>{NBA_MARK}</div>'
                   + "".join(f'<div class="q-row"><span>{x}</span>{v.MEASURED}</div>' for x in ("Écart en NBA", "NHL avec absents et gardiens", "Championship", "Les deux marquent", "Buteurs", "Fautes, tirs, cartons"))))
    small("Validé : examen réussi sur des matchs jamais utilisés pour régler le modèle. Mesuré : testé sur des matchs passés et chiffres affichés, mais pas d'examen réussi. À prendre avec plus de prudence.")
    st.markdown("**Comment lire le calendrier**")
    st.write("Les rencontres et classements sont collectés à la demande et, une fois la planification activée, toutes les heures environ. Les anciens relevés sont datés. Les horaires sont convertis en heure de Dakar. Un résultat est affiché uniquement après confirmation de fin de match.")
    st.write("Un champ « non disponible » signale une donnée manquante. Une date de collecte indique quand nous avons consulté la source.")
    st.markdown("**Comment lire une analyse**")
    st.write("Pour les championnats qui ont réussi leur examen, un modèle statistique (loi de Poisson) estime les chances de chaque issue à partir de la force de chaque équipe. Cette force est mesurée surtout avec les cotes de ses matchs déjà joués, et un peu avec ses buts et ses tirs cadrés. Les matchs récents comptent davantage. Le modèle ne connaît ni les blessures, ni les compositions, ni la cote du match à venir.")
    st.write("« 60 % » veut dire que, sur 10 matchs semblables, l’équipe devrait en gagner environ 6, donc ne pas gagner les 4 autres. Une analyse peut changer jusqu’au coup d’envoi si de nouveaux résultats arrivent. Ensuite, elle n’est plus jamais modifiée.")
    st.write("La Championship a raté l’examen de peu : ses analyses sont affichées à part, avec la mention « Mesuré ». Le Brésil a réussi l’examen et reprendra avec sa prochaine saison. Aucun conseil de mise n’est proposé.")
    st.write("Les deux combinés prennent les favoris du modèle au foot et au hockey. Le basket n’y entre pas encore. Le combiné du jour a une chance sur deux ou sur trois de passer. Le cascadeur a moins d’une chance sur cent : il perd presque toujours. Chacun est figé avant son premier match, puis compté dans le bilan, gagné ou perdu.")
    st.write("Pour la NHL, le modèle donne une note à chaque équipe à partir des buts et des buts attendus, avec l’avantage du terrain et la fatigue d’un match la veille.")
    st.caption("18+. Les paris comportent un risque de perte. Aucun résultat sportif n’est garanti.")


# Sous-onglets plutôt que des boutons : aucun nouveau calcul, et la page reste où elle est.
def tabs(pages):
    for show, tab in zip(pages.values(), st.tabs(list(pages))):
        with tab:
            show()


def page(title, mark=""):
    header()
    st.html(v.title(title, mark))


accueil, tous, marches, bilan, infos = st.tabs(["Accueil", "Matchs", "Marchés", "Bilan", "Infos"])
with accueil:
    page("Aujourd’hui", v.badge("Relevé " + stamp(batch["created"]).strftime("%H:%M")) if batch and not issue else "")
    warnings()
    tabs({"Football": home_football, "Basket": home_basket, "Hockey": home_hockey})
    footer()
with tous:
    page("Matchs")
    tabs({"Football": all_football, "Basket": all_basket, "Hockey": all_hockey})
    footer()
with marches:
    page("Marchés")
    with st.container(key="six"):
        tabs({kind: (lambda kind=kind: show_market(kind)) for kind in ("Buts", "Buteurs", "Par équipe", "Handicap", "Stats", "NBA")})
with bilan:
    page("Bilan du modèle")
    with st.container(key="cinq"):
        tabs({"Football": record_football, "Basket": record_basket, "Hockey": record_hockey, "Combinés": record_combos, "Examens": record_exams})
with infos:
    page("Infos")
    show_infos()
    footer()
