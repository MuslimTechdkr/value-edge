# Recherche NBA : d'autres modèles font-ils mieux que celui du site ?

2 janvier 2027. Branche de recherche, rien n'est branché sur le site. **Réponse : non.** Aucun essai ne fait mieux de façon prouvée. On garde `nba_model2.py`.

Ces matchs ont tous déjà été consultés : ce sont des données de développement, **pas un examen**.

## 1. Pourquoi les deux premiers examens ont échoué
Brier et perte logarithmique ont toujours été réussis. Seule la calibration a manqué. Les deux échecs concernent l'ancien modèle (`nba_model.py`).

| Saison | Ancien : pente | Ancien : ECE (limite) | Nouveau : pente | Nouveau : ECE (limite) |
|---|---|---|---|---|
| 2020-21 | 1,02 | 0,0445 (0,0434) raté | 0,91 | 0,0367 (0,0442) |
| 2021-22 | 1,07 | 0,0320 (0,0412) | 0,98 | 0,0248 (0,0414) |
| 2022-23 | 0,94 | 0,0281 (0,0410) | 0,87 | 0,0278 (0,0407) |
| 2023-24 | 1,14 | 0,0295 (0,0416) | 1,04 | 0,0229 (0,0415) |
| 2024-25 | 1,17 | 0,0258 (0,0413) | 1,07 | 0,0290 (0,0415) |
| 2025-26 | 1,17 | 0,0475 (0,0414) raté | 1,09 | 0,0353 (0,0415) |
| automne 2026 | 1,02 | 0,0539 (0,0658) | 1,03 | 0,0562 (0,0652) |

Une pente au-dessus de 1 veut dire : modèle trop timide. En dessous : trop sûr de lui. Le nouveau modèle a été réglé sur ces saisons : ses chiffres y sont flatteurs.

- **Défaut du modèle** : l'ancien était trop timide depuis 2023-24 (pente 1,14 à 1,17), pas trop sûr de lui. Le nouveau corrige une partie de ce défaut.
- **Limite statistique** : la condition de calibration refuse par construction environ 5 % des modèles parfaits à chaque examen. Sur 300 matchs, le hasard pèse lourd.
- **Saison inhabituelle** : à l'automne 2026, l'équipe à domicile ne gagne que 51,2 % des matchs, contre 54,7 à 58,1 % sur les quatre saisons testées avant. Aucun réglage passé ne pouvait le prévoir.
- **Fuite de données** : aucune trouvée. Chaque prévision n'utilise que les jours précédents et la dernière liste de blessés imprimée avant 14 h, heure de New York. Le premier examen, lui, comptait dans une partie les vrais absents : c'était dit dans ses règles.
- **Entraînement et site** : sur le dernier jour disponible, le calcul du site redonne exactement celui de l'examen (9 matchs sur 9). Une différence reste : le site lit la liste de blessés d'ESPN, l'examen la liste officielle.

## 2. Données
9 425 matchs, d'octobre 2019 à décembre 2026. Statistiques d'équipe complètes pour 9 360. Liste officielle disponible à l'heure choisie pour les deux équipes : 80 à 86 % des matchs selon la saison. Rien n'est inventé : sans liste récente, aucun absent n'est compté.
Les statistiques d'équipe sont la somme de celles des joueurs ; les pertes de balle collectives manquent. Les voyages sont calculés entre villes, sans les matchs joués sur terrain neutre.

## 3. Méthode
Chaque saison de 2022-23 à l'automne 2026 est prévue avec les seules saisons d'avant, depuis 2020-21 : 5 788 matchs, les mêmes pour tous. Les réglages sont choisis sur la dernière saison d'apprentissage. Intervalles à 95 % : 4 000 tirages appariés par semaine.
**Le modèle du site a un avantage ici**, car ses réglages ont été choisis en regardant ces saisons. Les autres sont jugés sur des saisons qu'ils n'ont pas vues.
En sens inverse, plus de vingt variantes sont comparées : la meilleure paraît toujours un peu trop bonne.

## 4. Comparaison
Brier compté sur les deux issues (diviser par deux pour la version courante). Un gain positif veut dire : mieux que le site.

| Modèle | Bons favoris | Brier | Perte log | ECE (limite) | MAE | RMSE | Gain sur le site, en millièmes [95 %] |
|---|---|---|---|---|---|---|---|
| Modèle du site | 3860 (66,7 %) | 0,4199 | 0,6069 | 0,0117 (0,0200) | 10,77 | 13,82 | +0,0 [+0,0 ; +0,0] |
| N0 fréquence domicile | 3202 (55,3 %) | 0,4946 | 0,6877 | 0,0008 (0,0122) | 12,34 | 15,50 | -80,8 [-92,4 ; -69,3] |
| N1 Elo | 3792 (65,5 %) | 0,4320 | 0,6207 | 0,0119 (0,0192) | 11,06 | 14,14 | -13,7 [-18,0 ; -9,2] |
| N2 logistique, tout | 3864 (66,8 %) | 0,4217 | 0,6086 | 0,0125 (0,0192) | – | – | -1,7 [-4,6 ; +1,3] |
| N3 Ridge + probit (sept variables) | 3819 (66,0 %) | 0,4284 | 0,6167 | 0,0114 (0,0200) | 10,98 | 14,05 | -9,7 [-13,6 ; -5,8] |
| N4 statistiques avancées | 3784 (65,4 %) | 0,4308 | 0,6195 | 0,0101 (0,0198) | 11,01 | 14,10 | -12,5 [-16,6 ; -8,2] |
| N4 bis stats + absents | 3843 (66,4 %) | 0,4248 | 0,6123 | 0,0138 (0,0201) | 10,87 | 13,92 | -5,3 [-8,3 ; -2,4] |
| Ridge, tout | 3836 (66,3 %) | 0,4220 | 0,6089 | 0,0117 (0,0198) | 10,83 | 13,87 | -2,0 [-4,7 ; +0,6] |
| Arbres, tout | 3822 (66,0 %) | 0,4264 | 0,6143 | 0,0159 (0,0199) | 10,90 | 13,97 | -7,4 [-11,0 ; -3,7] |
| N5 site + N2 logistique, tout | 3860 (66,7 %) | 0,4196 | 0,6064 | 0,0114 (0,0197) | – | – | +0,5 [-1,0 ; +2,0] |
| N5 site + Ridge, tout | 3865 (66,8 %) | 0,4200 | 0,6068 | 0,0113 (0,0200) | – | – | +0,1 [-1,3 ; +1,4] |
| N5 site + Arbres, tout | 3834 (66,2 %) | 0,4210 | 0,6081 | 0,0114 (0,0197) | – | – | -1,2 [-2,9 ; +0,6] |
| N5 les quatre | 3852 (66,6 %) | 0,4207 | 0,6075 | 0,0112 (0,0199) | – | – | -0,6 [-2,6 ; +1,4] |
| Site + elo | 3861 (66,7 %) | 0,4200 | 0,6071 | 0,0129 (0,0198) | 10,78 | 13,82 | -0,1 [-0,5 ; +0,2] |
| Site + forme | 3858 (66,7 %) | 0,4199 | 0,6070 | 0,0129 (0,0198) | 10,78 | 13,82 | -0,1 [-0,5 ; +0,3] |
| Site + repos | 3853 (66,6 %) | 0,4201 | 0,6071 | 0,0114 (0,0201) | 10,77 | 13,82 | -0,2 [-0,6 ; +0,2] |
| Site + voyage | 3862 (66,7 %) | 0,4199 | 0,6069 | 0,0124 (0,0197) | 10,77 | 13,82 | +0,0 [-0,3 ; +0,4] |
| Site + lieu | 3857 (66,6 %) | 0,4197 | 0,6067 | 0,0085 (0,0196) | 10,77 | 13,82 | +0,3 [-0,2 ; +0,7] |
| Site + stats | 3876 (67,0 %) | 0,4198 | 0,6068 | 0,0170 (0,0196) | 10,78 | 13,83 | +0,1 [-0,9 ; +1,3] |
| Site + absents | 3865 (66,8 %) | 0,4201 | 0,6072 | 0,0131 (0,0200) | 10,78 | 13,83 | -0,3 [-0,5 ; -0,0] |
| Site + arrivees | 3865 (66,8 %) | 0,4197 | 0,6067 | 0,0144 (0,0197) | 10,77 | 13,82 | +0,2 [-0,2 ; +0,6] |
| Site + pd5 | 3863 (66,7 %) | 0,4199 | 0,6069 | 0,0162 (0,0197) | 10,77 | 13,82 | +0,0 [-0,3 ; +0,4] |
| Site + pd10 | 3860 (66,7 %) | 0,4199 | 0,6069 | 0,0146 (0,0199) | 10,78 | 13,82 | -0,0 [-0,4 ; +0,4] |
| Site + pd20 | 3859 (66,7 %) | 0,4199 | 0,6070 | 0,0137 (0,0199) | 10,78 | 13,82 | -0,1 [-0,5 ; +0,3] |
| Site + tout | 3875 (66,9 %) | 0,4195 | 0,6063 | 0,0166 (0,0199) | 10,77 | 13,82 | +0,6 [-0,9 ; +2,1] |

### Par saison : perte logarithmique (bons favoris)
| Modèle | 2022-23 | 2023-24 | 2024-25 | 2025-26 | automne 2026 |
|---|---|---|---|---|---|
| Modèle du site | 0,6373 (853/1320) | 0,6036 (880/1319) | 0,5921 (891/1321) | 0,5874 (899/1322) | 0,6260 (337/506) |
| N0 fréquence domicile | 0,6823 (767/1320) | 0,6889 (722/1319) | 0,6893 (720/1321) | 0,6870 (734/1322) | 0,6964 (259/506) |
| N1 Elo | 0,6514 (836/1320) | 0,6135 (857/1319) | 0,6130 (866/1321) | 0,6021 (902/1322) | 0,6276 (331/506) |
| N2 logistique, tout | 0,6399 (847/1320) | 0,6037 (892/1319) | 0,5937 (894/1321) | 0,5911 (897/1322) | 0,6243 (334/506) |
| N3 Ridge + probit (sept variables) | 0,6487 (829/1320) | 0,6100 (873/1319) | 0,6065 (876/1321) | 0,5996 (908/1322) | 0,6212 (333/506) |
| N4 statistiques avancées | 0,6523 (808/1320) | 0,6143 (867/1319) | 0,6073 (882/1321) | 0,6006 (900/1322) | 0,6281 (327/506) |
| N4 bis stats + absents | 0,6489 (833/1320) | 0,6109 (876/1319) | 0,5933 (906/1321) | 0,5888 (897/1322) | 0,6312 (331/506) |
| Ridge, tout | 0,6452 (835/1320) | 0,6057 (879/1319) | 0,5911 (898/1321) | 0,5873 (893/1322) | 0,6256 (331/506) |
| Arbres, tout | 0,6535 (811/1320) | 0,6098 (890/1319) | 0,5952 (896/1321) | 0,5921 (894/1322) | 0,6318 (331/506) |
| N5 les quatre | 0,6410 (840/1320) | 0,6036 (889/1319) | 0,5911 (895/1321) | 0,5876 (896/1322) | 0,6255 (332/506) |
| Site + tout | 0,6373 (853/1320) | 0,6006 (891/1319) | 0,5928 (899/1321) | 0,5873 (897/1322) | 0,6253 (335/506) |

### Calibration : chance annoncée au favori → réalité
| Modèle | 50 à 60 % | 60 à 70 % | 70 à 80 % | 80 % et plus |
|---|---|---|---|---|
| Modèle du site | 55,1 → 55,2 | 64,8 → 64,2 | 74,6 → 76,9 | 85,3 → 84,3 |
| N1 Elo | 54,9 → 56,0 | 64,7 → 65,0 | 74,5 → 75,7 | 84,7 → 85,4 |
| N2 logistique, tout | 54,9 → 56,5 | 64,9 → 65,1 | 74,5 → 75,7 | 85,0 → 86,5 |
| N3 Ridge + probit (sept variables) | 54,9 → 56,2 | 64,8 → 65,1 | 74,5 → 76,6 | 84,9 → 85,8 |
| N4 statistiques avancées | 54,9 → 55,3 | 64,6 → 65,5 | 74,5 → 75,6 | 85,1 → 85,8 |
| Ridge, tout | 55,0 → 54,9 | 64,8 → 64,8 | 74,5 → 75,9 | 85,6 → 86,3 |
| Arbres, tout | 55,0 → 56,2 | 64,6 → 65,3 | 74,5 → 76,4 | 85,0 → 84,1 |

## 5. Ce qui sert vraiment
Chaque groupe est retiré du modèle « Ridge, tout ». Un effet négatif veut dire que le groupe était utile.

| Groupe retiré | Effet, en millièmes [95 %] |
|---|---|
| elo | -2,7 [-4,1 ; -1,3] |
| forme | +0,5 [-0,2 ; +1,2] |
| repos | -1,4 [-3,0 ; +0,2] |
| voyage | -0,3 [-0,6 ; -0,0] |
| lieu | -0,3 [-0,9 ; +0,4] |
| stats | +1,4 [+0,1 ; +2,7] |
| absents | -7,0 [-10,3 ; -3,6] |
| arrivees | -0,2 [-0,6 ; +0,1] |

Les absents sont de loin le plus utile, puis la note Elo. Les statistiques avancées n'apportent rien une fois la note d'équipe et les absents connus. Forme, voyages et arrivées de joueurs : effet nul ou minuscule.

## 6. Méthode de calibration
Sur « Ridge, tout », avec une saison réservée à la calibration :

| Méthode | Bons favoris | Perte log | ECE |
|---|---|---|---|
| probit | 3842 | 0,6099 | 0,0137 |
| platt | 3847 | 0,6102 | 0,0095 |
| isotone | 3852 | 0,6136 | 0,0152 |

Probit et Platt se valent. L'isotone est moins bonne.

## 7. Recommandation
Garder le modèle du site. Le meilleur mélange gagne moins d'un millième de perte logarithmique, et son intervalle contient zéro : ajouter de la complexité pour cela n'est pas justifié.
Pas de nouvel examen à demander pour ces essais.

## 8. Si une piste meilleure apparaît un jour
1. Gain prouvé sur ces données : intervalle entièrement au-dessus de zéro.
2. Code et règles publiés avec leur empreinte, avant tout match compté.
3. Prévisions silencieuses, datées et figées avant chaque match, à côté de celles du site.
4. Un seul verdict, sur un nombre de matchs fixé d'avance, avec les trois conditions habituelles inchangées et une comparaison appariée avec le modèle du site.

Le modèle du site suit déjà ce chemin : contrôle unique sur ses 300 premiers matchs en direct.

Données : SportsDataverse, CC BY 4.0. Rien ne prouve que le modèle fait mieux que les bookmakers.
