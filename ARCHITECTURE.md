# Architecture

```mermaid
flowchart LR
  CSV[CSV Favorita ou historique de démonstration] --> B[Batch Spark]
  PG[PostgreSQL caisse] --> D[Debezium]
  D --> K[Kafka]
  K --> S[Spark Structured Streaming]
  B --> Z[Delta Bronze]
  S --> Z
  Z --> V[Nettoyage Spark et Great Expectations]
  V --> L[Delta Silver]
  L --> G[Delta Gold]
  L --> Q[Tables de service SQL]
  S --> Q
  Q --> M[MLlib et MLflow]
  M --> Q
  Q --> A[FastAPI]
  A --> U[Streamlit]
  Q --> BI[Superset et Grafana]
  Q --> R[Export des décisions Gold]
```

En mode Windows, l’adaptateur SQL SQLite permet de démontrer toutes les interactions métier. Le rejeu local insère une vente dans SQL et déduit atomiquement le stock. Le mode Spark lit Kafka ou un dossier JSON avec checkpoint. Les deux traitements Spark partagent les transformations de nettoyage et les tables Delta. Les quantités historiques et du rejeu restent distinguées dans Gold. La clé événementielle rend les reprises idempotentes.

Le batch Spark publie les ventes Silver validées dans la base SQL qui sert l’application et l’entraînement. Le chemin SQL direct reste disponible pour la démonstration Windows. Le stock initial, le délai fournisseur et les événements de caisse sont simulés. Une acceptation journalise une décision. L’indicateur de ruptures évitées suppose une réception au terme du délai fournisseur.


## Parcours de contrôle de la pile complète

- Bronze conserve les octets du CSV MFCS minimisé dans `bronze/mfcs_files`, les lignes JSON avant décodage dans `bronze/events` et les messages Kafka avec clé, en-têtes, partition et offset dans `bronze/kafka`. Les autres imports batch conservent les événements JSON normalisés, sans recopier les archives clients. Chaque relance batch crée une trace distincte. Pour le streaming, le numéro de micro-lot et l'identifiant applicatif Delta empêchent le double archivage lors d'une reprise. Changer BRONZE_STREAM_ID si le checkpoint est recréé.
- `bronze/sales` sert à la compatibilité des lectures décodées. Silver filtre les événements invalides, déduplique par event_id et applique Great Expectations. Les valeurs invalides restent consultables dans les entrées brutes.
- Gold sépare ventes historiques et simulations. Les jours exclusivement simulés portent une promotion historique nulle et sont exclus de l'entraînement Spark MLlib. La pile avec LAKEHOUSE_DIR lit Gold pour entraîner les modèles. Le mode SQL reste utilisable sans lakehouse.
- `gold_daily` reçoit les ventes Delta en transaction après rapprochement avec SQL par atelier, référence et jour. Un écart annule le remplacement SQL. La vue `reporting_daily` utilisée par la tendance du tableau de bord et la requête BI reprend les ventes SQL si le contenu diffère. Les écritures Delta et SQL ne forment pas une transaction distribuée. Si un flux concurrent crée un décalage, contrôler les offsets et relancer le rapprochement après stabilisation.
- Ces contrôles et l'entraînement utilisent des collectes en mémoire adaptées au périmètre de soutenance. Pour de grands volumes, distribuer la validation et partitionner la publication.

## Airflow

Le DAG stockvision_batch démarre manuellement par défaut. Pour un lancement quotidien à 02 h UTC, ajouter `STOCKVISION_SCHEDULE=0 2 * * *` dans le fichier .env, recréer le service Airflow et activer le DAG. Un seul lancement simultané, deux nouvelles tentatives par tâche avec délai croissant, limite de 45 minutes par tâche et trois heures par lancement.

Le précontrôle initialise le schéma et teste SQL. Le lot Spark alimente Bronze, Silver et Gold. Le rapprochement SQL doit réussir avant l'entraînement et la simulation des échéances. La validation contrôle les métriques des deux modèles et les prédictions à 7 et 14 jours avant l'export des décisions. Un échec bloque les tâches dépendantes. Examiner la première tâche en erreur et relancer ses dépendances après correction. Le streaming reste indépendant.
