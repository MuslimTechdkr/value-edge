# NHL avec absents et gardiens, à l'essai

Écrit le 2 janvier 2027, avant toute prévision de ce complément.

## Modèle
`nhl_squad.py` corrige la chance du modèle NHL validé, qui reste inchangé et reste le chiffre principal.
- **Absents** : composition devinée d'après les quinze derniers matchs, moins les joueurs signalés blessés, forfaits ou suspendus. Un joueur « incertain » compte pour 60 % d'une absence. La valeur de la composition est comparée à celle des derniers matchs.
- **Gardien** : buts évités par rapport aux buts attendus, comparés aux gardiens habituels de l'équipe. Sans gardien annoncé, aucune correction.

Poids choisis sur 2019-20 à 2022-23, puis contrôle sur 2 465 matchs de 2023-24 et 2024-25, avec les vraies absences et les vrais gardiens :

| | Perte logarithmique | Bons résultats |
|---|---|---|
| Modèle validé | 0,65924 | 1 469 |
| Avec absents | 0,65670 | 1 477 |
| Avec absents et gardiens | 0,65650 | 1 479 |

Gain de 0,0027, erreur type 0,0011. Plusieurs variantes ont été regardées sur ces deux saisons : ce contrôle est optimiste. L'apport des gardiens seuls n'est pas démontré.

## Règles
- Prévision enregistrée avant match et figée au coup d'envoi, comme le modèle validé. Un match sans ce complément n'est pas ajouté après coup.
- Le chiffre affiché est marqué « À l'essai ». Il n'entre pas dans les combinés.
- Une panne (source, clé, quota) ne touche jamais le modèle validé.
- L'empreinte du modèle est inscrite au premier passage. S'il change, l'essai s'arrête.
- Verdict unique sur les 500 premiers matchs terminés hors tirs au but. Réussite : les trois conditions de `EXAMEN_NHL.md`, et une perte logarithmique au plus égale à celle du modèle validé.
- 500 matchs ne suffisent pas à prouver un si petit gain. Une réussite ne change rien toute seule : le propriétaire décide.

## Sources
Feuilles de match et blessés : SportsDataverse, CC BY 4.0. Gardiens passés : MoneyPuck.com. Gardiens annoncés : PuckAPI, trois relevés par jour au plus.
