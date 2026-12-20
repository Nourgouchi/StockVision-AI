# StockVision AI

**Big Data · Développement et déploiement**

[📦 Télécharger le projet complet et les sources](./StockVision-AI.zip)

## Lancer le projet sur un autre PC

1. Choisir **Code → Download ZIP** sur GitHub et extraire le téléchargement, ou cloner le dépôt avec Git.
2. Installer Python 3.12 et Docker Desktop. Démarrer Docker Desktop en mode conteneurs Linux.
3. Sous Windows, double-cliquer sur **LANCER.cmd** à la racine. Il vérifie et extrait les sources dans le sous-dossier StockVision-AI, puis lance la démo. La première installation nécessite Internet.
4. Ouvrir [l’application locale](http://127.0.0.1:8503). Le mot de passe du compte **admin** est généré sur le PC dans le fichier local **StockVision-AI/.env**, ligne **ADMIN_PASSWORD**. Les autres comptes sont **gestionnaire** et **analyste**.

Pour lire les sources sans démarrer la démonstration, extraire **StockVision-AI.zip**. Le README dans l’archive détaille aussi le lancement sous macOS/Linux, les tests et le déploiement de la pile Big Data complète. Les mots de passe et factures du poste de développement ne sont pas inclus.

## Fonctionnement

StockVision prévoit la demande de pièces automobiles à 7 et 14 jours. Les alertes comparent le stock disponible au délai de livraison et au stock de sécurité. Le gestionnaire peut accepter ou refuser les propositions. L’analyste compare les erreurs des modèles. L’administrateur gère les comptes et le journal des décisions.

| Mode | Données et services |
|---|---|
| Démonstration rapide | Ventes simulées et prévisions précalculées, FastAPI, Streamlit, SQLite, Docker Compose |
| Soutenance complète | Factures MFCS, PostgreSQL, Debezium, Kafka, Spark, Delta Lake, Airflow, MLflow, Grafana et Superset |

Les prévisions sont expérimentales. La validation d’une proposition ne déclenche pas de commande réelle.

