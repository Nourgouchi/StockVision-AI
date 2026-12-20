"""Idempotently register the Debezium PostgreSQL connector."""
import os

import httpx
from dotenv import load_dotenv


def main():
    load_dotenv()
    url = os.getenv("CONNECT_URL", "http://127.0.0.1:8083")
    config = {
        "connector.class": "io.debezium.connector.postgresql.PostgresConnector",
        "database.hostname": "postgres",
        "database.port": "5432",
        "database.user": os.environ["POSTGRES_USER"],
        "database.password": os.environ["POSTGRES_PASSWORD"],
        "database.dbname": os.environ["POSTGRES_DB"],
        "topic.prefix": "stockvision",
        "plugin.name": "pgoutput",
        "slot.name": "stockvision_sales",
        "publication.name": "stockvision_sales",
        "publication.autocreate.mode": "filtered",
        "table.include.list": "public.sales",
        "decimal.handling.mode": "double",
    }
    response = httpx.put(f"{url}/connectors/stockvision-sales/config", json=config, timeout=20)
    response.raise_for_status()
    print("Connecteur stockvision-sales enregistré")


if __name__ == "__main__":
    main()
