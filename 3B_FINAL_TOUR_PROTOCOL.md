# Ultime tour 3B — protocole fixé AVANT calcul

Base main ade4c621b003b3c3bfabecc94867e6549465e0b6. Aucun résultat
2025/26 ou 2026/27 ne sera lu. Les archives OpenFootball figées et les identités
approuvées sont inchangées. Apprentissage en ligne 2018/19–2022/23 uniquement,
évaluation 2023/24 et 2024/25 uniquement, Montpellier–Saint-Étienne du
16/03/2025 exclu (accord propriétaire). 760 PL et 611 FL1 attendus.
Les deux saisons COVID restent incluses. Aucun résultat du jour ou futur en entrée.

## Variantes, liste fermée (aucune autre tentative)

- Référence primaire P0 : Poisson actuel model3b.py, inchangé. Moyennes
  ligue initiales 1,4/1,1 buts avec 8 pseudo-matchs, demi-vie 365 jours,
  lissage par 8 pseudo-matchs, taux bornés 0,15–5, distribution 0–30 buts.
  Prior promus/retours attaque 0,90, défense 1,10 ; réinitialisation de leurs
  statistiques. Pas d'ajustement après ce tour.
- P1 : même modèle, même paramètres, sauf statistiques d'équipe de buts
  observés corrigées par la force Elo pré-match de l'adversaire. Pour chaque
  adversaire de rating R, facteur f = clip(10**((R-1500)/800), 2/3, 1.5).
  Buts marqués corrigés = buts marqués * f ; buts encaissés corrigés =
  buts encaissés / f. Les compteurs de matchs et moyennes ligue suivent
  les observations non corrigées. Utiliser uniquement les ratings avant
  les matchs du jour ; l'état Elo est mis à jour après le lot quotidien.
  Elo : départ 1500, promus/retours 1450, K=20, domicile +70, régression
  de 25% vers 1500 au changement de saison ; modèle Davidson, paramètre
  du nul dérivé des fréquences antérieures. Dans P1 la force adverse ne
  modifie que les observations historiques, pas un multiplicateur supplémentaire
  lors de la prédiction. Pas de recalibrage.
- M25 : mélange convexe 25% Elo + 75% P0, identique dans les deux ligues.
- M50 : 50% Elo + 50% P0.
- M75 : 75% Elo + 25% P0.
- Fréquences cumulées lissées (un pseudo-compte par classe) et Elo pur :
  références descriptives seulement, non éligibles à ce tour.

Tous les autres réglages du lot 3B sont inchangés. Pas de mélange avec P1,
pas de poids différent par ligue, pas de recherche ou optimisation après ce tour.

## Critères et analyse

Tous les modèles sur exactement les mêmes matchs, dates et résultats.
Brier multiclasses (somme des 3 erreurs quadratiques), log loss naturel,
ECE moyenne des 3 classes (10 bins fixes), calibration par classe, effectifs.
IC 95% de métriques et des différences appariées face à P0, par blocs
hebdomadaires ISO stratifiés par saison, 10000 tirages (seed 731,
même rééchantillonnage pour tous les modèles), quantiles empiriques.
Pour protéger contre les comparaisons multiples : 4 variantes × 2 ligues ×
2 métriques (Brier et log loss) = 16 tests, seuil unilatéral 0,05/16,
borne supérieure bootstrap au quantile 0,996875. Une variante est crédible
uniquement si les 4 bornes supérieures ajustées sont strictement négatives.
De plus, son ECE moyenne ne doit pas augmenter de plus de 0,01 en valeur
absolue par ligue par rapport à P0.
Parmi les variantes admissibles, retenir une seule variante avec moyenne
du log loss PL et FL1 minimale, pondération égale, ordre P1,M25,M50,M75
pour les égalités. Si aucune variante admissible, conserver P0.
Ce tour réutilise la validation et peut surajuster celle-ci ; pas de preuve
indépendante, bootstrap approximatif et dépendances inter-semaines possibles.
Tous les résultats (bons ou mauvais) sont conservés dans un rapport privé.

## Proposition de critères pour l'examen final (non implémenté)

Après accord distinct du propriétaire, figer version, modèle, réglages,
registre, exclusions et empreintes de données. Saison 2025/26 football-data.org,
une seule exécution avec résultats antérieurs seuls (journée par journée).
380 matchs éligibles PL ; 305 FL1 après exclusion Nantes–Toulouse, sous réserve
d'un audit de couverture complet et des identités confirmées. Minimum 250
matchs évalués par ligue et 100% des matchs éligibles. Aucune cote inventée.
Pour autoriser analyses par ligue : log loss ET Brier strictement meilleurs
que fréquences moyennes pré-match, borne supérieure IC95% apparié de chaque
écart strictement négative, ECE par classe <= 0,07 (10 bins fixes, effectifs
et calibration détaillés). En cas d'échec ou de données incomplètes, pas
d'analyses pour la ligue. Aucun réglage sur le final. Aucune conclusion
d'avantage aux cotes sans données bookmaker réelles autorisées et testées.
Ce texte ne constitue ni autorisation ni commande d'examen final.
