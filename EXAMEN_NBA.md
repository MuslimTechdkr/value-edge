# Examen NBA : règles fixées avant tout calcul

Écrit le 31 décembre 2026. Aucune performance n'a été calculée sur les saisons 2025-26 et 2026-27.

## Modèle
Une note par équipe et un apport habituel par joueur (`nba_model.py`). Si un titulaire régulier manque,
les chances de son équipe baissent. Les cotes ne sont pas utilisées.
Réglages choisis sur 2020-21 à 2023-24, après une saison de rodage, puis contrôlés sur 2024-25.
Part d'absence d'un joueur annoncé forfait (0,95) ou incertain (0,55) : fréquences de présence observées du
20 octobre au 15 novembre 2026, sans regarder les résultats. Cette période est exclue de l'examen.

## Deux parties, à réussir toutes les deux
1. **Rétrospective** : saison 2025-26 entière, 1 322 matchs, avec les joueurs réellement absents.
   Elle est un peu optimiste : la liste exacte n'est connue qu'au coup d'envoi.
2. **Conditions réelles** : 300 matchs du 16 novembre au 30 décembre 2026, avec la liste des blessés
   de la veille seulement (ou de deux ou trois jours si un relevé manque), jamais celle du jour.

Seuls les résultats des jours précédents servent à une prévision (jour américain).

## Réussite de chaque partie
Comparaison avec la fréquence de victoire à domicile, calculée au fil des matchs.
1. Score de Brier meilleur, borne haute de l'intervalle à 95 % sous zéro (2 000 tirages par semaine).
2. Même condition pour la perte logarithmique.
3. Écart de calibration sous le 95e centile de 20 000 simulations.

## Bookmaker, pour information
Sur les matchs dont la cote d'avant match est connue (depuis le 16 décembre), le rapport compare le modèle
au bookmaker. C'est trop peu de matchs pour conclure, et cela ne compte pas dans la réussite.

## Limites connues
Entre 2019 et 2022, 59 matchs reportés portent leur date d'origine dans la source. Aucun depuis 2023-24.

## Une seule fois
Empreintes des données inscrites dans le code. Marqueur créé avant le calcul, puis rapport privé.
Pas de second essai ni de réglage après coup. En cas d'échec, pas d'analyse NBA.
