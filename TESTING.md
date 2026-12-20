# Tests

```powershell
.venv/Scripts/python -m pytest -q
$env:JAVA_HOME = (Get-ChildItem data/local/tools/java -Directory | Select-Object -First 1).FullName
$env:TEST_SPARK = '1'
.venv/Scripts/python -m pytest -q tests/test_spark_quality.py
```

La suite isole la base de chaque test. Elle couvre l’authentification, les rôles, l’acceptation et le rejet, le rejeu idempotent, les stocks, la séparation chronologique des cibles, la connexion et les cinq pages Streamlit. Le test Data vérifie le nettoyage Spark et les contrôles Great Expectations sur un lot contenant un doublon et une vente négative.

## Vérifications

- Les onze tests sont passés ensemble, dont le test Spark et Great Expectations sous Java 17. Un premier chargement de bibliothèques natives Python a échoué sous le contrôle d’applications Windows. Les relances avec les dépendances installées ont passé.
- PostgreSQL 16.16 portable a traité 3 600 lignes historiques générées et trois événements de rejeu. SQL a confirmé `wal_level=logical` et 27 unités de rejeu pour cet essai. Le serveur temporaire de test a été arrêté.
- FastAPI et Streamlit ont répondu sur localhost. Le test HTTP a validé la connexion et les deux horizons de prévision. Un test Streamlit a contrôlé l’affichage des métriques via l’API en cours d’exécution.
- Compose a accepté la configuration avec tous les profils. Le démarrage Docker, la chaîne Kafka et Debezium, ainsi que les dashboards d’orchestration et BI restent à valider à l’exécution. Les tests d’écriture Delta et de sauvegarde du modèle ont échoué sur Windows en raison de l’absence de composants Hadoop natifs.

## Mesures sur l’historique généré

| Horizon | Modèle | MAE | RMSE | WAPE |
| --- | --- | ---: | ---: | ---: |
| 7 jours | Random Forest | 2,06 | 2,52 | 20,67 % |
| 7 jours | Référence | 2,81 | 3,56 | 28,26 % |
| 14 jours | Random Forest | 2,04 | 2,50 | 20,76 % |
| 14 jours | Référence | 2,82 | 3,59 | 28,75 % |

Ces mesures proviennent des deux fenêtres de test par horizon sur la démonstration. Les scores Favorita sont à calculer une fois les fichiers Kaggle disponibles.

## Vérifier le cube et les stocks

Après le DAG, en l’absence de ventes en cours, exécuter depuis la racine du projet automobile la commande suivante.

```powershell
docker compose -f docker-compose.yml -f compose.auto.yml -f compose.pieces.yml --profile spark run --rm -T -v ./scripts/check_gold.py:/workspace/check_gold.py:ro spark python check_gold.py
```

Le contrôle compare les stocks, statuts, quantités recommandées, totaux historique et simulé, niveaux du cube et pseudonymes des décisions avec PostgreSQL.


## Essai de volume du 17 décembre 2026

Le module stockvision.benchmark génère 125 000 000 de lignes synthétiques à clé unique, soit 100 magasins, 1 000 références et 1 250 jours. Il écrit Bronze, relit et filtre les ventes, écrit Silver, puis agrège par magasin et produit dans Gold. Les trois tables Delta temporaires sont supprimées à la fin du test pour préserver les volumes applicatifs.

```powershell
docker compose -f docker-compose.yml -f compose.auto.yml --profile spark run --rm -T --no-deps spark python -m stockvision.benchmark
```

Spark 3.5.5 en local[2] a mesuré 69,30 secondes après initialisation de la session, dont 27,00 pour Bronze et 28,65 pour Silver. La relecture Gold confirme 100 000 couples de 1 250 observations chacun, 1 187 500 000 unités, 11 363 637 lignes promotionnelles et une somme des identifiants de 7 812 499 937 500 000. Un seul essai, sur données régulières et compressibles. Ce test ne mesure ni le chargement des CSV réels, ni la déduplication, Great Expectations, PostgreSQL, Kafka ou l’entraînement.


## Contrôles complémentaires

Exécuter `python -m pytest -q -rs` sur une base isolée. Les tests de confidentialité et de publication transactionnelle utilisent SQLite temporaire. Avec Java 17 et les dépendances data, définir TEST_SPARK=1 pour tester Silver et les agrégats Gold. Sous Linux, avec accès aux JAR Delta ou DELTA_JARS renseigné, ajouter TEST_DELTA=1 pour vérifier la reprise d'un micro-lot et les écritures Bronze et Gold. Lancer le DAG dans Airflow puis contrôler les sept tâches et les logs des étapes reconcile_gold et validate_predictions.
