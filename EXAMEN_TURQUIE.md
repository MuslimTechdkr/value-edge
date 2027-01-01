# Examen de la Süper Lig et comparaison avec les bookmakers : règles fixées avant tout calcul

Écrit le 1er janvier 2027, avant tout calcul de performance sur la Turquie et avant toute comparaison avec des cotes.
Source : football-data.co.uk, permission écrite du 1er janvier 2027 (usage privé, non commercial).

## 1. Examen de la Süper Lig
- Modèle P0 des examens précédents, sans aucun changement de réglage. Aucune donnée turque n'a servi à le régler.
- Apprentissage 2018-19 à 2024-25, examen 2025-26 : 306 matchs, 18 clubs, aucun match exclu.
- Apprentissage seulement : 31 matchs sans aucune statistique de jeu sont retirés, car leur score a été fixé sur tapis
  vert (29 après les retraits de Hatayspor et Gaziantep en 2023, deux matchs arrêtés en 2023-24 et 2024-25).
- Seuls les résultats des jours précédents servent à une analyse.
- Réussite si les trois conditions sont remplies, comme aux autres examens : Brier et perte logarithmique meilleurs que
  les fréquences moyennes, borne haute à 95 % sous zéro ; calibration sous le 95e centile de 20 000 simulations.
- Une seule fois. Pas de second essai sur cette saison, pas de réglage après coup.

## 2. Comparaison avec les bookmakers (mesure, pas un examen)
- Neuf championnats, saison 2025-26, modèle P0 recalculé sur les mêmes fichiers. Le site utilise aussi les xG dans sept
  championnats : l'écart mesuré entre les deux versions est faible.
- Bookmakers : cote moyenne de clôture, marge retirée en divisant chaque inverse de cote par leur somme.
- Mesures : bons résultats, perte logarithmique, Brier, écart apparié avec intervalle à 95 % par blocs de semaine.
- Pari fictif, une seule règle : une unité sur chaque issue où chance du modèle × cote moyenne d'ouverture ≥ 1,05.
  Rendement par championnat et au total. Aucun autre seuil ne sera essayé sur cette saison.
- Mélange : poids du modèle de 0 à 1 par pas de 0,05, choisi sur 2024-25 seulement, tous championnats ensemble, puis
  mesuré une fois sur 2025-26. Si le poids choisi est 0, le modèle n'ajoute rien aux cotes.
- Une ligue qui bat les bookmakers sur une saison ne prouve rien à elle seule : neuf ligues sont regardées à la fois.

## Conséquences
- Turquie réussie : ses analyses pourront ouvrir sur le site, dès qu'un calendrier fiable sera branché.
- Turquie ratée : pas d'analyse, sauf « à l'essai » si le propriétaire le demande.
- Le résultat de la comparaison est donné tel quel. Il ne débouche sur aucun conseil de pari.
