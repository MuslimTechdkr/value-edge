# Résultat du troisième examen NBA

Calcul unique du 2 janvier 2027, après publication des règles (commit 76fc8a7). **Réussite.**

| Condition | Modèle | Référence ou limite | Résultat |
|---|---|---|---|
| Brier | 0,4097 | 0,4862 | réussi |
| Perte logarithmique | 0,5962 | 0,6793 | réussi |
| Calibration | 0,0151 | 0,0509 au plus | réussi |

592 bons favoris sur 862, contre 503 sans modèle. Une liste officielle existait à l'heure choisie pour 92 % des équipes.

Favoris annoncés 55,1 / 64,7 / 75,0 / 85,4 %, gagnants 56,1 / 66,1 / 74,3 / 88,0 %.

## Pour information
L'ancien modèle aurait aussi réussi sur ces matchs : 584 bons favoris, perte logarithmique 0,6017. Cette saison était donc plutôt favorable,
et l'examen ne prouve pas à lui seul que le nouveau modèle corrige les échecs de 2025-26 et de l'automne 2026. D'où le contrôle en direct.

## Décision
`nba_model2.py` est affiché avec le badge « Validé ». Contrôle unique sur ses 300 premiers matchs en direct, avec les trois mêmes conditions :
en cas d'échec, le badge redevient « Mesuré » tout seul.
L'essai de l'ancien modèle (`ESSAI_NBA.md`) et le duel silencieux (`ESSAI_NBA_COTES.md`) continuent sans être affichés.
