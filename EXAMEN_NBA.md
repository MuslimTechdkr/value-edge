# Examen NBA : règles fixées avant tout calcul sur la saison d'examen

Écrit le 31 décembre 2026. La saison 2025-26 n'a servi à aucun réglage et aucune performance n'y a été calculée.

## Modèle
Une note par équipe (`nba_model.py`), corrigée après chaque match. Il donne la chance de victoire de chaque équipe.
Réglages choisis sur 2020-21 à 2023-24, après une saison de rodage (2019-20), puis contrôlés sur 2024-25.

## Données
BALLDONTLIE, offre gratuite. Rodage et réglage : 2019-20 à 2024-25. Examen : 2025-26, saison régulière,
coupe, barrages et phase finale. L'empreinte de chaque fichier est inscrite dans le code.
La saison 2018-19 est écartée : le contrôle de forme l'a refusée.
Seuls les résultats des jours précédents servent à une prévision (jour américain).

## Réussite : les trois conditions
Comparaison avec la fréquence de victoire à domicile, calculée au fil des matchs.
1. Score de Brier meilleur, borne haute de l'intervalle à 95 % sous zéro (2 000 tirages par semaine).
2. Même condition pour la perte logarithmique.
3. Écart de calibration sous le 95e centile de 20 000 simulations.

## Une seule fois
Marqueur créé avant le calcul, puis rapport privé. Pas de second essai ni de réglage après coup.
En cas d'échec, pas d'analyse NBA. Réussir ne montre pas que le modèle fait mieux que les bookmakers.
