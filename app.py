"""Value Edge · lecture privée côté serveur, sans requête sportive."""
from datetime import date, timedelta
from html import escape
import os
import streamlit as st
from private_store import read_for_app, read_predictions_for_app, StorageError
import performance as perf
from collect import LEAGUES, EMPTY_TR, stamp, now, visible_turkey, unique_events, blocking_warnings, FeedError

st.set_page_config(page_title="Value Edge · Football", page_icon="⚽", layout="centered")
st.html("""
<style>
[data-testid="stHeader"] {background:transparent; height:0;}
.block-container {padding-top:4rem;max-width:850px;padding-bottom:2rem}
[data-testid="stMainBlockContainer"] [data-testid="stVerticalBlock"] {gap:.8rem}
.ve-brand,.ve-row,.ve-head,.ve-pair {display:flex;align-items:center;justify-content:space-between;gap:10px}
.ve-brand {margin:0 0 5px;font-weight:850;letter-spacing:-.8px;font-size:1.3rem}
.ve-brand small,.ve-head,.ve-foot {font-size:.73rem;font-weight:600;color:#536d64;letter-spacing:.03em}
.ve-mark{background:#006e56;color:#ceff86;border-radius:9px;padding:3px 8px;margin-right:7px;font-weight:900;font-style:italic}
.ve-hero {background:linear-gradient(105deg,#092f29,#085644);color:white;position:relative;
overflow:hidden;padding:24px;border-radius:21px;isolation:isolate}
.ve-hero svg {position:absolute;right:-24px;top:-11%;height:128%;z-index:-1;opacity:.65}
.ve-hero b {font-size:clamp(1.8rem,5.8vw,2.55rem);letter-spacing:-.045em;display:block;line-height:1.13;margin:10px 0}
.ve-hero small {font-weight:700;font-size:.72rem;letter-spacing:.1em;color:#d0ff92}
.ve-hero span {font-size:.86rem;color:#e1f3ed}
.ve-note {font-size:.85rem;padding:12px 14px;background:#e4efe8;border-radius:12px;color:#22493f}
.ve-title {font-size:1.3rem;font-weight:780;letter-spacing:-.03em;line-height:1.3;margin:7px 0 0}
.ve-head {margin-bottom:13px}
.ve-time {font-weight:780;letter-spacing:0;color:#007354;background:#e8f6ef;padding:4px 8px;border-radius:6px}
.ve-pair>div {flex:1;overflow-wrap:anywhere;line-height:1.25;font-weight:680;font-size:1rem}
.ve-pair>div:last-child {text-align:right}
.ve-pair strong {font-size:1.1rem;white-space:nowrap;min-width:34px;text-align:center}
.ve-row {border-bottom:1px solid #dfe8e4;padding:11px 0;font-size:.9rem}
.ve-row:last-child {border:0}
.ve-row small {color:#536d64;text-align:right}
.ve-foot {font-weight:450;line-height:1.65}
[data-testid="stVerticalBlockBorderWrapper"] {border-color:#dce8e2;background:white;border-radius:16px}
[data-testid="stBaseButton-secondary"] {color:#00664e;background:#f4f9f6;border-color:#d7e9df}
.ve-bar {display:flex;gap:2px;height:9px;border-radius:5px;overflow:hidden;margin:15px 0 7px}
.ve-bar i {display:block;height:100%}
.ve-odds {display:flex;justify-content:space-between;gap:8px;font-size:.74rem;color:#536d64;line-height:1.3}
.ve-odds>div:nth-child(2) {text-align:center}.ve-odds>div:last-child {text-align:right}
.ve-odds b {display:block;font-size:1.12rem;color:#17352d;letter-spacing:-.02em}
.ve-odds .top b {color:#006e56}
.ve-tag {font-size:.76rem;color:#33564b;background:#eef5f1;border-radius:8px;padding:7px 10px;margin-top:11px;line-height:1.45}
.ve-stats {display:grid;grid-template-columns:1fr 1fr;gap:9px}
.ve-stats>div {background:white;border:1px solid #dce8e2;border-radius:14px;padding:13px 14px;font-size:.76rem;color:#536d64;line-height:1.4}
.ve-stats b {display:block;font-size:1.5rem;letter-spacing:-.04em;color:#0b3a30;line-height:1.25}
@media (max-width:550px){
.block-container{padding:3.9rem 1rem 5rem}
.ve-hero {padding:20px 16px}.ve-hero svg {right:-80px;opacity:.42}
.ve-pair>div{font-size:.93rem}.ve-head{font-size:.7rem}
}
</style>
""")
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
    return (read_for_app if kind == "calendrier" else read_predictions_for_app)(token)


def stored(kind):
    # Le jeton fait partie de la clé : l'ajouter ou le changer agit immédiatement.
    return remembered(kind, os.getenv("VALUE_EDGE_READ_TOKEN", "").strip())


def read_analyses():
    """Une panne des analyses ne masque jamais le calendrier."""
    try:
        return perf.checked(stored("analyses"))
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
                if not entry["matches"]:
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


def match_header(item):
    home, away = item["teams"]
    score = item.get("score")
    middle = f"{score[0]} – {score[1]}" if score else "·"
    when = item.get("time") or "Heure à confirmer"
    st.html(f"""<div class="ve-head"><span>{txt(LEAGUES[item['code']])}</span>
        <span>{txt(item['status'])}</span><span class="ve-time">{txt(when)}</span></div>
        <div class="ve-pair"><div>{txt(home['name'])}</div><strong>{middle}</strong>
        <div>{txt(away['name'])}</div></div>""")


def row(left, right):
    return f'<div class="ve-row"><b>{txt(left)}</b><small>{txt(right)}</small></div>'


def analysis(item):
    """Barre 1/N/2 d'un match, uniquement si l'analyse correspond à ce jour."""
    e = perf.find(ledger, item)
    if not e:
        return False
    parts = perf.percents(e["probs"])
    best = max(range(3), key=lambda i: e["probs"][i])
    names = [e["home"], "Match nul", e["away"]]
    colors = ["#006e56", "#a9bdb4", "#7fb32e"]
    bar = "".join(f'<i style="width:{p}%;background:{c}"></i>' for p, c in zip(parts, colors))
    cells = "".join(f'<div class="{"top" if i == best else ""}"><b>{p} %</b>{txt(n)}</div>'
                    for i, (p, n) in enumerate(zip(parts, names)))
    st.html(f"""<div class="ve-bar" role="img" aria-label="Chances estimées">{bar}</div>
        <div class="ve-odds">{cells}</div><div class="ve-tag">{txt(perf.sentence(e))}</div>""")
    return True


@st.dialog("Fiche du match")
def details(item, info):
    match_header(item)
    analysed = analysis(item)
    st.caption(f"{label(date.fromisoformat(item['day']))} · Heure de Dakar")
    fields = row("Journée", item.get("matchday")) + row("Arbitre", item.get("referee"))
    for team in item["teams"]:
        r = team["rank"]
        pos, pts, played = (r.get(k) for k in ("position", "points", "playedGames"))
        detail = (f"Nº {pos} · {pts} pts · {played} matchs"
                  if all(n is not None for n in [pos, pts, played]) else ND)
        fields += row(team["name"], detail)
    st.html(fields)
    if item["code"] == "TSL":
        st.link_button("Source · Fédération turque", item["source"])
    else:
        st.markdown("[Source · football-data.org](https://www.football-data.org/)")
    st.caption("Match mis à jour par la source · "+instant(item.get("updated")))
    st.caption("Relevé du match · "+instant(item.get("read") or info.get("read")))
    st.caption("Relevé du classement · "+instant(info.get("rank_read")))
    if analysed:
        e = perf.find(ledger, item)
        home, away = (f"{g:.1f}".replace(".", ",") for g in e["goals"])
        st.html(row("Buts attendus par le modèle", f"{home} – {away}")
                + row("Analyse calculée", instant(e["computed"]))
                + row("Résultats utilisés jusqu'au", perf.short_day(e["results_until"])))
        if any(e["promoted"]):
            st.caption("Club promu cette saison · peu de résultats connus, analyse moins précise.")
        st.html('<div class="ve-note">' + txt(perf.WARNING) + "</div>")
    else:
        st.html('<div class="ve-note">' + txt(perf.why_missing(ledger, item)) + "</div>")
    st.caption("Le modèle ne connaît pas les absences, les compositions, la météo ni les cotes.")


batch, issue = read_batch()
ledger = read_analyses()
coverage = batch["leagues"] if batch else {}
matches = [m for v in coverage.values() for m in v["matches"]]
st.html('<div class="ve-brand"><span><span class="ve-mark">V</span>Value Edge</span><small>FOOTBALL · DAKAR</small></div>')
count = sum(m["day"] == TODAY.isoformat() and not coverage[m["code"]].get("stale") for m in matches)
summary = f"{count} rencontre{'s' if count != 1 else ''} au calendrier" if batch and any(v.get("read") and not v.get("stale") for v in coverage.values()) else "Calendrier non disponible"
st.html(f"""<div class="ve-hero">
<svg viewBox="0 0 240 180" fill="none" aria-hidden="true">
<g transform="rotate(-22 140 90)" stroke="#7ed4a3" stroke-width="1.3">
<path d="M42 -30V210M42 90H203M203 -30V210M74 -15V26H171V-15M74 200V154H171V200" opacity=".6"/>
<circle cx="122" cy="90" r="32" opacity=".65"/><circle cx="122" cy="90" r="2" fill="#7ed4a3"/>
<path d="M60 138Q123 141 164 56L186 29" stroke="#dbff91" stroke-dasharray="4 6" stroke-width="2"/>
<circle cx="60" cy="138" r="6" fill="#dbff91"/><circle cx="147" cy="84" r="5" fill="white"/>
<path d="M177 30L187 28L188 38M86 61l10 10m0-10L86 71m84 50l10 10m0-10l-10 10" stroke="#dbff91" stroke-width="3"/>
</g></svg>
<small>PROGRAMME DU JOUR</small><b>{label(TODAY)}</b><span>{summary}</span></div>""")
if issue:
    st.warning(issue)
elif blocking_warnings(batch["warnings"]):
    st.warning("Couverture partielle · " + " · ".join(blocking_warnings(batch["warnings"])))
if batch:
    st.caption("Dernier traitement · " + instant(batch["created"]) + " · Dakar")
    archived = [f"{LEAGUES[k]} · {instant(v.get('read'))}" for k, v in coverage.items() if v.get("stale")]
    if archived:
        st.warning("Relevés conservés, à vérifier — " + " / ".join(archived))
ahead = perf.ahead(ledger, now())
if ahead:
    st.html(f"""<div class="ve-note"><b>{ahead} analyse{'s' if ahead > 1 else ''} à venir</b> · Premier League et Ligue 1<br>
        {txt(perf.WARNING)}</div>""")
else:
    st.html('<div class="ve-note"><b>Pas d\'analyse fiable aujourd\'hui</b><br>Aucun match à venir analysé par le modèle.</div>')
if ahead and perf.old(ledger, now()):
    st.warning("Analyses à actualiser · dernier calcul le " + instant(ledger["updated"]))

agenda, record, leagues, method = st.tabs(["Matchs", "Performance", "Ligues", "Méthode"])
with agenda:
    dates = [TODAY + timedelta(days=n) for n in range(7)]
    older = {date.fromisoformat(m["day"]) for m in matches if date.fromisoformat(m["day"]) < TODAY}
    dates.extend(sorted(older, reverse=True))
    # Sans match aujourd'hui, ouvrir directement sur le prochain jour de match.
    busy = {m["day"] for m in matches}
    start_at = next((i for i, d in enumerate(dates[:7]) if d.isoformat() in busy), 0)
    selected = st.selectbox("Date à Dakar", dates, index=start_at, format_func=lambda d: "Aujourd’hui" if d == TODAY
                            else ("Archive · " + label(d) + " " + str(d.year) if d < TODAY else label(d)))
    league = st.selectbox("Championnat", ["ALL", *LEAGUES], format_func=lambda c: LEAGUES.get(c, "Tous les championnats"))
    slots = {"Toutes les heures":(0,24), "Avant midi":(0,12), "12 h – 18 h":(12,18), "Dès 18 h":(18,24)}
    slot = st.selectbox("Heure", list(slots))
    start, end = slots[slot]
    show = [m for m in matches if m["day"] == selected.isoformat() and league in ("ALL", m["code"])
            and (slot == "Toutes les heures" or (m["time"] and start <= int(m["time"][:2]) < end))]
    st.html(f'<div class="ve-title">{label(selected)}</div>')
    if league in ("TSL","ALL") and not any(m["code"]=="TSL" and m["day"]==selected.isoformat() for m in matches):
        st.caption("Süper Lig · " + EMPTY_TR)
    if not show and league != "TSL":
        state = coverage.get(league, {}).get("state")
        if not batch or state == "Indisponible":
            st.caption("Calendrier non disponible.")
        elif state == "Intersaison":
            st.caption("Intersaison · prochaine édition à confirmer.")
        else:
            st.caption("Aucune rencontre pour ces filtres dans les données reçues.")
    for match in sorted(show, key=lambda m:(m["time"] or "99:99", m["code"])):
        with st.container(border=True):
            info = coverage[match["code"]]
            if info.get("stale"):
                st.caption("Archive · statut au " + instant(info.get("read")))
            match_header(match)
            analysis(match)
            st.caption(("Fédération turque" if match["code"] == "TSL" else "football-data.org")
                       + " · relevé du " + instant(match.get("read") or info.get("read")))
            if st.button("Voir la fiche", key=match["id"], width="stretch"):
                details(match, coverage[match["code"]])
with record:
    st.html('<div class="ve-title">En direct · saison 2026/27</div>')
    live = perf.live(ledger)
    if not live["n"]:
        st.html('<div class="ve-note">Aucun match analysé n\'est encore terminé. Chaque analyse est enregistrée avant '
                "le coup d'envoi, puis comparée au résultat, réussite ou échec.</div>")
    else:
        st.html(f"""<div class="ve-stats"><div><b>{live['hits']} / {live['n']}</b>bons résultats (1, nul ou 2)</div>
            <div><b>{perf.rate(live['ref_hits'], live['n'])}</b>en choisissant toujours l'issue la plus fréquente</div></div>""")
        if live["n"] < 100:
            st.caption("Moins de 100 matchs : trop peu pour juger le modèle.")
        st.html("".join(row(line, detail) for line, detail in live["last"]))
    st.html('<div class="ve-title">Examen · saison 2025/26</div>')
    exam = perf.exam(ledger)
    if not exam:
        st.caption("Résultats de l'examen non disponibles.")
    for code, x in exam:
        st.html(f"""<div class="ve-note"><b>{txt(LEAGUES[code])} · {'réussi' if x['passed'] else 'échoué'}</b> · {x['n']} matchs</div>
            <div class="ve-stats" style="margin-top:9px"><div><b>{perf.rate(x['hits'], x['n'])}</b>bons résultats du modèle</div>
            <div><b>{perf.rate(x['ref_hits'], x['n'])}</b>sans modèle (issue la plus fréquente)</div></div>""")
    st.caption("Examen passé une seule fois, sur une saison jamais utilisée pour régler le modèle. "
               "Aucune comparaison avec les cotes des bookmakers : rien ne prouve que le modèle fait mieux qu'elles.")
with leagues:
    lines = ""
    for code, name in LEAGUES.items():
        entry = coverage.get(code, {})
        state = entry.get("state", EMPTY_TR if code == "TSL" else ND)
        if state == "Calendrier reçu":
            state = f"{len(entry['matches'])} sur 7 jours"
        if entry.get("stale"):
            state = "Archive · " + instant(entry.get("read"))
        if perf.is_open(ledger, code):
            state += " · analysé"
        lines += row(name, state)
    st.html(lines)
    st.caption("Les horaires et les résultats peuvent être transmis avec retard. Seules les dates confirmées sont affichées en Süper Lig.")
with method:
    st.markdown("**Comment lire le calendrier**")
    st.write("Les rencontres et classements sont collectés à la demande et, une fois la planification activée, toutes les 2 heures (heures paires, à Dakar). Les anciens relevés sont datés. Les horaires sont convertis en heure de Dakar. Un résultat est affiché uniquement après confirmation de fin de match.")
    st.write("Un champ « non disponible » signale une donnée manquante. Une date de collecte indique quand nous avons consulté la source.")
    st.markdown("**Comment lire une analyse**")
    st.write("Pour la Premier League et la Ligue 1, un modèle statistique (loi de Poisson) estime les chances de chaque issue à partir des buts marqués et encaissés, à domicile et à l’extérieur. Les matchs récents comptent davantage. Il ne connaît ni les blessures, ni les compositions, ni les cotes.")
    st.write("« 60 % » veut dire que, sur 10 matchs semblables, l’équipe devrait en gagner environ 6, donc ne pas gagner les 4 autres. Une analyse peut changer jusqu’au coup d’envoi si de nouveaux résultats arrivent. Ensuite, elle n’est plus jamais modifiée.")
    st.write("Les autres championnats n’ont pas été testés : seul leur calendrier est affiché. Aucun combiné ni conseil de mise n’est proposé.")
    st.caption("18+ · Les paris comportent un risque de perte. Aucun résultat sportif n’est garanti.")
st.markdown("---")
st.caption("Football data provided by the Football-Data.org API")
