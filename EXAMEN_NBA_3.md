# Troisième examen NBA : règles fixées avant le calcul

Écrit le 2 janvier 2027. Le calcul n'a pas encore été fait.

## Pourquoi
L'ancien modèle trouve bien les gagnants mais a raté deux fois la condition de calibration. Le propriétaire veut un modèle qui réussit.
Un nouveau modèle a donc été réglé sur toutes les saisons déjà vues, puis doit passer un examen sur des matchs jamais utilisés.

## Modèle
`nba_model2.py`. Trois changements : notes en points d'écart, avantage du terrain qui suit son époque, apport de tout l'effectif
disponible (il suit les transferts). Toujours sans cotes. Réglages choisis sur 2020-21 à décembre 2026.
Choix de la méthode sur 2020-21 à 2023-24, contrôle sur 3 149 matchs suivants : 2 123 bons favoris contre 2 100 pour l'ancien modèle.
Les deux examens ratés portent sur des saisons qui font maintenant partie du réglage : ils ne sont pas repassés.

## Matchs d'examen
Saison 2018-19, du 18 décembre 2018 (premier jour avec une liste officielle complète dans la source) à la finale de juin 2019 : 862 matchs.
Aucune ligne de cette saison n'a servi à un réglage, à un examen ou à un contrôle. Seuls des effectifs ont été comptés avant l'examen.
Rodage : 2015-16, 2016-17, 2017-18 et le début de 2018-19, dont les performances n'ont pas été regardées non plus.

## Ce que le modèle sait
Résultats et feuilles des jours précédents, et dernière liste officielle des blessés imprimée à 14 h de New York au plus tard (19 h à Dakar en hiver).
À défaut, liste du match précédent de l'équipe s'il date de deux jours au plus. Parts d'absence de `EXAMEN_NBA_2.md`.

## Réussite
Les trois conditions de `EXAMEN_NBA.md`, avec le même code. Le résultat de l'ancien modèle sur ces matchs est donné pour information.

## Conséquence
- Réussite : ce modèle remplace l'ancien sur le site et la NBA passe en « Validé ». L'essai en direct de l'ancien modèle continue en silence.
  Le nouveau est suivi en direct ; s'il rate les trois conditions sur ses 300 premiers matchs, le badge est retiré.
- Échec : rien ne change sur le site, et il n'y a pas de second calcul sur ces matchs.

## Limites à dire
- Ces matchs sont anciens et précèdent le réglage : le basket a changé depuis.
- Le site lit la liste d'ESPN, pas la liste officielle.
- Rien ne prouve que le modèle fait mieux que les bookmakers.
