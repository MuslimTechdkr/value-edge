# Lot 3A — archives et contrôle (aucun modèle)

Périmètre : Premier League et Ligue 1 uniquement. Le calendrier existant reste inchangé.
Les résultats proviennent d'OpenFootball (CC0), à une révision Git précise.
Source : https://github.com/openfootball/football.json
Conditions : https://www.football-data.co.uk/contact.php
Football-data.co.uk décrit une restriction sur les projets d'entraînement IA ; son
application à un modèle statistique personnel reste ambiguë. Aucun CSV ni cote de
cette source n'est importé sans clarification écrite. Aucun xG ni cote inventé.

## Séparation chronologique
- 2018/19 à 2022/23 : apprentissage futur.
- 2023/24 et 2024/25 : validation chronologique, choix d'un seul modèle.
- 2025/26 : examen final intact. Aucune mesure de performance dans 3A.
- 2026/27 : saison actuelle, jamais utilisée pour choisir le modèle ou l'examen.
  Les résultats datés du jour ou d'un jour futur sont exclus du contrôle.
  Le calendrier football-data.org reste la source des matchs actuels.

Une saison incomplète ou invalide bloque la suite. Le rapport privé compare
2019/20, 2020/21 et 2021/22 à 2018/19 (réussite à domicile, buts et interruptions).
La Ligue 1 2019/20 a été interrompue : 279 rencontres jouées sont attendues.
Ces écarts sont descriptifs, pas une preuve causale. L'effet sur les scores
prédictifs devra être testé sur la validation uniquement.

Les noms sont rapprochés par identité littérale dans le calendrier en cours ;
cela ne constitue jamais une confirmation. Une confirmation manuelle documentée
peut être enregistrée dans le tableau JSON privé history/team_aliases.json :
league, source_name, fd_id (fd: suivi de l'identifiant numérique), fd_name,
source_evidence (lien OpenFootball), fd_evidence (URL de l'équipe API),
checked_on (AAAA-MM-JJ), confirmed (booléen). Les preuves doivent être contrôlées
par une personne ; le programme ne valide que la cohérence du format et du
calendrier. Les équipes historiques absentes du calendrier restent à résoudre.
Aucun rapprochement approximatif.

## Contrôles futurs (hors 3A)
Comparer Elo, Dixon-Coles et éventuellement leur mélange sur validation seulement.
Choisir un seul modèle avant l'examen final, figer paramètres, données, règles et
version du code. Un seul examen final, sans retoucher les réglages, y compris
en cas d'échec. Brier, log loss, calibration, effectif et incertitude par ligue.
Publier les analyses uniquement si le modèle bat les fréquences moyennes
chronologiques de la ligue sur l'examen final. Les combinés restent bloqués
sans preuve crédible de supériorité aux cotes réelles (y compris marge et
rendement net), données autorisées et évaluation hors échantillon.
Aucune note sur 100 avant preuve de son utilité. Toutes les erreurs sont conservées.

## Exécution iPhone après approbation et fusion par le propriétaire
1. Dans value-edge, ouvrir Actions puis « Value Edge - Archives privées 3A ».
2. Toucher « Run workflow », choisir main, puis « Run workflow ».
3. Ouvrir le dépôt privé value-edge-data > history > lot3a-audit.json.
   Un statut rouge est attendu si des archives sont incomplètes. Ne pas lancer
   d'examen final. Les seuls fichiers publics sont le code, les tests synthétiques,
   et cette méthode ; les journaux ne contiennent pas de données sportives.
   Ne jamais envoyer les fichiers ou le jeton dans une discussion.

Le job est manuel, limité à main et à l'environnement collecte-privee ; aucun
secret pour les contrôles de PR. Aucun changement au calendrier toutes les 2 h.
Les archives originales (enveloppe JSON avec empreintes) et le rapport restent
dans value-edge-data. Aucun artefact Actions ni cache public de données.
