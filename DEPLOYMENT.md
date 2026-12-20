# Déploiement Docker Compose

La configuration finale utilise des profils pour rester adaptée à une machine de 16 Go. Exécuter la pile web, Spark ou les outils de BI selon le scénario de démonstration. Docker Desktop et WSL doivent déjà être fonctionnels pour cette partie.

## Application et traitements

Copier `.env.example` en `.env` si ce fichier manque. Définir `APP_SECRET` et `ADMIN_PASSWORD`. Harmoniser `DOCKER_DATABASE_URL` avec les paramètres `POSTGRES_*` si ces derniers ont été modifiés. Pour les mots de passe contenant des caractères réservés dans une URL, encoder ces caractères dans l’URL SQLAlchemy.

```powershell
docker compose --profile '*' config -q
docker compose up -d --build --wait
docker compose --profile spark run --rm spark python -m stockvision.spark_jobs batch
docker compose --profile spark run --rm spark python -m stockvision.ml --output /artifacts/models
```

Pour Favorita, utiliser `batch --directory data/raw` dans la commande Spark avec une nouvelle instance de données. Les dossiers de modèles et lakehouse persistants sont montés sous `/artifacts` et `/lakehouse`. Les dépendances JVM supplémentaires se téléchargent depuis Maven au démarrage des jobs selon leur configuration.

## CDC

```powershell
docker compose --profile stream up -d --wait
docker compose exec -T api python scripts/register_cdc.py
Invoke-RestMethod http://127.0.0.1:8083/connectors/stockvision-sales/status
docker compose --profile spark run --rm spark python -m stockvision.spark_jobs stream --brokers kafka:9092
```

Dans un autre terminal, envoyer des ventes au journal de caisse PostgreSQL.

```powershell
docker compose exec -T api python -m stockvision.pipeline replay --destination cdc --count 15
```

Comparer les ventes reçues sur la page Monitoring et les quantités en stock. Vérifier que le redémarrage du consommateur, avec le même checkpoint, ne déduit pas deux fois les mêmes ventes. Le simulateur est prévu pour un seul processus de rejeu à la fois.

## Orchestration et BI

Définir `GRAFANA_ADMIN_PASSWORD`, `SUPERSET_SECRET_KEY` et `SUPERSET_ADMIN_PASSWORD` avant de démarrer le profil BI. À l’exécution, vérifier chaque lien en local.

| Profil | Service | Port |
| --- | --- | --- |
| automation | Airflow et DAG manuel `stockvision_batch` | 8080 |
| bi | MLflow | 5000 |
| bi | Grafana et dashboard provisionné | 3000 |
| bi | Superset | 8088 |

```powershell
docker compose --profile automation up -d --build
docker compose logs airflow
docker compose --profile bi up -d --build
python infra/superset/dashboard.py artifacts/stockvision-superset.zip
```

Le mot de passe Airflow est généré par `airflow standalone`. Le DAG charge la démonstration par défaut. Définir `FAVORITA_DIRECTORY=/workspace/data/raw` pour le lot Favorita. Importer le ZIP dans Superset depuis la page Dashboards, renseigner le mot de passe PostgreSQL et vérifier la connexion. Si le compte ou la base diffère des valeurs de démonstration, modifier les champs de connexion dans Superset. Grafana lit directement les tables SQL et MLflow lit le catalogue SQLite partagé.

Utiliser `docker compose --profile '*' down` pour arrêter les services en conservant les volumes. Éviter de lancer simultanément le DAG et un batch Spark sur le même lakehouse. Les plafonds Compose des services sont indicatifs et excluent la mémoire du moteur. La configuration est réservée à la démonstration locale.
