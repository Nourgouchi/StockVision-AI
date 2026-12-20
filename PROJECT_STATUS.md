# StockVision · Pièces automobiles en français · 17 décembre 2026

Version active stockvision-pieces, port 8503. Le catalogue de 55 pièces et les 7 532 unités facturées sont décrits dans README.md. Les trois comptes ont été vérifiés. Les 21 tests Python sont passés. Superset affiche 57 groupes atelier-famille.

Le modèle produit 2 289 projections historiques. WAPE à 7 jours de 140,55 % contre 147,06 % pour la référence. À 14 jours, 161,19 % contre 151,23 %. Les erreurs sont élevées. Ces résultats ne valident pas un usage opérationnel.

## Archives · versions précédentes arrêtées

# StockVision · version de référence Olist du 17 décembre 2026

Le projet Compose précédent était stockvision-olist. Le domaine automobile remplace Favorita. Voir README.md pour la provenance, les hypothèses et le démarrage. L’ancien projet stockvision-auto est arrêté avec ses volumes conservés.

- PostgreSQL conserve les 4 140 unités livrées dans olist_daily. L’échantillon analytique couvre 37 couples vendeur-produit, 20 vendeurs, 1 026 unités et 14 216 observations journalières après ajout des jours sans vente. Il ne contient aucun nom réel d’accessoire.
- Les 20 tests passent. Vérification des cinq pages avec l’API Docker, import du tableau Superset, exécution réussie de stockvision_batch en mode test, et rejeu d’une vente de caisse simulée via Debezium, Kafka et Spark. Les données historiques restent distinctes du rejeu.
- 777 projections quotidiennes historiques à partir du 29 août 2018. Pour les deux fenêtres de test à 7 jours, WAPE Random Forest de 241,93 % et référence de 233,33 %. À 14 jours, 183,39 % et 190,32 %. La demande intermittente limite la qualité des prévisions. Les quantités de réapprovisionnement sont démonstratives.
- Le test Spark et Delta de 125 millions de lignes est synthétique. Voir TESTING.md pour son périmètre. Il ne valide pas l’apprentissage ou le flux temps réel à ce volume.

## Accès à la démonstration

Les trois comptes admin, gestionnaire et analyste sont actifs sur PostgreSQL. Les trois connexions et les permissions de consultation et de décision ont été vérifiées sur l’API Docker. Les tests de modification et suspension utilisent une base isolée. Le menu Utilisateurs est réservé aux administrateurs. Voir README.md pour le fonctionnement des comptes.

## Archives des validations sur données simulées

# StockVision Automobile · validation du 16 décembre 2026

La version de référence pour la démonstration est le projet Docker stockvision-auto. Voir README.md pour le démarrage et les profils. Les résultats ci-dessous correspondent à la base PostgreSQL automobile.

- 14 tests Python réussis, dont le contrôle Spark et Great Expectations.
- 26 280 observations historiques simulées, deux ventes de test et 11 unités déduites. La première vente est passée directement par SQL, la deuxième par PostgreSQL, Debezium, Kafka et Spark. Rapprochement de 26 282 agrégats journaliers Delta et SQL vérifié.
- 756 prévisions futures, 14 alertes. Le WAPE à 7 jours est de 38,64 % contre 50,30 % pour la référence. À 14 jours, les résultats sont de 38,43 % et 48,50 %. Ils portent sur des données synthétiques.
- Modèles Spark sauvegardés puis rechargés sous Linux. Suivi MLflow, contrôle de la connexion Grafana et requête Superset sur les 15 groupes magasin-famille validés.
- Le DAG stockvision_batch a réussi en mode test. Le déclenchement reste manuel. Airflow orchestre ingestion, apprentissage et export des décisions.
- La démo ne contient aucune donnée commerciale réelle. Le chargeur CSV vise le catalogue existant. Aucun test de charge à l’échelle Favorita ni audit de production n’a été effectué.

Vérifications locales disponibles dans scripts/check_auto.py, scripts/reconcile_auto.py et scripts/setup_superset.py. Les journaux sont dans data/local/logs et ne doivent pas être partagés.


## Mise à jour du 17 décembre 2026

- Le DAG stockvision_batch a réussi en mode test après les changements. Les 16 tests ont réussi, dont les contrôles Spark de fraîcheur, le calcul des erreurs par période et la pseudonymisation sur un exemple fictif.
- L’API fournit 40 lignes de comparaison et Streamlit expose un filtre par famille. Les 756 prévisions et 14 alertes sont disponibles.
- Les huit niveaux du cube ont été détectés. Le total général correspond aux 113 606 unités historiques et 11 unités simulées de PostgreSQL. Les stocks des 36 couples magasin-produit concordent avec les données SQL.
- Aucune décision réelle dans cette base au moment de la vérification. Les données de démonstration restent synthétiques. Le DAG est manuel.
## Archives de la première démonstration Windows

Les constats ci-dessous décrivent la version initiale avant le déploiement automobile.



La démonstration Windows utilise 3 600 ventes générées, 3 magasins, 8 produits et 150 jours d’historique. Quatre ventes de caisse ont été rejouées sur la base locale. La provenance est affichée sur le dashboard. Les résultats ML sur cet historique sont calculés et suivis dans MLflow.

| Phase | Fichiers principaux | Vérification et état |
| --- | --- | --- |
| 1 · Initialisation | `requirements*.txt`, `.env.example`, `INSTALLATION.md` | Python 3.12, environnement virtuel, dépendances et Java 17 portable disponibles. Environ 16 Go de RAM. Git absent du PATH. |
| 2 · Ingestion | `dataset.py`, `pipeline.py`, `spark_jobs.py`, `001_sales.sql` | Déduplication et rejeu local vérifiés sur SQLite et PostgreSQL 16.16. Le serveur PostgreSQL de test a répondu avec `wal_level=logical`. Nettoyage Spark 3.5.5 et règles Great Expectations vérifiés nativement. Les CSV Favorita manquent. L’écriture Delta échoue nativement faute de composants Hadoop Windows. |
| 3 · ML | `ml.py`, `MACHINE_LEARNING.md` | Entraînement CPU, test chronologique, baseline et publication de 1 512 lignes de prévisions et d’évaluation vérifiés. MLflow contient les mesures. La sauvegarde Spark standard réclame Hadoop Windows ou le profil Spark Linux. |
| 4 · Stocks | `business.py`, `pipeline.py`, `DATABASE.md` | Déduction atomique, rejeu idempotent, couverture, alertes, décision unique et historique vérifiés sur le parcours local. Export des décisions prévu dans Gold sur Delta. |
| 5 · API | `api.py`, `security.py`, `db.py`, `API.md` | FastAPI répond sur localhost. Authentification, trois rôles, recommandations et audit couverts par les tests. |
| 6 · Interface | `streamlit_app.py`, `ui.py`, `.streamlit/config.toml` | Connexion et cinq pages testées. Les prévisions et l’historique de démonstration proviennent de l’API. |
| 7 · BI et orchestration | `orchestration/`, `infra/grafana/`, `infra/superset/` | DAG et configurations préparés. Archive Superset générée et JSON Grafana analysé. Exécution Airflow, import Superset et rendu Grafana à valider dans l’environnement cible. |
| 8 · Intégration | `tests/`, `scripts/start-windows.ps1`, `TESTING.md` | Script Windows et parcours natif vérifiés. Consulter le détail des tests dans [TESTING.md](TESTING.md). |
| 9 · Déploiement | `docker-compose.yml`, `infra/*/Dockerfile`, `scripts/register_cdc.py` | Validation statique Compose avec tous les profils réussie. Docker est indisponible et le démarrage de la pile Linux reste à valider. |

## Écarts avec la fiche de proposition

- La démonstration Windows sert les données via SQLite et un rejeu local. Le mode PostgreSQL a été testé avec une instance portable isolée. La chaîne Kafka, Debezium, Structured Streaming et Delta est fournie pour exécution dans l’environnement cible.
- Le batch Spark publie les lignes Silver validées vers SQL et alimente ainsi l’entraînement. Le mode de démonstration Windows peut toujours publier directement dans SQL. Le parcours intégré reste à vérifier avec Delta.
- La sauvegarde et le rechargement Spark sont implémentés. Le mode Windows utilisé pour produire les scores évalue les modèles en mémoire et conserve les prévisions et les métriques.
- Le dashboard expose le taux simulé de ruptures évitées. Le calcul compare l’épuisement projeté sans commande à une livraison supposée à la fin du délai fournisseur. Une mesure observée nécessite des données de réception réelles. Les règles de conservation SQL et Delta sont documentées pour application manuelle.
- Les CSV Favorita téléchargés après acceptation des règles Kaggle sont nécessaires pour produire les résultats définitifs sur les données du sujet.

