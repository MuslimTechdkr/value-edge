# Value Edge

Calendrier de football privé en français, pour iPhone. Projet de MuslimTechdkr. Heure de Dakar. Cette version ne calcule aucune probabilité et ne recommande aucun pari.

## Utilisation depuis Safari

1. Ouvrir [Tests et calendrier](https://github.com/MuslimTechdkr/value-edge/actions/workflows/calendar.yml) puis toucher **Run workflow**.
2. Conserver **main**. Laisser la case **Vérifier la clé et actualiser les matchs** cochée pour le test réel. La décocher pour tester les écrans sans appel API. Confirmer par **Run workflow**.
3. Ouvrir l’exécution et lire **Summary**. Le tableau indique la couverture par championnat. Une collecte exploitable produit le fichier privé `data/latest.json`. L’ancien fichier est conservé en cas d’échec d’authentification. Seules les données du jour de Dakar peuvent s’afficher.
4. En cas de 401 ou 403, vérifier le secret de dépôt `FOOTBALL_DATA_API_KEY` dans **Settings → Secrets and variables → Actions**. Ne jamais copier la clé dans le code, une capture, un formulaire de lancement ou une discussion. En cas de 429, attendre la réouverture des quotas.

La tâche est manuelle, sans calendrier automatique. Le déploiement de l’application privée est réservé à l’étape 4, après validation. Utiliser Python 3.12, app.py et requirements.txt. Aucune clé n’est nécessaire à Streamlit.

## Contenu

- `collect.py` interroge le catalogue, les matchs et le classement de la saison courante sous le forfait gratuit. Le client limite le rythme à un appel toutes les huit secondes et 23 appels par lot. Aucun suivi de redirection avec les identifiants. Seule la fenêtre de sept jours, ses métadonnées et les classements utiles sont conservés. La liste des appels est fermée. Le site lit le dernier fichier sans appeler le fournisseur.
- `leagues.csv` contient les dix codes de compétition et les codes des archives par pays. Les codes stables d’équipe de football-data.org sont préfixés par fd:. Le rapprochement complet avec les archives des clubs exige leurs libellés réels. Ne pas fusionner les noms proches sans vérification.
- `app.py` contient les onglets Matchs, Ligues et Méthode. Une fiche indique l’horaire, le statut au relevé, le résultat final éventuel, le classement au relevé et les heures de collecte. Les classements du jour ne sont jamais des données historiques d’avant-match.
- La Süper Lig n’est pas comprise dans le forfait gratuit. Le calendrier affiche « calendrier non disponible » sauf confirmation explicite dans le fichier facultatif `data/turkey_confirmed.json`. Il s’agit d’une liste de lignes vérifiées sur le site de la Fédération turque. Chaque ligne exige confirmed égal au booléen vrai, source HTTPS sur tff.org avec chemin précis, checked et kickoff en ISO 8601 avec fuseau, event_id, home, away, home_id et away_id sous forme de chaînes. Le relevé doit dater de moins de 24 heures lors de la collecte. Aucun fichier d’exemple ou horaire supposé. Sans confirmation, aucun match turc.
- `tests/test_calendar.py` vérifie les filtres, les données manquantes, les dates, la confidentialité de l’interface et le fichier reçu. Le contrôle du lot est ignoré avant la toute première collecte.
- `.github/workflows/calendar.yml` exécute les tests avant et après collecte. Un lot partiel est signalé par un échec explicite même si les ligues disponibles ont été enregistrées. Aucun déploiement.

## Sources

Football data provided by the Football-Data.org API

[Offre](https://www.football-data.org/pricing) · [Conditions](https://www.football-data.org/client/register) · [Fédération turque](https://www.tff.org/)

Les résultats et horaires peuvent être retardés. Usage personnel, sans logos ni redistribution des fichiers. À la résiliation du service, retirer les données couvertes. Les tests historiques, l’évaluation et la page Performance attendent l’étape 3. Voir [la consigne de vérification pour Codex](CODEX.md).

18+ · Les paris présentent un risque de perte. Aucun résultat n’est garanti.
