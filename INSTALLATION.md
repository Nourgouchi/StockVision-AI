# Installation Windows

Dans PowerShell, depuis la racine du projet.

```powershell
python -m venv .venv
.venv/Scripts/python -m pip install -r requirements.txt
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
.venv/Scripts/python -c "import secrets; print(secrets.token_urlsafe(48))"
```

Mettre le secret généré dans `APP_SECRET` et choisir un `ADMIN_PASSWORD` d’au moins 12 caractères. Le compte initial est `admin`. Modifier le mot de passe de la configuration après la création du compte ne modifie pas le compte déjà présent. Les autres rôles se créent depuis Swagger par un administrateur.

```powershell
.venv/Scripts/python -m stockvision.pipeline demo
powershell -ExecutionPolicy Bypass -File scripts/start-windows.ps1
```

Ouvrir Streamlit sur `http://127.0.0.1:8501` et Swagger sur `http://127.0.0.1:8000/docs`.

Pour Favorita, accepter les règles Kaggle et extraire `train.csv`, `items.csv`, `stores.csv` et `holidays_events.csv` dans `data/raw`. Utiliser une base séparée de la démonstration, par exemple `DATABASE_URL=sqlite:///data/local/favorita.db`.

```powershell
.venv/Scripts/python -m stockvision.pipeline favorita data/raw
```

Pour les traitements Spark, installer Java 17, renseigner `JAVA_HOME` et installer le groupe de dépendances Data. Le répertoire portable du workspace peut aussi être utilisé si présent. Une distribution Hadoop pour Windows compatible avec Hadoop embarqué par Spark peut être requise pour les écritures via le système de fichiers local. Renseigner `HADOOP_HOME` si cette distribution est disponible.

```powershell
.venv/Scripts/python -m pip install -r requirements-data.txt
$env:JAVA_HOME = (Get-ChildItem data/local/tools/java -Directory | Select-Object -First 1).FullName
.venv/Scripts/python -m stockvision.ml --evaluation-only
.venv/Scripts/python -m stockvision.pipeline replay --count 20 --interval 1
```

Pour la source Favorita, ajouter `--directory data/raw` au batch Spark et utiliser un `LAKEHOUSE_DIR` distinct. [Jeu de données Kaggle](https://www.kaggle.com/competitions/favorita-grocery-sales-forecasting/data).

Pour tester Structured Streaming sans Kafka, lancer `python -m stockvision.spark_jobs stream` dans un terminal et `python -m stockvision.pipeline replay --destination inbox` dans un second. Le mode `sql` du rejeu reste disponible si Spark ne démarre pas nativement.

Le mode `--evaluation-only` calcule les prévisions, publie les métriques et journalise les expériences. L’option est nécessaire avec Java seul sur la machine testée, car Hadoop exige `winutils.exe` pour la persistance Spark. Utiliser `python -m stockvision.spark_jobs batch` et retirer `--evaluation-only` dans le profil Docker Spark ou dans un environnement Hadoop Windows compatible.
