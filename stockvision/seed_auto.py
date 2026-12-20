"""Initialise the isolated automotive demo with previously evaluated Spark results."""
import gzip
import json
from pathlib import Path

from sqlalchemy import text

from stockvision import db
from stockvision.pipeline import batch, check_source, refresh, setup_admin


def seed():
    setup_admin()
    check_source(None, auto=True)
    if not db.query("SELECT 1 FROM sales_events LIMIT 1"):
        batch(auto=True)
    results = json.loads(gzip.decompress(Path(__file__).with_name("auto-results.json.gz").read_bytes()))
    if db.query("SELECT 1 FROM forecasts LIMIT 1"):
        refresh()
        return
    with db.engine.begin() as conn:
        for table in ("forecasts", "metrics", "family_metrics"):
            rows = results[table]
            fields = list(rows[0])
            columns = ",".join(fields)
            params = ",".join(":" + name for name in fields)
            conn.execute(text(f"INSERT INTO {table} ({columns}) VALUES ({params})"), rows)
    refresh()


if __name__ == "__main__":
    seed()
