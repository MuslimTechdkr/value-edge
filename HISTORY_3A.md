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


## Correctif 3A — résultats actuels et identités

La collecte en cours réutilise le même payload de saison intégrale de
football-data.org, avant filtrage des sept prochains jours, pour PL et FL1.
Chaque fichier privé history/football-data.org/2026-27/{code}.json contient les
résultats FINISHED passés avec identifiants, horodatage, source et effectif du
calendrier. Les résultats antérieurs ne sont pas effacés si une nouvelle réponse
est incomplète ; un échec est signalé comme partiel. Aucun appel fournisseur en
plus. Les données de l'autre source ne sont pas copiées dans ces fichiers.
Plus de 14 jours depuis le dernier résultat connu (ou absence de résultat) :
alerte de fraîcheur conservatrice, y compris pendant une trêve. Aucun score
de confiance. Les nouvelles archives sont limitées à 2026/27.

Le contrôle manuel facultatif « Vérifier gratuitement 2025/26 (2 appels
maximum) » utilise /competitions/{code}/matches?season=2025, une fois par ligue,
sans relance automatique. L'accès n'est pas garanti par le forfait gratuit.
Le rapport privé history/football-data.org/2025-26/probe.json différencie
403, 401, 429, réponse incomplète et autres échecs. Les résultats éventuels
sont enregistrés séparément sous history/football-data.org/2025-26/{code}.json,
jamais fusionnés avec OpenFootball. Même une saison complète de la seconde
source ne valide pas la première ou l'examen final : rapprochement explicite
et contrôle des résultats en commun requis lors d'une étape autorisée.
Le job ne s'exécute qu'après fusion sur main, avec les secrets existants.

La table privée history/club_registry.json contient un identifiant interne
par groupe proposé : 32 PL, 31 FL1, dont 19 paires de noms exacts relevés
dans des saisons différentes. Les paires restent en attente de validation ;
un identifiant interne ne constitue pas une preuve d'identité. Les références
aux saisons sont enregistrées sous source_seasons. Aucun identifiant fournisseur
n'est confirmé par approximation. Les candidats sont distincts des confirmations.
La confirmation manuelle documentée dans team_aliases.json ne requiert plus
de présence dans le calendrier actuel : une équipe reléguée peut être confirmée
avec les preuves vérifiées par le propriétaire. Les équipes vues dans les
saisons football-data.org alimentent aussi les candidats. Le contrôle rejette
identifiants internes, noms, identifiants fournisseur en double et deux alias
du même club présents dans une même saison. Le lot 3B reste bloqué.
