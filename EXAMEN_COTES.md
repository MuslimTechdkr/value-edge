# Examen du modèle P1 : règles fixées avant tout calcul sur 2026-27

Écrit le 1er janvier 2027. Aucun résultat de 2026-27 n'a servi à construire ce modèle.

## Le modèle
- `odds_model.py`. Chaque club a une force en attaque et en défense, corrigée après chaque match : surtout par la cote de
  clôture de ce match déjà joué, un peu par les buts et les tirs cadrés.
- **La cote du match à prédire n'est jamais utilisée.** Un match n'est appris que cinq jours plus tard.
- Réglages choisis sur 2020-21 à 2023-24 (neuf championnats), contrôlés sur 2024-25, puis figés. Sur 2024-25 : perte
  logarithmique 0,970 contre 0,989 pour P0 et 0,962 pour les bookmakers.
- La saison 2025-26 n'a pas servi aux réglages. Elle a déjà servi à comparer P0 aux bookmakers, donc elle n'est pas l'examen.

## Données de l'examen
- Matchs de 2026-27 joués jusqu'au 31 décembre 2026 inclus, neuf championnats, football-data.co.uk. Un seul téléchargement.
- Apprentissage : 2018-19 à 2025-26, plus les matchs de 2026-27 joués au moins cinq jours avant celui à prédire.
- Scores sur tapis vert, sans aucune statistique de jeu, retirés partout. L'empreinte des données est écrite dans le
  marqueur avant le calcul.

## Réussite générale : remplacer P0
Sur tous les matchs ensemble, les deux conditions :
1. perte logarithmique de P1 plus basse que celle de P0 d'au moins 0,005, l'écart déjà obtenu avec les xG ;
2. borne haute à 95 % de cet écart sous zéro (blocs de semaine par championnat et saison, comme aux autres examens).

## Réussite par championnat : ouvrir ou fermer
Les trois conditions habituelles contre les fréquences moyennes : Brier, perte logarithmique, calibration.
- Championship : elle avait raté avec P0 sur 2025-26. Elle est réexaminée ici sur une autre saison, comme prévu. Réussite :
  elle ouvre normalement. Échec : elle reste « à l'essai ».
- Un championnat déjà ouvert qui ne remplit pas les trois conditions sur cette demi-saison, plus courte, garde P0.
- Neuf championnats sont testés à la fois : un échec ou une réussite isolé peut venir du hasard.

## Une seule fois
Marqueur, calcul, rapport privé. Pas de second essai sur ces matchs, pas de réglage après coup.
Les bookmakers sont donnés pour comparaison. Réussir ne veut pas dire les battre : sur 2024-25, P1 restait derrière eux.
