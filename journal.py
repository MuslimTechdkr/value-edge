"""Noms courts et issue favorite. Aucun réseau."""
import re

import performance as perf

NB = "\u00a0"
SHORT = {
    "Buyuksehyr": "Basaksehir", "Goztep": "Göztepe", "Fenerbahce": "Fenerbahçe", "Genclerbirligi": "Gençlerbirligi",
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


def favourite(e):
    """Position de l'issue la plus probable : 0 domicile, 1 nul, 2 extérieur."""
    return perf.pick(e["probs"])


def strong(e):
    """Seuil du jaune, jugé sur le pourcentage affiché."""
    return max(perf.percents(e["probs"])) >= 50


def plain(text):
    """Empêche un nom reçu de la source d'être lu comme de la mise en forme."""
    return re.sub(r"([\\`*_{}\[\]()#+!|<>~:$])", r"\\\1", str(text).replace("\n", " "))
