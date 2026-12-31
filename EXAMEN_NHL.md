# Examen NHL : règles fixées avant tout calcul

Écrit le 31 décembre 2026. Aucune performance n'a été calculée sur les saisons 2025-26 et 2026-27.

## Modèle
Une note par équipe (`nhl_model.py`), corrigée après chaque match avec les buts et les buts attendus.
Réglages choisis sur 2019-20 à 2022-23, après une saison de rodage. Le contrôle sur 2023-24 et 2024-25 a montré
un léger excès de confiance ; la pente a été abaissée de 0,9 à 0,8 avant de figer le modèle.
Le gardien titulaire, les absences et les cotes ne sont pas pris en compte.

## Matchs jugés
Saison 2025-26 entière et saison 2026-27 jusqu'au 30 décembre 2026, réunies en un seul examen.
Les matchs décidés aux tirs au but sont exclus : la source ne donne pas leur vainqueur. La chance annoncée
est donc celle de gagner si le match ne va pas aux tirs au but.
Seuls les résultats des jours précédents servent à une prévision.

## Réussite : les trois conditions des autres examens
Comparaison avec la fréquence de victoire à domicile, calculée au fil des matchs.
1. Score de Brier meilleur, borne haute de l'intervalle à 95 % sous zéro (2 000 tirages par semaine).
2. Même condition pour la perte logarithmique.
3. Écart de calibration sous le 95e centile de 20 000 simulations.

## Une seule fois
Empreintes des données inscrites dans le code. Marqueur créé avant le calcul, puis rapport privé.
Pas de second essai ni de réglage après coup. En cas d'échec, pas d'analyse NHL.
Réussir ne montre pas que le modèle fait mieux que les bookmakers.

Données MoneyPuck.com, usage non commercial.
