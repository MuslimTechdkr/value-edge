# Value Edge

Calendrier de football à usage personnel en français, pour iPhone. Heure de Dakar. Analyses 1/N/2 en Premier League et Ligue 1 uniquement, sans recommandation de pari. Le dépôt de code `MuslimTechdkr/value-edge` est public ; les données de production sont exclusivement dans `MuslimTechdkr/value-edge-data`, privé.

## Deux workflows indépendants

- [Tests sans secrets](https://github.com/MuslimTechdkr/value-edge/actions/workflows/tests.yml) : pull requests, push sur main et lancement manuel, aucun accès aux données réelles.
- [Collecte privée](https://github.com/MuslimTechdkr/value-edge/actions/workflows/calendar.yml) : six essais par heure, pour un relevé réel par heure environ, et lancement manuel sur main. Les résumés publics affichent seulement l'état de chaque championnat et les erreurs, sans nom, horaire, score, identifiant ni liste de matchs. Un lot partiel reste rouge. Les erreurs générales conservent l'ancien lot.

## Configuration depuis Safari sur iPhone

1. Créer le dépôt `MuslimTechdkr/value-edge-data` en **Private**, avec **Add README** pour initialiser main. Dans ses paramètres Actions, désactiver Actions. Ne jamais le rendre public.
2. Créer un [fine-grained personal access token](https://github.com/settings/personal-access-tokens/new), Resource owner MuslimTechdkr, Only select repositories → value-edge-data uniquement. Contents: Read and write ; Metadata: Read-only (automatique). Aucune autre permission. Choisir une expiration, par exemple 90 jours ; renouveler avant expiration. Ne jamais partager le jeton.
3. Dans value-edge : Settings → Environments → New environment, nom `collecte-privee`. Dans Deployment branches and tags, choisir Selected branches and tags et ajouter uniquement la règle de **branche** `main` (pas de règle de tag). Aucun secret dans les jobs de PR.
4. Dans cet environnement, **Add environment secret** : `VALUE_EDGE_DATA_TOKEN` et `FOOTBALL_DATA_API_KEY`. Saisir les valeurs directement sur GitHub. Ne jamais les écrire ailleurs. Une éventuelle ancienne copie de FOOTBALL_DATA_API_KEY au niveau du dépôt peut être supprimée après avoir configuré celle de l'environnement. Ne jamais enregistrer VALUE_EDGE_DATA_TOKEN en secret de dépôt ou d'organisation.
5. Après fusion de la PR de séparation et vérification des tests : Settings → Secrets and variables → Actions → Variables → New repository variable. Nom `VALUE_EDGE_COLLECTION_ENABLED`, valeur `true`. Garder cette variable absente ou à `false` jusqu'à validation. Réactiver ensuite **Collecte privée** uniquement. Le bouton **Run workflow** sur main permet une collecte manuelle.
6. Vérifier le résumé de collecte, puis ouvrir `data/latest.json` directement dans le dépôt privé, jamais dans value-edge. En cas d'erreur 401/403 vérifier accès et expiration ; 429, attendre ; en cas de conflit, ne pas écraser le fichier.

## Fonctionnement

- `private_store.py` communique uniquement avec l'API GitHub du dépôt privé dédié. Il vérifie la visibilité et la branche main avant lectures et écriture, refuse les redirections, ne journalise pas les réponses, et utilise le SHA précédent pour éviter un écrasement concurrent. Aucun fichier de données n'est créé dans le checkout, même temporairement. Aucun artefact ni cache GitHub Actions de données.
- `collect.py` lit le dernier lot en mémoire et interroge le catalogue, les matchs et classements de football-data.org. Huit secondes minimum entre les appels, 23 tentatives au plus par lot, 50 minutes de réutilisation. Les anciens relevés et leurs dates sont conservés en cas de panne partielle, aucun remplacement si échec général. Contrôle de structure avant écriture. La fenêtre de sept jours ne change pas.
- Les neuf championnats API restent PL, PD, SA, BL1, FL1, PPL, DED, ELC et BSA. Süper Lig : uniquement via `data/turkey_confirmed.json` dans le dépôt privé ; sinon « calendrier non disponible ». Les confirmations manuelles doivent dater de 24 h au plus, avec source HTTPS tff.org (chemin précis), confirmed booléen vrai, checked et kickoff ISO 8601 avec fuseau, event_id, home, away, home_id, away_id chaînes. Aucun horaire supposé.
- `app.py` présente les matchs, ligues et la méthode, sans clé football-data.org. Lors du déploiement privé Streamlit (étape 4), créer un jeton distinct limité à value-edge-data avec Contents **Read-only** et Metadata Read-only. Dans Streamlit Community Cloud, définir l'application comme privée, puis ajouter `VALUE_EDGE_READ_TOKEN` dans les secrets serveur (Advanced settings/Secrets ; clé TOML racine). Le serveur lit le JSON directement via l'API GitHub. Aucun jeton d'écriture dans Streamlit, aucun jeton dans le navigateur. Sans configuration, l'interface affiche l'indisponibilité. Ne pas déployer publiquement avec le jeton de lecture.
- Les tests utilisent des réponses contrôlées, sans accès réseau aux sources ni données privées. Les contrôles réels de structure sont aussi exécutés dans la collecte avant écriture, sans afficher le lot. 
- `leagues.csv` garde les codes de compétition, les codes historiques et les identifiants fd:. Les rapprochements avec les archives restent à vérifier à l'étape 3.

## Sources et restrictions

Football data provided by the Football-Data.org API

[Offre](https://www.football-data.org/pricing) · [Conditions](https://www.football-data.org/client/register) · [Fédération turque](https://www.tff.org/)

Résultats et horaires potentiellement retardés. Pas de redistribution publique, pas de logos. Retirer les données couvertes à la résiliation. 

18+ · Les paris présentent un risque de perte. Aucun résultat n'est garanti.

## Site

`app.py` (pages), `views.py` (blocs HTML), `journal.py` (noms courts), `style.css` et `.streamlit/config.toml` (design « Obsidian Quantum »), `static/` (police Inter, licence OFL). Cinq pages : Accueil, Matchs, Marchés, Bilan, Infos. Vert : issue la plus probable à 50 % ou plus, ou avis net. Bleu clair : favori sous 50 %. Badge « Validé » si l’examen est réussi, « Mesuré » si le modèle est seulement testé sur des matchs passés. Aucun logo : trois lettres par équipe. La comparaison avec le marché n'apparaît que si des cotes existent (hockey). La barre du bas laisse la place au bouton « Manage app » de Streamlit. Un changement de `.streamlit/config.toml` demande un redémarrage de l'application.

## Analyses

- `predict.py` s'exécute après chaque collecte. Il rejoue le modèle P0 figé (`model3b.py`, empreinte contrôlée) sur 2018/19 à aujourd'hui et enregistre les chances 1/N/2 des matchs des sept prochains jours dans le dépôt privé, fichier `history/predictions/2026-27.json`.
- Seules les ligues ayant réussi l'examen final 2025/26 sont analysées : Premier League et Ligue 1.
- Une analyse peut être mise à jour jusqu'à cinq minutes avant le coup d'envoi, avec les résultats des jours précédents. Ensuite elle est figée. Une analyse manquée n'est jamais ajoutée après coup. Un match reporté n'est pas compté.
- `performance.py` compare chaque analyse au résultat, réussites et échecs. Aucune comparaison avec les cotes, aucun conseil de mise.
- `combos.py` construit le combiné du jour et le cascadeur avec les favoris des modèles de football et de NHL (pas la NBA tant que son essai n'est pas réussi), les fige avant leur premier match et les compte dans le bilan. Ajoutés le 31/12/2026 à la demande du propriétaire.
- `nhl_live.py` enregistre les analyses NHL du jour (modèle figé `nhl_model.py`, [examen](EXAMEN_NHL.md)) toutes les trois heures entre 9 h et 23 h, avec les absents et la chance selon le bookmaker affichés à côté. Fichier privé `history/nhl/live-2026.json`. `sports.py` met en forme les pages Basket et Hockey.
- `nhl_extra.py` et `nhl_squad.py` : chance NHL corrigée avec les absents et les gardiens annoncés, [à l'essai](ESSAI_NHL_ABSENTS.md), à côté du modèle validé. Secret facultatif `PUCKAPI_KEY` (offre gratuite) ; sans lui, seuls les absents comptent.
- Championship : examen raté, mais analyses affichées « à l'essai » depuis le 1er janvier 2027, à la demande du propriétaire. À part, hors combinés et hors bilan principal. Sans heure confirmée, l'analyse est figée à 11 h.
- Süper Lig : examen réussi ([règles](EXAMEN_TURQUIE.md)). `turkey_live.py` relève résultats et prochains matchs chez football-data.co.uk, mardi et vendredi seulement (permission écrite du 1er janvier 2027, sans téléchargements lourds répétés). Fichier privé `history/uk/live-TSL.json`.
- Modèle en service : P1 (`odds_model.py`, [examen réussi](EXAMEN_COTES.md) le 1er janvier 2027). `uk_live.py` relève les saisons en cours mardi et vendredi, `odds_live.py` relie les clubs et calcule les matchs à venir. Si une donnée manque ou date de plus de 14 jours, P0 avec xG reprend pour ce championnat (`p1: false` dans le registre). P0 reste calculé à côté (`p0`).
- Le modèle est à ne pas modifier : tout changement exigerait un nouvel examen sur une saison jamais utilisée.

### Lot 3A (proposition)

Voir [HISTORY_3A.md](HISTORY_3A.md) : archives privées et contrôle de qualité, sans modèle.
