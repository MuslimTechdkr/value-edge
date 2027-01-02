"""Design « Obsidian Quantum » : petits blocs HTML. Aucun réseau, aucun calcul de modèle, aucune donnée inventée."""
from html import escape
import re
import unicodedata

NB = "\u00a0"
ND = "non disponible"
GREEN = 50  # pourcentage affiché à partir duquel une issue est en vert ; en dessous, elle reste bleue
LEAST = 30  # en dessous, un pourcentage de réussite ne veut rien dire


def txt(value):
    return escape(str(value)) if value is not None and value != "" else ND


def comma(value):
    return str(value).replace(".", ",")


def initials(name):
    """Trois lettres pour la pastille d'une équipe, à la place d'un logo : Marseille -> MAR, Man. City -> MCI."""
    plain = unicodedata.normalize("NFKD", str(name)).encode("ascii", "ignore").decode().upper()
    words = re.findall(r"[A-Z0-9]+", plain)
    if len(words) > 1 and len(words[0]) + len(words[1]) > 2:
        return (words[0][0] + words[1][:2])[:3]
    return "".join(words)[:3] or "?"


def fine(text):
    """Espaces insécables avant %, :, ? et autour des guillemets : rien ne commence une ligne par un signe."""
    return re.sub(r" (?=[%:?;!»])|(?<=«) ", NB, str(text))


def badge(text, kind="vert"):
    return f'<span class="q-badge q-{kind}">{txt(text)}</span>'


# Validé : examen réussi. Mesuré : testé sur des matchs passés, sans examen réussi.
VALID, MEASURED = badge("Validé", "bleu"), badge("Mesuré", "ambre")


def top(day, hour):
    return (f'<div class="q-top"><div><b>VALUE<i>EDGE</i></b><small>OBSIDIAN QUANTUM</small></div>'
            f'<div><b>{txt(day)}</b><small>Dakar · {txt(hour)}</small></div></div>')


def title(text, mark=""):
    return f'<div class="q-title"><h1>{txt(text)}</h1>{mark}</div>'


def section(text, side=""):
    """Titre de section ; `side` est déjà du HTML sûr."""
    return f'<div class="q-section"><h2>{txt(text)}</h2><span>{side}</span></div>'


def row(left, right):
    return f'<div class="q-row"><span>{txt(left)}</span><b>{txt(right)}</b></div>'


def card(inner, kind=""):
    return f'<div class="q-card{" q-" + kind if kind else ""}">{inner}</div>'


def block(name, inner, mark=""):
    """Carte d'analyse avec son titre."""
    return card(f'<div class="q-head"><h3>{txt(name)}</h3>{mark}</div>{inner}', "quantum")


def summary(kicker, mark, cells):
    """Vue synthétique : deux grands nombres."""
    body = "".join(f"<div><b>{txt(n)}</b><span>{txt(name)}</span></div>" for n, name in cells)
    return card(f'<div class="q-kicker"><span>{txt(kicker)}</span>{mark}</div><div class="q-two">{body}</div>', "jour")


def lead(value):
    """Couleur de l'issue la plus probable : verte à partir de 50 %, sinon bleue."""
    return "q-on" if value >= GREEN else "q-tete"


def bar(parts, best):
    """Barre horizontale des chances : l'issue la plus probable en vert (bleu clair sous 50 %), le nul en gris, l'autre en bleu foncé."""
    kinds = ["autre", "nul", "autre"] if len(parts) == 3 else ["autre", "autre"]
    kinds[best] = "fav" if parts[best] >= GREEN else "mince"
    return ('<div class="q-bar" aria-hidden="true">' + "".join(f'<i class="q-{k}" style="flex-grow:{max(p, 1)}"></i>' for k, p in zip(kinds, parts)) + "</div>")


def teams(names, best=None):
    """Deux équipes face à face, avec leurs pastilles. `best` : 0 ou 1 pour mettre un nom en avant."""
    (home, away), side = names, [" class=q-strong" if i == best else "" for i in range(2)]
    return (f'<div class="q-teams"><em class="q-dot">{initials(home)}</em><strong{side[0]}>{txt(home)}</strong><small>VS</small>'
            f'<strong{side[1]}>{txt(away)}</strong><em class="q-dot q-away">{initials(away)}</em></div>')


def chances(parts, best):
    signs = ("1", "N", "2") if len(parts) == 3 else ("1", "2")
    return '<div class="q-parts">' + "".join(f'<span{f" class={lead(p)}" if i == best else ""}>{s} · {p}{NB}%</span>' for i, (s, p) in enumerate(zip(signs, parts))) + "</div>"


def match(league, when, names, parts=None, best=None, extra="", score=None, verdict=""):
    """Carte d'un match. `best` : place de l'issue la plus probable. `extra` et `verdict` sont déjà du HTML sûr."""
    front = None
    if parts and not (len(parts) == 3 and best == 1):
        front = 0 if best == 0 else 1
    html = f'<div class="q-when"><span>{txt(league)}</span><b>{txt(when)}</b></div>' + teams(names, front)
    if score:
        html += f'<div class="q-score"><b>{txt(score)}</b>{verdict}</div>'
    if parts:
        html += bar(parts, best) + chances(parts, best)
    return html + extra


def double(name, value, net):
    return f'<div class="q-double"><span>{txt(name)} ou nul</span><b{" class=q-net" if net else ""}>{value}{NB}%</b></div>'


def outcomes(names, parts, best):
    """Les issues en grandes cases, puis la barre."""
    cells = "".join(f'<div{f" class={lead(p)}" if i == best else ""}><small>{txt(n)}</small><b>{p}{NB}%</b></div>' for i, (n, p) in enumerate(zip(names, parts)))
    long = " q-long" if len(parts) == 3 and max(len(w) for n in names for w in str(n).split() or [""]) > 8 else ""
    return f'<div class="q-cells q-n{len(parts)}{long}">{cells}</div>{bar(parts, best)}'


def versus(heads, model, market):
    """Modèle contre marché, en points de pourcentage. Seulement quand des cotes existent."""
    line = lambda name, cells, kind="": f'<tr{kind}><th scope="row">{name}</th>{"".join(cells)}</tr>'
    gaps = [f'<td{" class=q-on" if g > 0 else ""}>{"+" if g > 0 else "−" if g < 0 else ""}{abs(g)} pp</td>' for g in (a - b for a, b in zip(model, market))]
    return ('<table class="q-table"><thead><tr><th scope="col">Source</th>' + "".join(f'<th scope="col">{txt(h)}</th>' for h in heads) + "</tr></thead><tbody>"
            + line("Modèle", [f"<td>{x}{NB}%</td>" for x in model], " class=q-model") + line("Marché", [f"<td>{x}{NB}%</td>" for x in market])
            + line("Écart", gaps) + "</tbody></table>")


def combo(name, state, chance, odds, players, best=False):
    """Un combiné : chance, cote juste et équipes choisies (chance, nom), la plus nette d'abord."""
    marks = {"gagne": badge("Gagné"), "perdu": badge("Perdu", "rouge"), "annule": badge("Annulé", "gris")}
    chips = "".join(f"<span>{txt(n)} <b>{100 * p:.0f}</b></span>" for p, n in sorted(players, key=lambda x: (-x[0], x[1])))
    return card(f'<div class="q-head"><h3>{txt(name)}</h3>{marks.get(state, "")}</div>'
                f'<div class="q-combo"><b>{txt(chance)}</b><span>{len(players)} équipes, cote juste {txt(odds)}</span></div><div class="q-chips">{chips}</div>',
                "jour" if best else "")


def line(when, names, best, value, under=""):
    """Ligne courte : heure, deux équipes, chance."""
    both = "".join(f'<span{" class=q-strong" if i == best else ""}>{txt(n)}</span>' for i, n in enumerate(names))
    return f'<div class="q-line"><small>{txt(when)}</small><div>{both}{under}</div><b{"" if value >= GREEN else " class=q-tete"}>{value}</b></div>'


def grid(heads, lines, nets, both=False):
    """Tableau : match à gauche, trois chances à droite, en vert à partir du seuil de chaque colonne (ou, si `both`, pour un non net)."""
    html = f'<div class="q-mk q-mkh"><span></span>{"".join(f"<i>{txt(h)}</i>" for h in heads)}</div>'
    for kicker, names, values in lines:
        cells = ""
        for p, net in zip(values, nets):
            c = round(100 * p)
            cells += f'<i{" class=q-net" if c >= net or both and 100 - c >= net else ""}>{c}</i>'
        html += f'<div class="q-mk"><span>{f"<small>{kicker}</small>" if kicker else ""}{names}</span>{cells}</div>'
    return card(html)


def performance(hits, n, kicker, more=""):
    """Grand pourcentage de réussite. `more` : graphique ou comparaison, déjà sûr."""
    told = (f'<b>{comma(f"{100 * hits / n:.1f}")}{NB}%</b><span>Prédictions correctes</span>' if n >= LEAST
            else f"<b>—</b><span>Pourcentage dès {LEAST} matchs</span>")
    return card(f'<div class="q-kicker"><span>{txt(kicker)}</span>{badge(f"{n} match" + ("s" if n > 1 else ""), "bleu")}</div>'
                f'<div class="q-perf"><div>{told}</div>'
                f'<div><b>{hits} / {n}</b><span>Réussites / total</span></div></div>{more}', "quantum")


def columns(items):
    """Une colonne par période : (nom, réussites, total). La dernière en vert."""
    cells = "".join(f'<div><small>{round(100 * hits / n)}</small><i style="height:{max(3, round(84 * hits / n))}px"{" class=q-last" if k == len(items) - 1 else ""}></i>'
                    f'<span>{txt(name)}<br>{hits}/{n}</span></div>' for k, (name, hits, n) in enumerate(items))
    return f'<div class="q-cols">{cells}</div>' if items else ""


def calibration(lines, names=("Annoncée", "Observée")):
    """Deux barres par ligne, bleue puis verte : (nom, première part, seconde part)."""
    html = "".join(f'<div class="q-cal"><span>{txt(name)}</span><div><i style="width:{100 * a:.0f}%"></i><i style="width:{100 * b:.0f}%"></i></div>'
                   f"<b>{100 * a:.0f} / {100 * b:.0f}{NB}%</b></div>" for name, a, b in lines)
    return html + f'<div class="q-legend"><span>{txt(names[0])}</span><span>{txt(names[1])}</span></div>'


def results(items):
    """Derniers résultats : (équipes, score, réussi ? ou None, précision)."""
    html = ""
    for names, score, good, under in items:
        mark = "" if good is None else badge("Réussi") if good else badge("Échec", "rouge")
        html += f'<div class="q-res"><div><b>{txt(names)}</b>{f"<small>{txt(under)}</small>" if under else ""}</div><span>{txt(score)}</span>{mark}</div>'
    return html
