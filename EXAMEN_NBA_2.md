# Deuxième examen NBA : règles fixées avant le calcul

Écrit le 2 janvier 2027. Le calcul n'a pas encore été fait.

## Pourquoi
Le premier examen avait deux parties. La saison 2025-26 avec les vrais absents a été réussie. Les 300 matchs de l'automne 2026,
en conditions réelles, ont manqué la condition de calibration. 300 matchs, c'est peu : une source permet maintenant de refaire
les conditions réelles sur une saison entière.

## Modèle
`nba_model.py`, celui affiché sur le site, sans aucun changement. Les cotes ne sont pas utilisées.

## Matchs
Les 1 322 matchs de 2025-26, phase finale comprise. Chaque match compte, même si une liste manque.

## Ce que le modèle sait
- Résultats et feuilles des jours précédents seulement.
- Dernière liste officielle de la NBA imprimée à 13 h de New York au plus tard le jour du match (18 h à Dakar en hiver).
  Le site calcule souvent plus tard : cette heure est donc prudente.
- Si l'équipe n'a pas encore de liste pour ce match, celle de son match précédent, s'il date de deux jours au plus.
- Part d'absence par statut : fréquences observées chez les titulaires réguliers de 2021-22 à 2024-25. Forfait 0,98 ; très incertain 0,90 ;
  incertain 0,42 ; probable 0,08 ; disponible 0,05.

Ces choix ont été faits sur 2021-22 à 2024-25. Sur ces quatre saisons, le modèle passe les trois conditions à chaque fois.

## Réussite
Les trois conditions de `EXAMEN_NBA.md`, avec le même code (`nba_exam.judge`) : Brier, perte logarithmique, calibration.

## Conséquence
- Réussite : la NBA passe en « Validé », avec les limites ci-dessous écrites sur le site. L'essai en direct de `ESSAI_NBA.md` continue sans
  changement. S'il échoue sur ses 300 matchs, le badge est retiré.
- Échec : la NBA reste à l'essai. Pas de second calcul sur ces matchs.

## Limites à dire
- Ces matchs ne sont pas neufs : ils ont servi au premier examen avec les vrais absents, et leur résultat était connu quand le poids des
  absences est passé de 5 à 4. La preuve est moins forte qu'avec des matchs jamais vus.
- Le site lit la liste d'ESPN, pas la liste officielle.
- L'échec de l'automne 2026 reste affiché : 189 bons résultats sur 300, avec des chances trop hautes.
- Rien ne prouve que le modèle fait mieux que les bookmakers.

## Une seule fois
Empreintes des données dans `nba_exam2_inputs.json`. Le rapport est marqué avant le calcul, qui refuse de recommencer.
