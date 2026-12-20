# StockVision AI

**Prévision de la demande et réapprovisionnement de pièces automobiles**  
Projet de soutenance en Big Data et en développement et déploiement.

StockVision aide un gestionnaire à décider quelles pièces commander. Il compare la quantité disponible, la consommation prévue et le délai fournisseur, puis enregistre la décision humaine. Une acceptation ne déclenche aucun achat réel.

## Visite du projet

Les [sources Python](stockvision), le [DAG Airflow](orchestration/stockvision_dag.py), les [services Docker](docker-compose.yml) et les [tests](tests) sont consultables directement. Pour obtenir une copie avec Git, lancer `git clone https://github.com/Nourgouchi/StockVision-AI.git`.

Dans **Plateforme → Catalogue et confidentialité**, rechercher « historical_units » pour suivre les ventes depuis les contrats Delta jusqu'à la vue SQL. Télécharger le dictionnaire filtré et ouvrir **Mes données**. Le compte administrateur voit aussi le nombre de traces arrivées à échéance. Consulter le [registre et les procédures de gouvernance](GOUVERNANCE.md).

## Lancement sur le PC du professeur

Installer **Python 3.12** et **Docker Desktop** avec Docker Compose v2 récent et les conteneurs Linux. Démarrer Docker Desktop. Le premier lancement nécessite Internet pour les images et les dépendances.

1. Sur GitHub, choisir **Code → Download ZIP**, extraire le dossier et ouvrir celui qui contient ce README.
2. Sous Windows, double-cliquer sur **DEMO.cmd**. Sur les autres systèmes, lancer les deux commandes ci-dessous depuis la racine du dépôt.
3. Ouvrir [StockVision](http://127.0.0.1:8503) et consulter les mots de passe générés dans le fichier local **.env**. Sous Windows, ouvrir ce fichier avec le Bloc-notes. Chaque installation génère ses propres secrets.

```sh
python3 configurer.py
docker compose -f compose.demo.yml up -d --build --wait
```

| Identifiant | Ligne du fichier .env | Vérification proposée |
|---|---|---|
| admin | ADMIN_PASSWORD | Comptes, rôles et journal d’audit |
| gestionnaire | GESTIONNAIRE_PASSWORD | Examiner, accepter ou refuser une recommandation |
| analyste | ANALYSTE_PASSWORD | Comparer les erreurs à 7 et 14 jours en lecture seule |

La démo utilise FastAPI, Streamlit et un volume SQLite. Les ventes automobiles sont simulées et les prévisions sont précalculées. Le volume conserve les comptes et les décisions. Garder le fichier .env entre les lancements. Le script de configuration ne remplace pas un fichier existant.

**Contrôle** — [État de l’API](http://127.0.0.1:8002/health) et [documentation Swagger](http://127.0.0.1:8002/docs). Si le démarrage échoue, consulter les journaux avec `docker compose -f compose.demo.yml logs --tail 50`. Les ports 8503 et 8002 doivent être libres.

Pour arrêter la démo sans supprimer le volume, exécuter cette commande avant de passer à la pile complète.

```sh
docker compose -f compose.demo.yml down
```

## Reproduire la soutenance Big Data sous Windows

La pile complète utilise une autre base et télécharge les fichiers de facturation décrits dans le [guide technique](GUIDE-TECHNIQUE.md). Prévoir Docker Desktop, Python 3.12, une connexion Internet et davantage de mémoire et de temps que pour la démo. Depuis PowerShell à la racine du dépôt, exécuter les commandes suivantes.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe configurer.py
.\scripts\start-auto.ps1 -Data -BI -Automation
```

Sur une base PostgreSQL neuve, se connecter avec **admin** puis créer les deux autres comptes dans **Utilisateurs**. Les trois comptes automatiques sont propres à la démo SQLite. Pour rejouer une vente simulée via Debezium et Kafka une fois les services démarrés, exécuter la commande suivante. Elle modifie le stock de démonstration.

```powershell
docker compose -f docker-compose.yml -f compose.auto.yml -f compose.pieces.yml exec -T api python -m stockvision.pipeline replay --destination cdc --count 1 --interval 0
```

Dans **Données et déploiement**, contrôler la dernière vente et les étapes great_expectations, stream_spark et gold_inventory. La disponibilité de Kafka Connect ne suffit pas à prouver le traitement de la vente.

## Architecture et résultats

- **Big Data.** Spark traite les factures par lots. Les ventes simulées passent de PostgreSQL à Debezium, Kafka et Spark Structured Streaming. Delta Lake organise les couches Bronze, Silver et Gold. Airflow orchestre les traitements. MLflow conserve les expériences.
- **Développement.** FastAPI contrôle les rôles et sert les données à Streamlit. Les pages présentent les alertes, les prévisions, les décisions et le suivi des services. Les exports CSV reprennent la sélection affichée.
- **Déploiement.** Docker Compose isole les services. Superset et Grafana permettent d’explorer les données et de suivre les indicateurs.

Le scénario MFCS couvre 55 références, 13 ateliers et 7 532 unités facturées en Inde. Les stocks et les délais sont simulés. Les résultats historiques ci-dessous concernent la pile complète.

| Horizon | WAPE Random Forest | WAPE de référence |
|---|---:|---:|
| 7 jours | 140,55 % | 147,06 % |
| 14 jours | 161,19 % | 151,23 % |

Le WAPE mesure la somme des erreurs absolues rapportée aux quantités réellement vendues. La référence répète la dernière semaine. Random Forest la dépasse à 7 jours seulement. Les erreurs élevées imposent de garder une validation humaine.

## Tests et documentation

Après installation des dépendances Python, lancer `python -m pytest tests/test_application.py -q -rs` dans l’environnement virtuel. Les tests Olist et MFCS dépendent des archives externes et peuvent être ignorés sur une copie neuve.

[Architecture](ARCHITECTURE.md) · [API](API.md) · [Base de données](DATABASE.md) · [Modèles](MACHINE_LEARNING.md) · [Tests](TESTING.md) · [Déploiement](DEPLOYMENT.md)
