# Résultat du deuxième examen NBA

Calcul unique du 2 janvier 2027, après publication des règles (commit d0a84cb). **Échec.** Il ne sera pas refait sur ces matchs.

| Condition | Modèle | Référence ou limite | Résultat |
|---|---|---|---|
| Brier | 0,4075 | 0,4940 | réussi |
| Perte logarithmique | 0,5922 | 0,6871 | réussi |
| Calibration | 0,0478 | 0,0413 au plus | **raté** |

875 bons favoris sur 1 322, contre 734 sans modèle. Une liste officielle existait à l'heure choisie pour 86 % des équipes.

## Diagnostic, après l'examen
- L'erreur vient surtout des matchs serrés : favoris annoncés à 55 %, gagnants 48 % du temps (453 matchs). Entre 60 et 70 %, c'est l'inverse : 65 % annoncés, 70 % réels.
- De 2021-22 à décembre 2026, 7 102 matchs en conditions réelles : annoncé 54,9 / 64,8 / 74,5 / 84,8 %, réel 54,5 / 66,3 / 75,4 / 86,8 %. Le modèle n'est donc pas trop sûr de lui en moyenne. L'ancien texte du site, qui le disait, est corrigé.
- Ces chiffres servent à comprendre. Ils ne remplacent pas un examen réussi.

## Décision d'affichage
« À l'essai » devient « Mesuré » : testé sur des matchs passés, chiffres montrés, mais pas d'examen réussi. « Validé » reste réservé aux examens réussis.
La NBA reste hors des combinés. Le contrôle de `ESSAI_NBA.md` continue sans changement.
