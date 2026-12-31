# Value Edge

Calendrier de football en français, pour iPhone et à usage personnel. Le dépôt de code est public. Projet de MuslimTechdkr. Heure de Dakar. Cette version ne calcule aucune probabilité et ne recommande aucun pari.

## Données et dépôt public

Le workflow actuel écrit `data/latest.json` dans la branche principale et affiche des rencontres dans le résumé Actions : ces informations sont publiques. Les conditions de football-data.org ne donnent pas d’autorisation explicite pour redistribuer un fichier de données téléchargeable. Avant toute collecte réelle, obtenir cette autorisation ou déplacer les données et les résumés détaillés vers un stockage réellement privé ; ne pas déclencher manuellement la collecte entre-temps. La planification existante est inchangée par cette correction documentaire. Une application privée ne rend pas un dépôt GitHub public confidentiel.

## Utilisation depuis Safari

1. Ouvrir [Tests et calendrier](https://github.com/MuslimTechdkr/value-edge/actions/workflows/calendar.yml) puis toucher **Run workflow**.
2. Conserver **main**. Après clarification des droits de publication ou mise en place du stockage privé, laisser la case **Vérifier la clé et actualiser les matchs** cochée pour le test réel. La décocher pour tester les écrans sans appel API. Confirmer par **Run workflow**.
3. Ouvrir l’exécution et lire **Summary**. Le tableau indique la couverture par championnat. Une collecte exploitable produit le fichier `data/latest.json` (public s’il est enregistré dans ce dépôt). L’ancien fichier est conservé en cas d’échec d’authentification. Les archives restent visibles avec leur date. Une ligue indisponible ne compte pas comme une ligue sans match. Les cinq prochains horaires proviennent uniquement des lots à jour, sans report, ni horaire incertain.
4. En cas de 401 ou 403, vérifier le secret de dépôt `FOOTBALL_DATA_API_KEY` dans **Settings → Secrets and variables → Actions**. Ne jamais copier la clé dans le code, une capture, un formulaire de lancement ou une discussion. En cas de 429, attendre la réouverture des quotas.

Sur la branche principale, la tâche planifiée se lance toutes les 2 heures à Dakar (UTC), à la minute 07 des heures paires. GitHub peut en retarder le démarrage. Le bouton manuel reste disponible. Lors de la revue d’une pull request, les tests s’exécutent en lecture seule, sans secret fournisseur ni publication. La collecte planifiée utilise la version déjà fusionnée sur main, indépendamment des propositions de modification ouvertes. Le déploiement de l’application privée est réservé à l’étape 4, après validation. Utiliser Python 3.12, app.py et requirements.txt. Aucune clé n’est nécessaire à Streamlit.

## Contenu

- `collect.py` interroge le catalogue, les matchs et le classement de la saison courante sous le forfait gratuit. Le client espace les appels de huit secondes au minimum, y compris les reprises, avec 23 tentatives par lot. Deux exécutions de la branche principale ne tournent pas ensemble. Les relevés valides du jour sont réutilisés pendant moins de trente minutes. Un relevé antérieur à 6 h ne remplace pas celui du matin. Une indisponibilité partielle conserve les derniers horaires et classements avec leur date respective. Un échec général laisse le dernier fichier intact. Les confirmations turques expirées restent masquées. Le nombre de requêtes peut donc être nul sur une nouvelle exécution. La présence du secret est alors contrôlée, sans nouvelle authentification réseau. Aucun suivi de redirection avec les identifiants. Seule la fenêtre de sept jours, ses métadonnées et les classements utiles sont conservés. La liste des appels est fermée. Le site lit le dernier fichier sans appeler le fournisseur.
- `leagues.csv` contient les dix codes de compétition et les codes des archives par pays. Les codes stables d’équipe de football-data.org sont préfixés par fd:. Le rapprochement complet avec les archives des clubs exige leurs libellés réels. Ne pas fusionner les noms proches sans vérification.
- `app.py` contient les onglets Matchs, Ligues et Méthode. Une fiche indique l’horaire, le statut au relevé, le résultat final éventuel, le classement au relevé et les heures de collecte. Les classements du jour ne sont jamais des données historiques d’avant-match.
- La Süper Lig n’est pas comprise dans le forfait gratuit. Le calendrier affiche « calendrier non disponible » sauf confirmation explicite dans le fichier facultatif `data/turkey_confirmed.json`. Il s’agit d’une liste de lignes vérifiées sur le site de la Fédération turque. Chaque ligne exige confirmed égal au booléen vrai, source HTTPS sur tff.org avec chemin précis, checked et kickoff en ISO 8601 avec fuseau, event_id, home, away, home_id et away_id sous forme de chaînes. La confirmation doit dater de 24 heures au plus lors de la collecte et de l’affichage. Il s’agit d’une attestation manuelle, sans lecture automatisée du contenu du lien. Aucun fichier d’exemple ou horaire supposé. Sans confirmation, aucun match turc.
- `tests/test_calendar.py` vérifie les filtres, les données manquantes, les dates, la confidentialité de l’interface et le fichier reçu. Le contrôle du lot est ignoré avant la toute première collecte. Les tests de panne, déduplication et confidentialité sont dans `tests/test_controls.py`. Le seul cas sportif historique en mémoire vient de la documentation de football-data.org. Il n’est jamais publié.
- `.github/workflows/calendar.yml` exécute les tests avant et après collecte. Un lot partiel est signalé par un échec explicite même si les ligues disponibles ont été enregistrées. Aucun déploiement.

## Sources

Football data provided by the Football-Data.org API

[Offre](https://www.football-data.org/pricing) · [Conditions](https://www.football-data.org/client/register) · [Fédération turque](https://www.tff.org/)

Les résultats et horaires peuvent être retardés. Usage personnel, sans logos. La redistribution publique du fichier de données n’est pas explicitement autorisée par les conditions ; voir l’avertissement ci-dessus. À la résiliation du service, retirer les données couvertes. Les tests historiques, l’évaluation et la page Performance attendent l’étape 3. Voir [la consigne de vérification pour Codex](CODEX.md).

18+ · Les paris présentent un risque de perte. Aucun résultat n’est garanti.
