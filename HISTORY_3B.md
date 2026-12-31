# Lot 3B : validation chronologique privée, PL et FL1

## Sources et périmètre

- 2018/19–2024/25 : OpenFootball CC0, révision et empreintes du lot 3A.
- 2025/26 : football-data.org, source désignée pour l'examen final FUTUR.
- 2026/27 : football-data.org, source désignée pour les prédictions FUTURES.
- Le programme 3B refuse avant lecture toute saison hors 2018/19–2024/25,
  les fichiers football-data.org, le calendrier et les résultats futurs.
  Aucun accès 2025/26, aucun calcul de performance ou réglage sur ce millésime.
- Le registre privé de clubs sert aux noms exacts et aux alias déjà approuvés.
  Les candidats d'identité FD restent séparés, pas de rapprochement approximatif.
  Le futur usage des données FD exige la validation des identités non résolues.
- Aucun fichier de résultats, modèle appliqué au calendrier, cote, note de
  confiance ni combiné ne sont publiés.

## Exclusions proposées avant calcul

Règle : un match définitivement interrompu, non repris et entériné par
décision administrative n'est ni entraîné ni évalué comme match complet.
Pas d'ajout d'un score artificiel. Décisions officielles recherchées ; la
liste n'est pas une garantie d'exhaustivité.

- FL1, 16/03/2025 Montpellier HSC – AS Saint-Étienne : score du match
  interrompu définitivement entériné le 02/04/2025. Exclusion provisoire
  appliquée à la comparaison 3B (aucune mise à jour du modèle non plus).
  https://www.lfp.fr/article/commission-de-discipline-les-decisions-du-2-avril-2025
- FL1, 17/05/2026 FC Nantes – Toulouse FC : score entériné après interruption
  définitive, décision du 27/05/2026. Exclusion fixée pour le FUTUR examen,
  sans ajouter le résultat absent du fichier et sans lire la saison 2025/26.
  https://www.lfp.fr/article/commission-de-discipline-les-decisions-du-27-mai-2026
- Les matches entièrement rejoués sont conservés à la date du rejeu dans
  l'archive, pas à la date de l'interruption initiale :
  Nice–Marseille (27/10/2021, terrain neutre à signaler), Lyon–Marseille
  (01/02/2022), Montpellier–Clermont (29/11/2023),
  Bournemouth–Luton (13/03/2024).
  https://www.lfp.fr/article/commission-de-discipline-les-decisions-du-8-septembre
  https://www.lfp.fr/article/commission-de-discipline-les-decisions-du-8-decembre-2021
  https://www.lfp.fr/article/commission-de-discipline-les-decisions-du-25-octobre-2023
  https://www.premierleague.com/en/news/3885238
  Ces cas sont documentés pour validation du propriétaire ; un terrain neutre
  est une limite du modèle domicile/extérieur. Aucun score initial annulé.

## Protocole préfixé

2018/19–2022/23 : constitution des états en ligne et estimation de rho.
2023/24–2024/25 : comparaison sur les mêmes matchs. Tous les pronostics
techniques d'un jour utilisent seulement les résultats des jours précédents ;
les mises à jour interviennent une fois les prédictions du jour calculées.
Aucune performance calculée pour 2025/26. Aucun choix après l'examen final.

- Fréquences 1/N/2 : proportions cumulées antérieures avec un pseudo-compte par classe.
- Elo : 1500 au départ, K=20, bonus domicile 70, modèle Davidson pour le nul,
  paramètre de nul fondé sur les fréquences antérieures ; pas de classement futur.
- Poisson indépendant : taux domicile/extérieur issus des buts marqués et
  encaissés pondérés par récence (demi-vie 365 jours), rétrécissement de 8
  pseudo-matchs vers la moyenne de ligue ; taux bornés entre 0,15 et 5.
- Dixon-Coles : mêmes taux, correction des quatre petits scores ; estimation
  de rho par vraisemblance conditionnelle sur les taux pré-match des seules
  saisons d'apprentissage (grille -0,20 à +0,20). Ce n'est pas un ajustement
  conjoint maximal de tous les paramètres d'attaque/défense.
- Promus/retours après absence de la saison précédente : Elo 1450 et
  prior d'attaque 0,90 / défense 1,10, sans inventer de statistiques de division
  inférieure ; les anciens résultats du club sont réinitialisés, la nouvelle
  information corrige progressivement le prior. Elo des autres clubs régresse
  de 25 % vers 1500 au changement de saison. La première saison sert
  d'amorçage ; pas d'identification de promus 2018/19 sans saison antérieure.
- COVID : 2019/20 et 2020/21 signalées, FL1 2019/20 279 matchs effectivement
  joués (pas de simulation des 101 annulés). Sensibilité secondaire : retirer
  ces deux saisons de l'apprentissage et mesurer les mêmes validations ;
  2021/22 transition conservée. Aucun réglage sur l'examen final.
- Brier multiclasses = somme des trois erreurs quadratiques (0 à 2) ;
  log loss logarithme naturel, ECE moyenne des trois classes (10 intervalles
  fixes). Les tables détaillées de calibration (effectif, fréquence et
  probabilité) restent dans le rapport privé.
- IC 95 % bootstrap apparié par semaines ISO, stratifié par saison, 1500
  rééchantillonnages, seed 731. Intervalles des métriques et de leurs écarts
  aux fréquences. Approximation : corrélations entre semaines non entièrement
  capturées. Seuil provisoire de validation stricte : bornes supérieures
  des deux IC d'écart sous zéro ; pas un seuil 70/100.
- Choix d'un seul candidat commun aux deux ligues : minimum de la moyenne
  des log loss par ligue en validation parmi Elo, Poisson, Dixon-Coles
  (poids égal aux ligues). Il reste à figer le candidat avant tout examen ;
  comparer Brier, calibration et incertitude. Aucun affichage d'analyses.
- Cotes non disponibles : aucun avantage financier ni comparaison avec cotes.
  L'effet du niveau des adversaires n'est pas explicitement ajusté dans
  les taux de Poisson de cette version simple.

## Lancer après fusion par le propriétaire

Actions > Value Edge - Validation privée 3B > Run workflow > main > Run workflow.
Pas de secret sur les contrôles PR. Rapport agrégé écrit exclusivement dans
history/lot3b-validation.json dans le dépôt privé. Aucune prédiction individuelle
ni archive dans les journaux publics. Aucun forfait payé. Le lot 3B ne contient
pas de commande d'examen final.
