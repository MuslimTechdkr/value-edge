"""Value Edge · lecture privée côté serveur, sans requête sportive."""
from datetime import date, timedelta
from html import escape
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
from collect import LEAGUES, EMPTY_TR, stamp, now, visible_turkey, unique_events, blocking_warnings, FeedError

from nhl_live import NAMES as NHL

st.set_page_config(page_title="Value Edge", page_icon="⚽", layout="centered")
st.html(Path(__file__).with_name("style.css"))
ND = "non disponible"
MONTHS = "janvier février mars avril mai juin juillet août septembre octobre novembre décembre".split()
DAYS = "Lundi Mardi Mercredi Jeudi Vendredi Samedi Dimanche".split()
TODAY = now().date()


def txt(value):
    return escape(str(value)) if value is not None and value != "" else ND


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


def row(left, right):
    return f'<div class="j-row"><span><b>{txt(left)}</b></span><span>{txt(right)}</span></div>'


def section(title):
    st.html(f'<h2 class="j-h2">{txt(title)}</h2>')


def small(text):
    st.html(f'<div class="j-small">{txt(text)}</div>')


def odds(e):
    """Les trois issues ; en jaune si l'une atteint 50 %."""
    parts, best = perf.percents(e["probs"]), journal.favourite(e)
    cells = ""
    for i, name in enumerate((journal.short(e["home"]), "Match nul", journal.short(e["away"]))):
        red = " j-red" if i == best and journal.strong(e) else ""
        name = f"<b>{txt(name)}</b>" if i == best else txt(name)
        cells += f'<div><span class="j-num{red}">{parts[i]}{journal.NB}%</span>{name}</div>'
    st.html(f'<div class="j-odds">{cells}</div>')


def double_rows(e):
    """Double chance de chaque équipe, puis la variante avec au moins deux buts pour la plus probable."""
    names = {i: journal.short(e[k]) for i, k in ((0, "home"), (2, "away"))}
    first = perf.side(e)
    html = "".join(row(f"{names[i]} ou nul", f"{perf.double(e, i)}{journal.NB}%") for i in (first, 2 - first))
    if markets.usable(ledger, e):
        html += row(f"{names[first]} ou nul, et 2 buts ou plus", f"{100 * markets.double_and_goals(e['goals'], first == 0):.0f}{journal.NB}%")
    return html


@st.dialog("Fiche du match")
def details(item, info):
    home, away = (journal.short(t["name"]) for t in item["teams"])
    score = item.get("score")
    title = f"{home} {score[0]}–{score[1]} {away}" if score else f"{home} – {away}"
    st.html(f"""<div class="j-kicker">{txt(LEAGUES[item['code']])}, {txt(label(date.fromisoformat(item['day'])).lower())},
        {txt(item.get('time') or 'heure à confirmer')} à Dakar. {txt(item['status'])}.</div>
        <div class="j-h2" style="margin-top:0">{txt(title)}</div>""")
    e = perf.find(ledger, item)
    if e:
        odds(e)
        st.html(f"<div>{txt(perf.sentence({**e, "home": home, "away": away}))}</div>")
        st.html(f'<div class="j-h2">Double chance</div>{double_rows(e)}')
        goals = " – ".join(f"{g:.1f}".replace(".", ",") for g in e["goals"])
        fields = (row("Buts attendus", goals) + row("Analyse calculée", instant(e["computed"]))
                  + row("Résultats jusqu'au", perf.short_day(e["results_until"])))
    else:
        st.html(f'<div class="j-box">{txt(perf.why_missing(ledger, item))}</div>')
        fields = ""
    for team in item["teams"]:
        r = team["rank"]
        pos, pts, played = (r.get(k) for k in ("position", "points", "playedGames"))
        fields += row(journal.short(team["name"]), f"{pos}e, {pts} pts, {played} matchs"
                      if all(n is not None for n in [pos, pts, played]) else ND)
    st.html(fields + row("Journée", item.get("matchday"))
            + (row("Arbitre", item["referee"]) if item.get("referee") else ""))
    if perf.is_trial(ledger, item["code"]):
        st.html(f'<div class="j-box"><b>À l\'essai.</b> {txt(TRIAL_NOTE)}</div>')
    if e and any(e["promoted"]):
        small("Nouveau club dans ce championnat cette saison : peu de résultats connus, analyse moins précise.")
    if e:
        st.html(f'<div class="j-box">{txt(perf.WARNING)} Le modèle ne connaît ni les absences, ni les compositions, ni la cote de ce match.</div>')
    if item["code"] == "TSL":
        st.link_button("Source : " + TR_SOURCE, item["source"])
    small((TR_SOURCE if item["code"] == "TSL" else "football-data.org") + ", match mis à jour le " + instant(item.get("updated"))
          + ". Relevé le " + instant(item.get("read") or info.get("read"))
          + ". Classement relevé le " + instant(info.get("rank_read")) + ".")


def tile(item):
    """Bouton d'un match : heure, deux clubs, puis victoire, nul et double chance de l'équipe la plus probable, ou score."""
    e, info = perf.find(ledger, item), coverage[item["code"]]
    names = [journal.plain(journal.short(t["name"])) for t in item["teams"]]
    best = journal.favourite(e) if e else None
    bold = perf.side(e) if e and not item.get("score") else best
    teams = " ".join(f"**{n}**" if bold == i * 2 else f":small[{n}]" for i, n in enumerate(names))
    status = item.get("time") or "Heure à confirmer"
    if item["status"] != "Programmé":
        status = item["status"]
    if info.get("stale"):
        status += ", archive"
    kind, number = "simple", ""
    if item.get("score"):
        kind, number = "score", f"{item['score'][0]}–{item['score'][1]}"
        if e and e["state"] == "termine":
            status += ", modèle : " + ("bon" if perf.outcome(e["result"]) == best else "raté")
            if perf.outcome(e["result"]) == 1 != best:
                status += ", double chance bonne"
    elif e:
        parts, both = perf.percents(e["probs"]), perf.double(e)
        kind = "trionet" if both >= perf.DOUBLE else "trio"
        number = f"{parts[bold]}` `{parts[1]}` `{both}"
        if best == 1:
            status += ", nul favori"
    status += " " + LEAGUES[item["code"]]
    text = f"*{journal.plain(status)}* {teams}" + (f" `{number}`" if number else "")
    if st.button(text, key=f"{kind}-{item['id']}", width="stretch"):
        details(item, info)


def trio_head():
    st.html('<div class="t-mk t-mkh"><span></span><i>Gagne</i><i>Nul</i><i>Gagne ou nul</i></div>')


def pick_of(x):
    home, away = journal.short(x["home"]), journal.short(x["away"])
    return (home, f"Nul {home} – {away}", away)[x["pick"]], f"{home} – {away}"


def pitch(players, surface="foot"):
    """Équipes placées comme des joueurs sur le terrain du sport : (chance, nom, en jaune), la plus nette d'abord."""
    players = sorted(players, key=lambda x: (-x[0], x[1]))
    lines = ""
    for i in range(0, len(players), 3):
        lines += '<div class="t-line">' + "".join(f'<div{" class=t-jour" if yellow else ""}><i>{100 * p:.0f}</i>{txt(name)}</div>'
                                                  for p, name, yellow in players[i:i + 3]) + "</div>"
    return f'<div class="t-pitch t-{surface}">{lines}</div>'


def combo_pitch(found):
    """Équipes des deux combinés. En jaune, celles du combiné du jour. Patinoire si tout est du hockey."""
    daily = {x["id"] for x in found.get("jour", {}).get("legs", [])}
    legs = {x["id"]: x for kind in combos.KINDS for x in found.get(kind, {}).get("legs", [])}
    return pitch([(x["p"], pick_of(x)[0], k in daily) for k, x in legs.items()],
                 "hockey" if all(x["code"] == "NHL" for x in legs.values()) else "foot")


def favourites(games, surface):
    """Favoris des prochains matchs d'un sport, sur son terrain : (équipe à domicile, équipe à l'extérieur, chance à domicile)."""
    if games:
        section("Les favoris")
        st.html(pitch([(max(p, 1 - p), h if p >= .5 else a, max(sports.percents(p)) >= 60) for h, a, p in games], surface))
        small("Chance de gagner, en %. En jaune à partir de 60.")


def show_combos(day):
    """Les deux combinés, tout de suite lisibles : chance, cote juste et équipes choisies."""
    found = ((ledger or {}).get("combos") or {}).get(day.isoformat(), {})
    if not found:
        return
    section("Combinés, " + ("aujourd’hui" if day == TODAY else label(day).lower()))
    cells = details_ = ""
    for kind, name in combos.KINDS.items():
        c = found.get(kind)
        if not c:
            continue
        state = {"gagne": ", gagné", "perdu": ", perdu", "annule": ", annulé"}.get(c["state"], "")
        n = len(c["legs"])
        cells += (f'<div{" class=t-jour" if kind == "jour" else ""}><b>{txt(name)}{state}</b><span class="j-num">{combos.chance(c["p"])}</span>'
                  f'{f"Les {n} en jaune" if kind == "jour" else f"{n} équipes"}, cote {combos.odds(c["p"])}</div>')
        details_ += f'<div class="j-h2">{txt(name)}</div>'
        for x in c["legs"]:
            pick, game = pick_of(x)
            details_ += row(pick, f"{game}{', hockey' if x['code'] == 'NHL' else ''}, {combos.chance(x['p'])}")
    st.html(f'<div class="t-two">{cells}</div>{combo_pitch(found)}')
    with st.expander("Voir les matchs des combinés"):
        st.html(details_)
    if any(x["code"] == "NHL" for c in found.values() for x in c["legs"]):
        small("Au hockey, l'équipe doit gagner avant les tirs au but.")
    small("Cote calculée par le modèle. Un bookmaker paie moins, donc un combiné fait perdre à la longue. "
          "Ce n'est pas un conseil de pari.")


def sure_line(e):
    """Un favori net : heure, équipes, chance de l'équipe en gras."""
    best = journal.favourite(e)
    names = "".join(f"<span>{'<b>' if best == i * 2 else ''}{txt(journal.short(n))}{'</b>' if best == i * 2 else ''}</span>"
                    for i, n in enumerate((e["home"], e["away"])))
    return (f'<div class="t-match"><small>{stamp(e["kickoff"]).strftime("%H:%M")}</small>'
            f'<span>{names}</span><i>{perf.percents(e["probs"])[best]}</i></div>')


def show_sure():
    """Favoris les plus nets du prochain jour, les jours suivants repliés."""
    days = perf.sure(ledger, now())
    if not days:
        return False
    first, *later = days
    day = date.fromisoformat(first)
    section("Les plus sûrs, " + ("aujourd’hui" if day == TODAY else label(day).lower()))
    st.html("".join(map(sure_line, days[first])))
    if later:
        with st.expander("Voir les jours suivants"):
            st.html("".join(f'<div class="j-h2">{label(date.fromisoformat(d))}</div>' + "".join(map(sure_line, days[d])) for d in later))
    good, total = perf.sure_record(ledger)
    past = perf.SURE_PAST
    small(f"Favoris à {perf.SURE}{journal.NB}% ou plus. Testé sur deux saisons passées : {perf.rate(past['hits'], past['n'])} de réussite, donc environ un raté sur cinq. "
          + (f"En direct : {good} sur {total}. " if total else "") + "Leurs cotes sont petites : rien ne prouve que parier dessus rapporte.")
    return True


def duel(kicker, home, away, p, more=False):
    """Un match à deux issues : heure, équipes, chance du favori en gras."""
    best = 0 if p >= .5 else 1
    names = "".join(f"<span>{'<b>' if i == best else ''}{txt(n)}{'</b>' if i == best else ''}</span>" for i, n in enumerate((home, away)))
    st.html(f'<div class="t-match{" t-more" if more else ""}"><small>{kicker}</small><span>{names}</span><i>{sports.percents(p)[best]}</i></div>')


def bars(lines):
    """Une barre par tranche : remplie jusqu'au réel, trait jaune à la chance annoncée."""
    st.html("".join(f'<div class="t-bar"><span>{txt(name)}</span><div><u style="width:{100 * real:.0f}%"></u>'
                    f'<s style="left:{100 * told:.0f}%"></s></div><b>{100 * real:.0f}</b></div>' for name, told, real in lines))


def show_promises():
    """Quand le modèle annonce 70 %, est-ce que ça arrive 7 fois sur 10 ?"""
    sports_ = {"Foot": promises.football(ledger), "Hockey": promises.two_way((nhl or {}).get("games")),
               "Basket, à l'essai": promises.two_way((nba or {}).get("games"))}
    section("Promesses tenues ?")
    st.html("<div>Quand le modèle annonce 70 %, est-ce que ça arrive vraiment 7 fois sur 10 ?</div>")
    lines, history = "", {}
    for name, rows in sports_.items():
        x = promises.summary(rows)
        lines += (f'<div class="t-vow"><b>{txt(name)}</b><span>{txt(x["view"] if x else "aucun match terminé")}</span>'
                  + (f'<small>{x["hits"]} bons résultats sur {x["n"]}. Annoncé {100 * x["told"]:.0f}{journal.NB}%, réel {100 * x["real"]:.0f}{journal.NB}%. Normal : entre {x["normal"][0]} et {x["normal"][1]}.</small>' if x else "")
                  + "</div>")
        for monday, v in promises.weeks(rows):
            history.setdefault(monday, []).append(row(name.split(",")[0], f"{v['hits']} sur {v['n']}, annoncé {100 * v['told']:.0f}{journal.NB}%"))
    st.html(lines)
    if history:
        with st.expander("Semaine par semaine"):
            st.html("".join(f'<div class="j-h2">Semaine du {w.day} {MONTHS[w.month - 1]}</div>' + "".join(history[w]) for w in sorted(history, reverse=True)))
    live_foot = sports_["Foot"]
    if len(live_foot) >= promises.LEAST:
        st.html("<div><b>Foot, cette saison, par chance annoncée</b></div>")
        bars([(name, x["told"], x["real"]) for name, x in promises.bands(live_foot) if x])
    st.html("<div><b>Foot, test sur 2024-25 et 2025-26</b></div>")
    bars([(name, told, real) for (*_, name), (_, told, real) in zip(promises.BANDS, promises.PAST)])
    small("Barre : réussite réelle, en %. Trait jaune : chance annoncée. Une barre qui dépasse le trait veut dire que le modèle était trop prudent. "
          f"Avec peu de matchs, l'écart vient surtout du hasard : aucun avis avant {promises.LEAST} matchs. « Pas d'écart net » ne prouve pas que les chances sont parfaites.")


def grid(heads, lines, nets, both=False):
    """Tableau : match à gauche, trois chances à droite, en jaune à partir du seuil de chaque colonne (ou, si `both`, pour un non net)."""
    html = f'<div class="t-mk t-mkh"><span></span>{"".join(f"<i>{txt(h)}</i>" for h in heads)}</div>'
    for kicker, names, chances in lines:
        cells = ""
        for p, net in zip(chances, nets):
            c = round(100 * p)
            cells += f'<i{" class=t-net" if c >= net or both and 100 - c >= net else ""}>{c}</i>'
        html += f'<div class="t-mk"><span>{f"<small>{kicker}</small>" if kicker else ""}{names}</span>{cells}</div>'
    st.html(html)


def market_lines(kind, e):
    """Lignes d'un match pour le marché choisi."""
    hour = stamp(e["kickoff"]).strftime("%H:%M")
    home, away = (txt(journal.short(e[k])) for k in ("home", "away"))
    if kind == "Buts":
        return [(hour, f"{home}<br>{away}", markets.football(e["goals"]).values())]
    if kind == "Par équipe":
        return [(hour, home, markets.team(e["goals"][0]).values()), ("", away, markets.team(e["goals"][1]).values())]
    first, chances = markets.handicap(e["goals"])
    best, other_ = (home, away) if first else (away, home)
    return [(hour, f"<b>{best}</b><br>{other_}", chances.values())]


MARKETS = {  # titre, colonnes, seuils du jaune, aide
    "Buts": ("Buts du match", ("Plus de 1,5 but", "Plus de 2,5 buts", "Les deux marquent"), (85, 65, 65),
             "Chance du « oui », en %. Un 30 veut dire 70 % de chances que non. « Les deux marquent » est à l'essai : à peine mieux que la moyenne du championnat."),
    "Par équipe": ("Buts d'une seule équipe", ("Plus de 0,5 but", "Plus de 1,5 but", "Plus de 2,5 buts"), (85, 65, 65),
                   "Chance, en %, que l'équipe marque à elle seule au moins 1, 2 ou 3 buts. « Plus de 2,5 » dépasse rarement 65 : même les très grandes équipes y arrivent peu."),
    "Handicap": ("Handicap au foot", ("Favori -1,5", "Favori -2,5", "L'autre +1,5"), (65, 65, 85),
                 "En gras, le favori. -1,5 : il gagne par 2 buts ou plus. -2,5 : par 3 buts ou plus. L'autre +1,5 : l'autre équipe gagne, fait nul ou perd d'un seul but."),
}


def show_football_market(kind):
    title, heads, nets, help_ = MARKETS[kind]
    days = markets.coming(ledger, now())
    first, *later = days or [None]
    day = date.fromisoformat(first) if first else None
    section(title + (", " + ("aujourd’hui" if day == TODAY else label(day).lower()) if day else ""))
    if first:
        grid(heads, [x for e in days[first] for x in market_lines(kind, e)], nets, kind == "Buts")
        if later:
            with st.expander("Voir les jours suivants"):
                for d in later:
                    st.html(f'<div class="j-h2">{label(date.fromisoformat(d))}</div>')
                    grid(heads, [x for e in days[d] for x in market_lines(kind, e)], nets, kind == "Buts")
    else:
        st.html("<div>Aucun match analysé pour l'instant.</div>")
    small(help_ + " En jaune : avis net.")


def show_scorers():
    """Joueurs qui ont le plus de chances de marquer, à l'essai."""
    book = read_other("buteurs")
    try:
        days, (good, total) = scorers.coming(book, now()), scorers.record(book)
    except (KeyError, TypeError, ValueError, AttributeError):
        days, good, total = {}, 0, 0
    lines = lambda found: "".join(
        f'<div class="t-match"><small>{stamp(g["kickoff"]).strftime("%H:%M")}</small><span><span><b>{txt(x["name"])}</b></span>'
        f'<span>{txt(journal.short(g["home"]))} – {txt(journal.short(g["away"]))}</span></span><i>{round(100 * x["p"])}</i></div>' for g, x in found)
    first, *later = days or [None]
    day = date.fromisoformat(first) if first else None
    section("Buteurs probables" + (", " + ("aujourd’hui" if day == TODAY else label(day).lower()) if day else ""))
    st.html('<div class="j-box"><b>À l\'essai, jamais sûr.</b> Même le meilleur buteur marque environ un match sur deux. '
            'Le modèle ne sait pas qui est blessé, suspendu ou remplaçant : vérifie la composition.</div>')
    if first:
        st.html(lines(days[first]))
        if later:
            with st.expander("Voir les jours suivants"):
                st.html("".join(f'<div class="j-h2">{label(date.fromisoformat(d))}</div>' + lines(days[d]) for d in later))
    else:
        st.html("<div>Aucun joueur au-dessus de 35 % pour l'instant.</div>")
    small("Chance de marquer au moins un but, en %. Seuls les joueurs à 35 % ou plus sont proposés.")
    section("Ce que valent ces chances")
    hits, n = scorers.PAST
    st.html(row("Premier League 2024-25 et 2025-26", f"test : {hits} sur {n}, {perf.rate(hits, n)}".replace(" %", journal.NB + "%"))
            + row("En direct", f"{good} sur {total}" if total else "aucun match terminé"))
    small("Annoncé en moyenne 43 %, réel 41 %. Testé en Angleterre seulement ; les autres championnats ne sont pas vérifiés. "
          "La cote juste est 100 divisé par le chiffre. Rien ne prouve que parier dessus rapporte, et ce n'est pas un conseil de pari.")


def show_stats():
    """Fautes, tirs et cartons du match, à l'essai."""
    book = read_other("statistiques")
    try:
        days, tally = stats_live.coming(book, now()), stats_live.record(book)
        if book and book["model_sha256"] != stats_live.sha():
            raise ValueError
    except (KeyError, TypeError, ValueError, AttributeError):
        days, tally = {}, stats_live.record(None)
    titles = {"fautes": "Fautes", "tirs": "Tirs", "cartons": "Cartons"}
    line = lambda x: str(x).replace(".", ",")

    def rows(games, pairs):
        return [(stamp(g["kickoff"]).strftime("%H:%M"), f"{txt(journal.short(g['home']))}<br>{txt(journal.short(g['away']))}",
                 [stats_model.over(k, g["mean"][k], x) for k, x in pairs]) for g in games]
    main = [(k, x.main) for k, x in stats_model.STATS.items()]
    first, *later = days or [None]
    day = date.fromisoformat(first) if first else None
    section("Fautes, tirs, cartons" + (", " + ("aujourd’hui" if day == TODAY else label(day).lower()) if day else ""))
    st.html('<div class="j-box"><b>À l\'essai.</b> Total des deux équipes. Angleterre, Espagne, Italie, Allemagne et France.</div>')
    nets = (markets.CLEAR, 80, markets.CLEAR)  # plus de 24,5 tirs arrive déjà sept fois sur dix cette saison
    if first:
        heads = [f"Plus de {line(x)} {titles[k].lower()}" for k, x in main]
        grid(heads, rows(days[first], main), nets, True)
        with st.expander("Autres lignes, ce jour"):
            for k, x in stats_model.STATS.items():
                st.html(f'<div class="j-h2">{titles[k]}</div>')
                grid([f"Plus de {line(n)}" for n in x.lines], rows(days[first], [(k, n) for n in x.lines]), (80 if k == "tirs" else markets.CLEAR,) * 3, True)
        if later:
            with st.expander("Voir les jours suivants"):
                for d in later:
                    st.html(f'<div class="j-h2">{label(date.fromisoformat(d))}</div>')
                    grid(heads, rows(days[d], main), nets, True)
    else:
        st.html("<div>Aucun match analysé pour l'instant.</div>")
    small("Chance du « oui », en %. Un 30 veut dire 70 % de chances que non. En jaune : avis net, à partir de 65 % (80 % pour les tirs, car plus de 24,5 est fréquent). Un carton jaune ou rouge compte un : "
          "vérifie la règle de ton bookmaker. Les tirs comptent tous les tirs, cadrés ou non.")
    section("Ce que valent ces chances")
    for k, title in titles.items():
        (good, total), (new, seen), (now_, done) = stats_model.PAST[k], stats_model.NEW[k], tally[k]
        st.html(row(title, f"test : {good} sur {total}, {perf.rate(good, total)}".replace(" %", journal.NB + "%"))
                + row("Cette saison, avant la mise en ligne", f"{new} sur {seen}, {perf.rate(new, seen)}".replace(" %", journal.NB + "%"))
                + row("En direct", f"{now_} sur {done}" if done else "aucun avis net terminé"))
    small("Avis nets seulement, sur les lignes 24,5 fautes, 24,5 tirs et 4,5 cartons. Test sur 2024-25 et 2025-26. Le modèle ne connaît ni l'arbitre ni les compositions. "
          "Les corners sont presque imprévisibles : rien n'est affiché. Aucune comparaison avec les cotes : rien ne prouve que parier dessus rapporte.")


def show_nba_market():
    section("Écart en NBA, à l'essai")
    try:
        games = [(t, h, a, p) for found in sports.basket_days(nba)[0].values() for t, h, a, p in found if p is not None and t > now()]
        rows = []
        for t, h, a, p in games:
            home, chances = markets.basketball(p)
            best, loser = (h, a) if home else (a, h)
            rows.append((t.strftime("%H:%M"), f"<b>{txt(best)}</b><br>contre {txt(loser)}", chances.values()))
    except (KeyError, TypeError, ValueError, AttributeError):
        rows = []
    if rows:
        grid(("De 4 ou plus", "De 7 ou plus", "De 10 ou plus"), rows, (markets.CLEAR,) * 3)
        small("Chance que l'équipe en gras gagne avec cet écart, en %. « 7 ou plus » correspond au handicap -6,5. En jaune : avis net.")
    else:
        st.html("<div>Les matchs du soir arrivent dans la journée, environ toutes les trois heures.</div>")


def show_markets():
    """Marchés calculés à partir des prévisions déjà affichées ailleurs."""
    # Sous-onglets plutôt qu'un bouton : aucun nouveau calcul, et la page reste sur « Marchés ».
    kinds = ["Buts", "Buteurs", "Par équipe", "Handicap", "Stats", "NBA"]
    for kind, tab in zip(kinds, st.tabs(kinds)):
        with tab:
            show_market(kind)


def show_market(kind):
    if kind in ("Stats", "Buteurs"):
        (show_stats if kind == "Stats" else show_scorers)()
        return
    if kind == "NBA":
        show_nba_market()
    else:
        show_football_market(kind)
    section("Ce que valent ces chances")
    live_ = {**markets.football_record(ledger), "NBA": markets.basketball_record((nba or {}).get("games"))}
    titles = {"Buts": {"+2,5": "Plus ou moins de 2,5 buts", "2 marquent": "Les deux marquent"}, "Par équipe": {"equipe +1,5": "Plus de 1,5 but"},
              "Handicap": {"favori -1,5": "Favori -1,5", "autre +1,5": "L'autre +1,5"}, "NBA": {"NBA": "Écart de 7 points"}}[kind]
    for name, title in titles.items():
        good, total = markets.PAST[name]
        st.html(row(title, f"test : {good} sur {total}, {perf.rate(good, total)}".replace(" %", journal.NB + "%"))
                + row("En direct", f"{live_[name][0]} sur {live_[name][1]}" if live_[name][1] else "aucun avis net terminé"))
    small(f"Chances de {markets.CLEAR} % ou plus seulement. Test sur 2024-25 et 2025-26"
          + (" ; il connaissait les vrais absents, donc il est un peu optimiste. " if kind == "NBA" else ". ")
          + "La cote juste est 100 divisé par le chiffre. Rien ne prouve que parier dessus rapporte, et ce n'est pas un conseil de pari.")


batch, issue = read_batch()
ledger = read_analyses()
coverage = batch["leagues"] if batch else {}
matches = [m for v in coverage.values() for m in v["matches"]]
st.html(f'<div class="j-top"><b>Value Edge</b><span>{label(TODAY)}</span></div>')
agenda, basket, hockey, other, record, infos = st.tabs(["Foot", "Basket", "Hockey", "Marchés", "Bilan", "Infos"])
with agenda:
    if issue:
        st.warning(issue)
    elif blocking_warnings(batch["warnings"]):
        st.warning("Couverture partielle : " + ", ".join(blocking_warnings(batch["warnings"])))
    archived = [f"{LEAGUES[k]}, {instant(v.get('read'))}" for k, v in coverage.items() if v.get("stale")]
    if archived:
        st.warning("Relevés conservés, à vérifier : " + " / ".join(archived))
    ahead = perf.ahead(ledger, now())
    if ahead and perf.old(ledger, now()):
        st.warning("Analyses à actualiser. Dernier calcul le " + instant(ledger["updated"]) + ".")
    # Les combinés du jour, ou à défaut du prochain jour de match, dès l'ouverture.
    next_combos = min((date.fromisoformat(d) for d in ((ledger or {}).get("combos") or {}) if d >= TODAY.isoformat()), default=None)
    if next_combos:
        show_combos(next_combos)
    if show_sure() or next_combos:
        section("Les matchs")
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
        if any(not m.get("score") for m in analysed):
            trio_head()
        with st.container(key="grille-analyses"):
            for match in analysed:
                tile(match)
        small(f"Chances, en %, de l'équipe en gras. « Gagne ou nul » est la double chance, en jaune à partir de {perf.DOUBLE}. Touche un match pour voir l'autre équipe. " + perf.WARNING)
        if league == "ALL" and slot == "Toutes les heures" and selected != next_combos:
            show_combos(selected)
    elif show or not ahead:
        names = [LEAGUES[c] for c in LEAGUES if perf.is_open(ledger, c)]
        st.html(f"""<div class="j-box"><b>Pas d'analyse fiable ce jour.</b>
            {txt("Championnats analysés : " + ", ".join(names) + ".") if names else ""}</div>""")
    if trial:
        section("À l'essai : " + ", ".join(dict.fromkeys(LEAGUES[m["code"]] for m in trial)))
        st.html(f'<div class="j-box">{txt(TRIAL_NOTE)}</div>')
        if any(not m.get("score") for m in trial):
            trio_head()
        with st.container(key="grille-essai"):
            for match in trial:
                tile(match)
    others = [m for m in show if m not in analysed and m not in trial]
    if others:
        section("Ailleurs, sans analyse" if analysed or next_combos else "Les matchs")
        with st.container(key="grille-autres"):
            for match in others:
                tile(match)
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
with basket:
    nba = read_other("basket")
    try:
        coming, done = sports.basket_days(nba)
    except (KeyError, TypeError, ValueError, AttributeError):
        nba, coming, done = None, {}, {}
        small("Matchs NBA non disponibles.")
    favourites([(h, a, p) for games in coming.values() for _, h, a, p in games if p is not None], "basket")
    st.html("""<div class="j-box"><b>Modèle à l'essai.</b> Il a raté son premier examen : 63 bons résultats sur 100, contre 51 sans modèle,
        mais des chances souvent trop hautes. Un « 80 % » vaut moins que 80 %. Verdict du nouvel essai après 300 matchs, vers mi-février.</div>""")
    for day, games in coming.items():
        section("Aujourd’hui, " + label(day).lower() if day == TODAY else label(day))
        for t, h, a, p in games:
            if p is not None:
                duel(t.strftime("%H:%M") + ("<br>débuté" if t <= now() else ""), h, a, p)
        plain = "".join(row(f"{h} – {a}", t.strftime("%H:%M")) for t, h, a, p in games if p is None)
        if plain:
            st.html(plain)
    for day, games in done.items():
        section("Résultats, " + label(date.fromisoformat(day)).lower())
        st.html("".join(row(f"{h} – {a}", sports.basket_result(x, y, more, p)) for h, a, x, y, more, p in games))
    if nba:
        small("Le chiffre est la chance, en %, de l'équipe en gras. Prévisions calculées le jour du match, avec les absents connus. Heures de Dakar, résultats classés par jour américain. Ce n'est pas un conseil de pari.")
        small("Sources : BALLDONTLIE (matchs), SportsDataverse, CC BY 4.0, d'après ESPN (joueurs, absents). Dernier relevé : " + instant(nba["season"].get("retrieved_at")) + ".")
with hockey:
    nhl = read_other("hockey", sports.checked_hockey)
    coming, done = sports.hockey_days(nhl)
    if not nhl:
        small("Analyses NHL en attente du premier relevé.")
    elif not coming:
        st.html("""<div class="j-box"><b>Pas de match analysé pour l'instant.</b> Les matchs du soir arrivent chaque matin.</div>""")
    favourites([(NHL[e["home"]], NHL[e["away"]], e["p"]) for games in coming.values() for e in games], "hockey")
    for day, games in coming.items():
        section(("Aujourd’hui, " if day == TODAY else "") + (label(day).lower() if day == TODAY else label(day)))
        for e in games:
            home, away = NHL[e["home"]], NHL[e["away"]]
            duel(sports.when(e["start"]).strftime("%H:%M") + ("<br>débuté" if e["state"] == "fige" else ""), home, away, e["p"], True)
            with st.expander("Bookmaker et absents"):
                b = sports.percents(e["book"]) if e.get("book") else None
                st.html(row("Selon le bookmaker", f"{home} {b[0]} %, {away} {b[1]} %" if b else ND)
                        + "".join(f'<div class="j-row j-pick"><span><b>{txt(n)}</b></span><span>{sports.absent(x)}</span></div>'
                                  for n, x in zip((home, away), e["absent"])))
    for day, games in done.items():
        section("Résultats, " + label(day).lower())
        st.html("".join(row(f"{NHL[e['home']]} – {NHL[e['away']]}", sports.result(e)) for e in games))
    if nhl:
        small("Le chiffre est la chance, en %, de l'équipe en gras, si le match ne va pas aux tirs au but. Le modèle ne connaît ni les absents ni le gardien titulaire : "
              "regarde-les avant de te faire un avis. Il se trompe environ quatre fois sur dix. Ce n'est pas un conseil de pari.")
        small("Sources : MoneyPuck.com (résultats, xG), SportsDataverse, CC BY 4.0, d'après ESPN (calendrier, absents, cotes). "
              "Dernier calcul : " + instant(nhl["updated"]) + ".")
with other:
    show_markets()
with record:
    show_promises()
    st.html('<h2 class="j-h2">Foot, cette saison en direct</h2>')
    live = perf.live(ledger)
    if not live["n"]:
        st.html("<div>Aucun match analysé n'est encore terminé. Chaque analyse est enregistrée avant "
                "le coup d'envoi, puis comparée au résultat, réussite ou échec.</div>")
    else:
        st.html(f"""<div class="j-two"><div><span class="j-num">{live['hits']}/{live['n']}</span>bons résultats du modèle</div>
            <div><span class="j-num">{live['ref_hits']}/{live['n']}</span>en choisissant toujours l'issue la plus fréquente</div></div>""")
        if live["n"] < 100:
            small("Moins de 100 matchs : trop peu pour juger le modèle.")
        st.html("".join(row(line, detail) for line, detail in live["last"]))
    good, total = perf.double_record(ledger)
    section("Double chance, en direct")
    st.html(row("Gagne ou nul, à 75 % ou plus", f"{good} sur {total}" if total else "aucun match terminé")
            + row("Test " + perf.DOUBLE_PAST["season"], f"{perf.DOUBLE_PAST['hits']} sur {perf.DOUBLE_PAST['n']}, {perf.rate(perf.DOUBLE_PAST['hits'], perf.DOUBLE_PAST['n'])}".replace(" %", journal.NB + "%")))
    good, total = perf.sure_record(ledger)
    section("Les plus sûrs, en direct")
    st.html(row("Bons résultats", f"{good} sur {total}" if total else "aucun match terminé")
            + row("Test " + perf.SURE_PAST["season"], f"{perf.SURE_PAST['hits']} sur {perf.SURE_PAST['n']}"))
    for code in LEAGUES:
        if perf.is_trial(ledger, code):
            test = perf.live(ledger, code)
            section(f"{LEAGUES[code]} à l'essai, en direct")
            st.html(row("Bons résultats du modèle", f"{test['hits']} sur {test['n']}" if test["n"] else "aucun match terminé")
                    + (row("Issue la plus fréquente", f"{test['ref_hits']} sur {test['n']}") if test["n"] else ""))
    tally = sports.hockey_record(nhl)
    section("Hockey, en direct")
    st.html(row("Bons résultats du modèle", f"{tally['hits']} sur {tally['n']}" if tally["n"] else "aucun match terminé")
            + (row(f"Bookmaker, mêmes {tally['both']} matchs", f"{tally['book']} contre {tally['same']} pour le modèle") if tally["both"] else ""))
    good, total = sports.basket_record(nba)
    section("Basket à l'essai, en direct")
    st.html(row("Bons résultats du modèle", f"{good} sur {total}" if total else "aucun match terminé"))
    section("Combinés, en direct")
    for kind, name in combos.KINDS.items():
        won, total = combos.record(ledger, kind)
        past_won, past = combos.PAST[kind]
        st.html(row(name, f"{won} gagné{'s' if won > 1 else ''} sur {total}" if total else "aucun terminé")
                + row(f"Test foot et hockey {combos.PAST['season']}", f"{past_won} gagnés sur {past}"))
    fresh_exam = perf.new_exam(ledger)
    exam = [(c, {**x, "season": "août-déc. 2026"}) for c, x in fresh_exam] or perf.exam(ledger)
    if not exam:
        small("Résultats de l'examen non disponibles.")
    for passed, title in ((True, "Examen réussi"), (False, "Examen raté")):
        lines = "".join(row(f"{LEAGUES[code]} {x['season']}", f"{perf.rate(x['hits'], x['n'])} contre {perf.rate(x['ref_hits'], x['n'])}".replace(" %", journal.NB + "%"))
                        for code, x in exam if x["passed"] is passed)
        if passed and nhl:
            lines += row("NHL 2025-26 et 2026-27", f"{perf.rate(nhl['exam']['hits'], nhl['exam']['n'])} contre {perf.rate(nhl['exam']['ref_hits'], nhl['exam']['n'])}".replace(" %", journal.NB + "%"))
        if not passed:
            lines += row("NBA, conditions réelles", f"63{journal.NB}% contre 51{journal.NB}%, trop sûr de lui")
        if lines:
            section(title)
            st.html(lines)
    small("Premier chiffre : bons résultats du modèle. Second : sans modèle, en choisissant toujours l'issue la plus fréquente. "
          "Examen passé une seule fois par championnat, sur des matchs jamais utilisés pour régler le modèle. "
          + ("Au foot, c'est le nouveau modèle, sur des matchs joués avant sa mise en service. " if fresh_exam else "")
          +
          "Rien ne prouve que le modèle fait mieux que les cotes des bookmakers.")
with infos:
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
            state += ", à l'essai"
        elif ledger and ledger["leagues"].get(code, {}).get("exam") == "rate":
            state += ", examen raté"
        lines += row(name, state)
    st.html(lines)
    st.caption("Les horaires et les résultats peuvent être transmis avec retard. En Süper Lig, les matchs et les résultats sont relevés le mardi et le vendredi (source : football-data.co.uk).")
    st.markdown("**Comment lire le calendrier**")
    st.write("Les rencontres et classements sont collectés à la demande et, une fois la planification activée, toutes les heures environ. Les anciens relevés sont datés. Les horaires sont convertis en heure de Dakar. Un résultat est affiché uniquement après confirmation de fin de match.")
    st.write("Un champ « non disponible » signale une donnée manquante. Une date de collecte indique quand nous avons consulté la source.")
    st.markdown("**Comment lire une analyse**")
    st.write("Pour les championnats qui ont réussi leur examen, un modèle statistique (loi de Poisson) estime les chances de chaque issue à partir de la force de chaque équipe. Cette force est mesurée surtout avec les cotes de ses matchs déjà joués, et un peu avec ses buts et ses tirs cadrés. Les matchs récents comptent davantage. Le modèle ne connaît ni les blessures, ni les compositions, ni la cote du match à venir.")
    st.write("« 60 % » veut dire que, sur 10 matchs semblables, l’équipe devrait en gagner environ 6, donc ne pas gagner les 4 autres. Une analyse peut changer jusqu’au coup d’envoi si de nouveaux résultats arrivent. Ensuite, elle n’est plus jamais modifiée.")
    st.write("La Championship a raté l’examen : ses analyses sont affichées à l’essai, à part. Le Brésil a réussi l’examen et reprendra avec sa prochaine saison. Aucun conseil de mise n’est proposé.")
    st.write("Les deux combinés prennent les favoris du modèle au foot et au hockey. Le basket s’ajoutera si son modèle réussit son essai. Le combiné du jour a une chance sur deux ou sur trois de passer. Le cascadeur a moins d’une chance sur cent : il perd presque toujours. Chacun est figé avant son premier match, puis compté dans le bilan, gagné ou perdu.")
    st.write("Pour la NHL, le modèle donne une note à chaque équipe à partir des buts et des buts attendus, avec l’avantage du terrain et la fatigue d’un match la veille.")
    st.caption("18+. Les paris comportent un risque de perte. Aucun résultat sportif n’est garanti.")
if batch:
    small("Dernier relevé : " + instant(batch["created"]) + ", heure de Dakar.")
st.markdown("[Football data provided by the Football-Data.org API](https://www.football-data.org/). "
            "Cotes, tirs et Süper Lig : [football-data.co.uk](https://www.football-data.co.uk/). "
            "Buts attendus : [XG Mind](https://xgmind.com/), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), adaptés.")
