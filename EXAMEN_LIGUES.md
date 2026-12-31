# Examen des sept autres ligues : règles fixées avant tout calcul

Écrit le 31 décembre 2026, avant tout calcul de performance sur ces ligues.
Ligues : Liga, Serie A, Bundesliga, Primeira Liga, Eredivisie, Championship, Brasileirão.

## Modèle
P0, celui de l'examen de la Premier League et de la Ligue 1, sans aucun changement de réglage.
Il a été choisi sur ces deux championnats seulement ; aucune donnée des sept ligues n'a servi à le régler.

## Données
- Europe : apprentissage 2018-19 à 2024-25 (OpenFootball, révision épinglée), examen 2025-26 (football-data.org).
  Serie A 2024-25 vient de football-data.org, car dix résultats manquent dans l'archive.
- Brésil : apprentissage 2023 à 2025, examen 2026 (football-data.org). Trois saisons d'apprentissage au lieu de sept.
- Saison d'examen complète obligatoire. L'empreinte de chaque fichier est inscrite dans le code avant l'examen.
- Championship : saison régulière seulement, les cinq matchs de barrage sont retirés.
- Eredivisie 2019-20 : saison arrêtée, 232 matchs joués, aucun résultat inventé.
- Seuls les résultats des jours précédents servent à une analyse. Au Brésil, le jour est celui de São Paulo.
- Matchs interrompus puis terminés ou rejoués : gardés avec le score final. Aucun match d'examen n'est exclu.
  Une recherche dans la presse, non exhaustive, n'a trouvé aucun score fixé sur tapis vert dans ces saisons ;
  un cas découvert plus tard sera signalé, sans refaire l'examen.

## Réussite, ligue par ligue
Les trois conditions doivent être remplies, comme au premier examen :
1. score de Brier meilleur que les fréquences moyennes, borne haute de l'intervalle à 95 % sous zéro ;
2. même condition pour la perte logarithmique ;
3. écart de calibration maximal sous le 95e centile de 20 000 simulations (graine fixe).

Un modèle parfaitement calibré échouerait à la condition 3 environ une fois sur vingt par ligue.

## Une seule fois
Un marqueur est créé avant le calcul, puis le rapport. Pas de second essai, pas de réglage après coup.
Une ligue qui échoue garde son calendrier, sans analyse. Elle ne pourra être réexaminée que sur une autre saison.
Réussir l'examen ne montre pas que le modèle fait mieux que les bookmakers.
