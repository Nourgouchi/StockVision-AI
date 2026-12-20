"""Read-only catalog, scoped access requests and retention controls."""
from datetime import datetime, timedelta, timezone
from sqlalchemy import inspect, text
from stockvision import db

# SQL names are explicitly allowed. Never enumerate unrelated schemas or return example values.
ASSETS = {
    "users": ("Administration", "Création de comptes", "Identité et habilitations"),
    "account_access": ("Administration", "users", "État et révocation des sessions"),
    "audit": ("Administration", "Actions authentifiées", "Traçabilité des accès et décisions"),
    "sales_events": ("Données", "silver/sales ou import SQL", "Ventes unitaires ou agrégées par source"),
    "sales_daily": ("Données", "sales_events", "Historique et rejeu par date et par pièce"),
    "inventory": ("Gestion", "Initialisation et ventes simulées", "Stock disponible et délai fournisseur"),
    "forecasts": ("Modélisation", "gold/sales ou historique SQL", "Prévisions et observations de test"),
    "metrics": ("Modélisation", "forecasts", "Erreurs de test par horizon"),
    "family_metrics": ("Modélisation", "forecasts et products", "Erreurs par famille"),
    "products": ("Gestion", "Catalogue", "Familles de pièces"),
    "part_details": ("Gestion", "Catalogue MFCS", "Références des pièces"),
    "product_names": ("Gestion", "Catalogue", "Libellés commerciaux"),
    "stores": ("Gestion", "Référentiel des ateliers", "Localisation des magasins"),
    "holidays": ("Modélisation", "Calendrier", "Jours fériés disponibles"),
    "pipeline_runs": ("Données", "Jobs Spark et Python", "Suivi des exécutions"),
    "recommendations": ("Gestion", "inventory et forecasts", "Quantités suggérées et décisions"),
    "reporting_daily": ("Données", "gold_daily ou sales_daily", "Vue de restitution avec contrôle de fraîcheur"),
    "gold_daily": ("Données", "gold/sales", "Projection SQL vérifiée des ventes Gold"),
}
PRIVATE = {"users", "account_access", "audit"}
PERSONAL = {"username", "actor", "target"}
DESCRIPTIONS = {
    "event_id": "Clé de dédoublonnage", "item": "Code article", "store": "Code atelier",
    "units": "Nombre d’unités", "day": "Jour métier", "origin": "Date de calcul",
    "actual": "Demande observée", "predicted": "Prévision Random Forest", "baseline": "Référence hebdomadaire",
    "quantity": "Quantité en unités", "lead_days": "Délai en jours", "horizon": "Horizon en jours",
    "actor": "Compte à l’origine de l’action", "target": "Objet de l’action",
    "revision": "Version des droits", "wape": "Erreur absolue pondérée en pourcentage",
    "received_at": "Horodatage de réception", "source": "Origine des données",
}
LAYERS = {
    "bronze/mfcs_files": ("Sélection MFCS minimisée", "path:string content:binary modificationTime:timestamp length:long source:string ingested_at:timestamp batch_id:string"),
    "bronze/kafka": ("Debezium → Kafka", "key:binary value:binary topic:string partition:int offset:long timestamp:timestamp headers:array timestampType:int ingested_at:timestamp source:string"),
    "bronze/sales": ("Événements décodés", "event_id:string store:int item:int day:string units:double promotion:int source:string"),
    "bronze/events": ("Lots JSON ou flux de fichiers", "payload:string source:string batch_id:string ingested_at:timestamp"),
    "silver/sales": ("Bronze → validation Great Expectations", "event_id:string store:int item:int day:date units:double promotion:int source:string"),
    "gold/sales": ("silver/sales", "store:int item:int day:date historical_units:double simulated_units:double units:double promotion:int"),
    "gold/sales_cube": ("gold/sales + products", "day:date store:int family:string aggregation_level:long historical_units:double simulated_units:double units:double"),
    "gold/inventory": ("gold/sales + inventory + forecasts", "store:int item:int name:string family:string city:string quantity:double lead_days:int daily_demand:double safety_stock:double coverage_days:double status:string recommended:int last_day:date historical_units:double simulated_units:double updated_at:timestamp"),
    "gold/decisions": ("recommendations → pseudonymisation", "id:string store:int item:int quantity:int priority:string status:string actor:string decided_at:string"),
}


def catalog(admin=False):
    inspector = inspect(db.engine)
    present = set(inspector.get_table_names()) | set(inspector.get_view_names())
    rows = []
    for name, (owner, parent, purpose) in ASSETS.items():
        if name not in present or (not admin and name in PRIVATE):
            continue
        for col in inspector.get_columns(name):
            field = col["name"]
            if field == "password_hash" or (field in PERSONAL and not admin):
                continue
            rows.append(dict(asset=name, field=field, type=str(col["type"]), origin=parent,
                             owner=owner, purpose=purpose, description=DESCRIPTIONS.get(field, field),
                             classification="Personnel" if field in PERSONAL else "Interne",
                             storage="SQL · inspecté", frequency="À la lecture" if name in ("sales_daily", "reporting_daily") else
                             "Par traitement" if name in ("gold_daily","forecasts","metrics","family_metrics") else "À chaque écriture"))
    for name, (parent, fields) in LAYERS.items():
        for spec in fields.split():
            field, dtype = spec.split(":")
            rows.append(dict(asset=name, field=field, type=dtype, origin=parent, owner="Données",
                             purpose=name.split("/")[0].capitalize(), description=DESCRIPTIONS.get(field,field),
                             classification="Pseudonymisé" if field=="actor" else "Restreint" if name.startswith("bronze/") else "Interne",
                             storage="Delta · contrat déclaré", frequency="Lot ou micro-lot" if name!="gold/decisions" else "Export"))
    return rows


def personal_data(username):
    args = {"user": username}
    return dict(account=db.query("SELECT username,role FROM users WHERE username=:user", **args),
                decisions=db.query("SELECT id,status,decided_at FROM recommendations WHERE actor=:user", **args),
                actions=db.query("SELECT action,created_at FROM audit WHERE actor=:user ORDER BY created_at DESC", **args),
                access_history=db.query("""SELECT action,created_at FROM audit
                    WHERE action IN ('create_user','enable_user','disable_user','reset_password','change_role')
                    AND (target=:user OR substr(target,1,length(:user)+1)=:user || ' ')""", **args))


def retention(apply=False):
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    limits = {"audit": now-timedelta(days=90), "decisions": now-timedelta(days=365)}
    counts = {}
    with db.engine.begin() as conn:
        for key, table, predicate, command in [
            ("audit", "audit", "created_at < :cut", "DELETE FROM audit"),
            ("decisions", "recommendations", "actor IS NOT NULL AND decided_at < :cut AND status <> 'pending'",
             "UPDATE recommendations SET actor=NULL")]:
            args = {"cut":limits[key]}
            sql = command if apply else f"SELECT count(*) FROM {table}"
            result = conn.execute(text(sql+" WHERE "+predicate), args)
            counts[key] = result.rowcount if apply else result.scalar_one()
    return counts


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true", help="Effacer les traces arrivées à échéance")
    args = parser.parse_args()
    print("Application" if args.apply else "Simulation", retention(args.apply))
