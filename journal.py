"""Mise en mots du journal : noms courts et titre du jour. Aucun réseau."""
import re

import performance as perf

NB = "\u00a0"
SHORT = {
    "Brighton & Hove Albion FC": "Brighton", "Coventry City FC": "Coventry", "Hull City AFC": "Hull",
    "Ipswich Town FC": "Ipswich", "Leeds United FC": "Leeds", "Manchester City FC": "Man. City",
    "Manchester United FC": "Man. United", "Newcastle United FC": "Newcastle",
    "Nottingham Forest FC": "Nott. Forest", "Tottenham Hotspur FC": "Tottenham",
    "AJ Auxerre": "Auxerre", "Angers SCO": "Angers", "ES Troyes AC": "Troyes", "Olympique Lyonnais": "Lyon",
    "Olympique de Marseille": "Marseille", "Paris Saint-Germain FC": "Paris SG", "Paris FC": "Paris FC",
    "RC Strasbourg Alsace": "Strasbourg", "Racing Club de Lens": "Lens", "Stade Brestois 29": "Brest",
    "Stade Rennais FC 1901": "Rennes", "OGC Nice": "Nice", "FC Internazionale Milano": "Inter",
    "Club Atlético de Madrid": "Atlético Madrid", "RC Deportivo La Coruña": "La Corogne",
    "Real Racing Club de Santander": "Santander", "RCD Espanyol de Barcelona": "Espanyol",
    "Sporting Clube de Portugal": "Sporting", "Wolverhampton Wanderers FC": "Wolverhampton",
    "West Bromwich Albion FC": "West Bromwich", "Queens Park Rangers FC": "QPR",
    "Rayo Vallecano de Madrid": "Rayo Vallecano", "Real Sociedad de Fútbol": "Real Sociedad",
    "Vitória SC": "Vitória SC", "FC Barcelona": "Barcelone",
    "Sport Lisboa e Benfica": "Benfica", "Sporting Clube de Braga": "Braga", "GD Estoril Praia": "Estoril",
    "CF Estrela da Amadora": "Estrela Amadora", "Académico de Viseu FC": "Académico Viseu",
    "Real Betis Balompié": "Betis", "RC Celta de Vigo": "Celta Vigo", "Deportivo Alavés": "Alavés",
    "RCD Mallorca": "Majorque", "Athletic Club": "Athletic Bilbao", "Sevilla FC": "Séville", "Valencia CF": "Valence",
    "Cagliari Calcio": "Cagliari", "Como 1907": "Côme", "AC Pisa 1909": "Pise", "Frosinone Calcio": "Frosinone",
    "Parma Calcio 1913": "Parme", "US Sassuolo Calcio": "Sassuolo", "Udinese Calcio": "Udinese",
    "Hellas Verona FC": "Vérone", "SSC Napoli": "Naples", "AS Roma": "Rome", "SS Lazio": "Lazio",
    "Bologna FC 1909": "Bologne", "Venezia FC": "Venise", "AC Milan": "AC Milan",
    "1. FC Heidenheim 1846": "Heidenheim", "1. FC Köln": "Cologne", "1. FC Union Berlin": "Union Berlin",
    "1. FSV Mainz 05": "Mayence", "Bayer 04 Leverkusen": "Leverkusen", "Borussia Dortmund": "Dortmund",
    "Borussia Mönchengladbach": "M'gladbach", "Eintracht Frankfurt": "Francfort", "FC Augsburg": "Augsbourg",
    "FC Bayern München": "Bayern", "FC St. Pauli 1910": "St. Pauli", "Hamburger SV": "Hambourg",
    "RB Leipzig": "Leipzig", "SC Freiburg": "Fribourg", "SV Werder Bremen": "Brême", "FC Schalke 04": "Schalke",
    "TSG 1899 Hoffenheim": "Hoffenheim", "VfB Stuttgart": "Stuttgart", "VfL Wolfsburg": "Wolfsburg",
    "FC Groningen": "Groningue", "FC Twente '65": "Twente", "Feyenoord Rotterdam": "Feyenoord",
    "Telstar 1963": "Telstar", "SBV Excelsior": "Excelsior", "NEC": "Nimègue", "PSV": "PSV", "AZ": "AZ",
}
MARKS = r"(?:AFC|ACF|FC|CF|SC|AC|AS|SS|SSC|US|CD|CS|GD|RC|CA|UD|BC|CFC|OSC)"


def short(name):
    """Nom d'affichage. Un club inconnu perd seulement ses sigles en début ou fin."""
    if name in SHORT:
        return SHORT[name]
    cut = re.sub(rf"^{MARKS}\s+|\s+{MARKS}(?:\s+\d+)?$", "", name).strip()
    return cut if len(cut) > 3 and name != "AC Milan" else name


def percent(e, i):
    return f"{perf.percents(e['probs'])[i]}{NB}%"


def favourite(e):
    """Position de l'issue la plus probable : 0 domicile, 1 nul, 2 extérieur."""
    return perf.pick(e["probs"])


def lead(entries):
    """Analyse la plus nette du jour, matchs à venir d'abord."""
    waiting = [e for e in entries if e["state"] == "avant"]
    return max(waiting or entries, key=lambda e: (max(e["probs"]), e["id"]), default=None)


def of(name):
    return ("d'" if name[0] in "AEIOUÉÈ" else "de ") + name


def score(pair):
    """Score insécable : jamais coupé en fin de ligne."""
    return f"{pair[0]}\u2060–\u2060{pair[1]}"


def strong(e):
    """Seuil du rouge, jugé sur le pourcentage affiché."""
    return max(perf.percents(e["probs"])) >= 50


def headline(e):
    home, away = short(e["home"]), short(e["away"])
    if e["state"] == "termine":
        return f"{home} {score(e['result'])} {away}"
    i = favourite(e)
    if i == 1:
        return f"Match nul à {percent(e, 1)} entre {home} et {away}"
    team, other = (home, away) if i == 0 else (away, home)
    return f"{team} à {percent(e, i)} contre {other}"


def standfirst(e, alone=False):
    """Deux ou trois phrases, tirées uniquement de l'analyse enregistrée."""
    home, away = short(e["home"]), short(e["away"])
    i = favourite(e)
    who = (home, "le nul", away)[i]
    if e["state"] == "termine":
        good = perf.outcome(e["result"]) == i
        return f"Avant le match, le modèle voyait {who} à {percent(e, i)}. {'Bon résultat.' if good else 'Raté.'}"
    if max(e["probs"]) < .45:
        text = "Match très ouvert : aucune issue ne se détache."
    elif alone:
        text = "Le seul match analysé du jour."
    else:
        text = "L'avantage le plus net du jour."
    others = [f"{label} à {percent(e, k)}" for k, label in
              enumerate((f"victoire {of(home)}", "nul", f"victoire {of(away)}")) if k != i]
    text += f" Les autres issues : {others[0]}, {others[1]}."
    new = [n for n, flag in zip((home, away), e["promoted"]) if flag]
    if new:
        text += (f" {new[0]} est promu" if len(new) == 1 else f" {new[0]} et {new[1]} sont promus")
        text += " : peu de résultats connus, analyse moins précise."
    return text


def plain(text):
    """Empêche un nom reçu de la source d'être lu comme de la mise en forme."""
    return re.sub(r"([\\`*_{}\[\]()#+!|<>~:$])", r"\\\1", str(text).replace("\n", " "))
