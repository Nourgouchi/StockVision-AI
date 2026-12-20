# StockVision AI

Plateforme universitaire de prévision de la demande et de gestion des stocks. Le scénario de soutenance suit une vente du magasin à l’alerte de stock, puis la décision de réapprovisionnement du gestionnaire.

## Base active · Pièces automobiles en français

Le projet Docker stockvision-pieces exploite les fichiers [Final_invoice.csv et JTD.csv du projet Mahindra First Choice Services](https://github.com/elusive666/Mahindra-First-Choice-Capstone-Project/tree/master/Data). Données d’ateliers en Inde. Les libellés sont traduits dans stockvision/catalogue_fr.csv et rapprochés par référence Material. La table part_details conserve la référence et la désignation source. La référence de catalogue ne garantit pas la compatibilité d’une pièce avec un véhicule.

La préparation vérifie les empreintes SHA-256 des deux fichiers. Les factures sont jointes par Job Card No et DBM Order. Les ordres associés à des dates ou ateliers ambigus sont exclus. Seules les quantités positives entières d’articles P002 à l’unité EA sont retenues. Les fichiers de facturation bruts restent en mémoire pendant le traitement. Les agrégats locaux ne contiennent ni identifiant de client ni numéro de commande.

Sur la période du 1er novembre 2015 au 31 octobre 2016, 55 références réparties en 12 familles sont sélectionnées. Pour chaque pièce, les deux ateliers BC au maximum avec le plus de jours de vente distincts avant les 28 derniers jours sont retenus, avec un minimum de deux jours de vente. Le périmètre couvre 13 ateliers et 109 couples, soit 7 532 unités. La table sales_events comprend 39 894 observations journalières après ajout des jours sans ligne de facture. Un zéro ne permet pas de distinguer une absence de demande d’une rupture. Les promotions et jours fériés sont inconnus. Les stocks et délais de livraison sont simulés.

La page Dashboard propose le catalogue complet par famille. Gestion des stocks permet une recherche sans accents par pièce ou par référence. Les prévisions sont historiques, à partir du 1er novembre 2016. La démonstration ne doit pas servir à commander des pièces sans validation métier.

Dans PowerShell, depuis la racine du projet avec Docker Desktop, Python et le fichier .env local configuré, démarrer les services déjà construits avec la commande suivante.

```powershell
docker compose -f docker-compose.yml -f compose.auto.yml -f compose.pieces.yml --profile stream --profile bi --profile automation up -d --no-build --wait
.venv/Scripts/python.exe scripts/check_auto.py
```

Pour une première installation, voir INSTALLATION.md pour Python et les secrets. Configurer aussi les mots de passe BI dans .env. Utiliser ensuite la commande suivante pour préparer les fichiers de facturation, construire les images, entraîner les modèles, connecter Kafka et charger le tableau Superset.

```powershell
./scripts/start-auto.ps1 -Data -BI -Automation
```

[Application](http://127.0.0.1:8503) · [API](http://127.0.0.1:8002/docs). Compte admin, mot de passe ADMIN_PASSWORD du fichier .env. Le DAG stockvision_batch se déclenche manuellement. Les bases stockvision-auto et stockvision-olist sont conservées séparément. Ne pas lancer les deux configurations sur les mêmes ports.

## Autres modes de travail

## Historique automobile externe

Le fichier CSV UTF-8 contient une ligne par jour, magasin et produit, y compris les jours sans vente. Les codes sont définis dans CITIES et CATALOG dans stockvision/dataset.py. Utiliser 0 ou 1 pour la promotion. Exemple fictif au format attendu.

```csv
date,store,item,units,promotion
2025-01-01,2,101,5,1
2025-01-02,2,101,0,0
```

Utiliser une base dédiée. Les fichiers incohérents sont refusés avant publication. Un nouvel envoi identique conserve les ventes existantes. Prévoir plusieurs mois de données par couple pour l’entraînement. Les stocks de départ et les délais restent simulés. Les commandes ci-dessous s’exécutent dans un terminal distinct avec Java 17 disponible.

```powershell
$env:DATABASE_URL = 'sqlite:///data/local/ventes-importees.db'
.venv/Scripts/python.exe -m stockvision.pipeline setup
.venv/Scripts/python.exe -m stockvision.pipeline auto-csv data/raw/ventes.csv
.venv/Scripts/python.exe -m stockvision.ml --evaluation-only --output artifacts/import
./scripts/start-windows.ps1 -ApiPort 8003 -UiPort 8504
```

## Accessoires automobiles · démonstration locale

Cette variante remplace Favorita par un historique synthétique reproductible. Les 26 280 observations couvrent 12 références, 5 familles et 3 magasins fictifs du 14 décembre 2024 au 13 décembre 2026. Le générateur dans `stockvision/dataset.py` simule les promotions, les week-ends et des saisons fortes. Il ne modélise pas les jours fériés. Les résultats ne mesurent pas les performances sur des ventes réelles.

La configuration locale utilise `DATABASE_URL=sqlite:///data/local/auto.db` dans `.env`. Le fichier `data/local/stockvision.db` reste disponible pour revenir à l’ancienne démo en vidant cette variable et en redémarrant les services. Chaque base conserve ses propres comptes et décisions.

Depuis la racine du projet dans PowerShell, lancer la version automobile sur http://127.0.0.1:8502 avec la commande suivante.

```powershell
./scripts/start-windows.ps1 -ApiPort 8001 -UiPort 8502
```

Pour reconstruire les données dans une base vide avec le même environnement Python et Java 17, utiliser les commandes suivantes. La dernière publie les prévisions et métriques sans sauvegarder les modèles Spark.

```powershell
$env:JAVA_HOME = (Get-ChildItem data/local/tools/java -Directory | Select-Object -First 1).FullName
.venv/Scripts/python.exe -m stockvision.pipeline setup
.venv/Scripts/python.exe -m stockvision.pipeline auto
.venv/Scripts/python.exe -m stockvision.ml --evaluation-only --output artifacts/auto
```

Le pipeline Spark Delta accepte également `batch --auto`. Utiliser un espace Delta distinct de celui de Favorita.

## Démarrage local

Suivre [l’installation Windows](INSTALLATION.md) pour initialiser les secrets, charger un historique et lancer FastAPI et Streamlit via PowerShell. Le mode historique généré permet de visiter les cinq pages sans accès Kaggle et sans Docker. Les stocks initiaux, délais de livraison et ventes de caisse de la démonstration sont simulés. Les scores Favorita sont publiés seulement après un entraînement sur le jeu de données.

1. Ouvrir `http://127.0.0.1:8501` et se connecter en tant qu’administrateur.
2. Consulter les ventes et les stocks puis accepter ou refuser une recommandation.
3. Lancer le simulateur pour observer les ventes reçues et leurs effets sur le stock.
4. Entraîner les modèles Spark pour afficher les prévisions à 7 et 14 jours et les comparer à la référence saisonnière.

## Documentation

- [Architecture Lambda et Médaillon](ARCHITECTURE.md)
- [Schéma SQL et gouvernance](DATABASE.md)
- [API et rôles](API.md)
- [Validation chronologique et MLflow](MACHINE_LEARNING.md)
- [Docker, CDC, orchestration et BI](DEPLOYMENT.md)
- [Tests et état des vérifications](TESTING.md)
- [État du projet et écarts avec le PDF](PROJECT_STATUS.md)

## Comparaison des périodes de test

Dans Prévisions IA, choisir un horizon et une famille dans la section « Erreurs par période de test et par famille ». Chaque période compare Random Forest aux ventes de référence. Les mesures agrègent tous les magasins de la famille sélectionnée. Les menus produit et magasin pilotent les courbes individuelles. Un WAPE plus faible indique une erreur relative agrégée plus faible. Il est indéfini quand le total observé vaut zéro.

Le tableau de bord Docker utilise http://localhost:8503. Le projet automobile monte le code local de stockvision en lecture seule pour Spark, le consommateur et Airflow. Après modification du code, redémarrer le consommateur pour charger les changements. Le DAG reste manuel.

## Comptes et droits dans l’application

Se connecter à http://localhost:8503 avec un compte StockVision. Sur le poste de démonstration, les mots de passe initiaux des trois comptes se trouvent dans le fichier local .env. Ne pas le partager. Les comptes PostgreSQL survivent aux redémarrages. Sur un volume vierge, seul admin est initialisé automatiquement. Créer les autres comptes depuis la page Utilisateurs.

| Identifiant local | Variable locale initiale | Droits |
| --- | --- | --- |
| admin | ADMIN_PASSWORD | Administration, journal, consultation et décisions |
| gestionnaire | GESTIONNAIRE_PASSWORD | Consultation, recalcul et acceptation ou refus des recommandations |
| analyste | ANALYSTE_PASSWORD | Consultation uniquement |

La page Utilisateurs est réservée aux administrateurs. Un administrateur peut créer un compte, modifier le rôle d’un autre utilisateur, suspendre ou réactiver son accès et réinitialiser son mot de passe. Les modifications invalident les sessions du compte concerné. Chaque opération est journalisée. Une réinitialisation depuis l’interface modifie le compte en base et ne réécrit pas le fichier .env. Les identifiants des services techniques sont distincts.
