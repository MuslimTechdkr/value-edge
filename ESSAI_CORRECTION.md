# Correction des gros favoris au foot, comparée en silence

Écrit le 1er janvier 2027, avant le premier match concerné.

## Idée
Sur les saisons passées, le modèle P1 annonce des chances trop basses pour les gros favoris. Une formule fixe
(`sharp_model.py`) relève un peu ces chances. Elle est réglée sur 2020-21 à 2023-24.
Sur 2024-25 et 2025-26 (6 478 matchs, neuf championnats), la perte logarithmique passe de 0,9782 à 0,9767 :
écart -0,0015, intervalle à 95 % de -0,0027 à -0,0004. Sur 2025-26 seule, l'intervalle touche zéro.
Une dizaine d'autres idées ont été essayées sur ces mêmes saisons : ce contrôle est donc un peu optimiste.

## Règles
- Matchs du 2 janvier au 31 mai 2027, tous championnats, prévus par P1 avant le coup d'envoi et terminés.
- La correction s'applique à la prévision déjà figée. Rien n'est affiché, rien ne change sur le site ni dans les combinés.
- Son empreinte est inscrite au premier passage. Si le fichier change, la comparaison s'arrête.
- Un seul verdict, à partir du 8 juin 2027, avec au moins 500 matchs.
- Réussite : perte logarithmique plus basse que P1 et score de Brier au plus égal. Le propriétaire décide ensuite.

## Limite connue
Il faudrait environ 7 000 matchs pour prouver un gain aussi petit. Ce verdict dira surtout si la correction ne nuit pas.
