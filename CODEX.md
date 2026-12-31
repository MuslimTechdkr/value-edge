# Consigne pour Codex — contrôle de l'étape 2

Travaille uniquement dans MuslimTechdkr/value-edge, dépôt de code public. Le nouveau dépôt MuslimTechdkr/value-edge-data est dédié aux données privées ; ne pas modifier manuellement ses contenus ni sa visibilité. Ne touche pas à AYNLY ou à d'autres dépôts. Budget 0 FCFA, iPhone uniquement. Ne change ni la facturation, ni la visibilité, ni les permissions existantes. Pas d'archive ZIP.

Les données réelles sont lues et enregistrées uniquement par l'API du dépôt privé. Aucun fichier local, artefact de données, cache partagé, sortie de rencontres ou donnée personnelle dans les logs publics. Aucun jeton dans Git ou dans les PR. VALUE_EDGE_DATA_TOKEN et FOOTBALL_DATA_API_KEY sont des secrets d'environnement GitHub collecte-privee réservé à la branche main. L'environnement doit être configuré avant toute collecte. La variable de dépôt VALUE_EDGE_COLLECTION_ENABLED doit être true uniquement après validation. Les tests et la collecte sont deux workflows distincts. Les tests ne reçoivent aucun secret, n'ont aucun environnement et exécutent des contrôles isolés. Ne pas lancer une collecte sans accord.

Vérifie la fréquence (six essais par heure, un relevé réel par heure environ), cache de 50 minutes, maximum huit appels par minute et 23 tentatives par lot. Vérifie les dix championnats, le filtrage des sept jours, les dates Dakar, la provenance, le traitement de données manquantes, la conservation des archives, les erreurs d'accès, de quota et de format. Pas de match turc sans confirmation manuelle valide dans le dépôt privé. Pas de nouvelles analyses avant validation historique. Les lots partiels restent signalés en rouge. Les statuts publics ne contiennent aucun match. Les tests ne requièrent aucune donnée de production. La validation en mémoire du lot réel est effectuée dans le script avant écriture.

Pour le futur déploiement privé Streamlit : un jeton indépendant VALUE_EDGE_READ_TOKEN en lecture seule du dépôt de données, stocké exclusivement dans les secrets serveur Streamlit. Aucun jeton d'écriture ni clé football-data.org dans Streamlit. Voir README.md.

Crée une branche et une PR ; ne fusionne pas, ne fais pas de push forcé ni de modification de visibilité. Rapporte les tests réellement exécutés. Arrête-toi avant l'étape 3, les notes d'absence, Telegram et le déploiement. Le seuil 70/100 devra être justifié par les tests. Les notes d'absence devront être durables hors du disque Streamlit. Révision après 500 nouveaux matchs au total et suivi séparé par championnat.

## Autorisation limitée au lot 3A

Voir [HISTORY_3A.md](HISTORY_3A.md). Aucun modèle, examen final, score de confiance, pronostic ni combiné avant validation explicite.

## Analyses en service (31/12/2026)

L'examen final 2025/26 est passé et réussi (PL et FL1). `model3b.py` et `final_exam.py` sont figés : ne pas les modifier. `predict.py` et `performance.py` : voir la section Analyses de README.md. Combinés : voir `combos.py`, ajoutés à la demande du propriétaire avec leur chance réelle et leur bilan. Aucune note de confiance, aucun conseil de mise.
