"""Olist, Brazilian E-Commerce Public Dataset, CC BY-NC-SA 4.0.
https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce
"""
from collections import Counter
from csv import DictReader
from datetime import date, timedelta
import hashlib
from io import TextIOWrapper
from pathlib import Path
from zipfile import ZipFile

from sqlalchemy import text

from stockvision.db import engine, query
from stockvision.pipeline import publish_history, refresh, setup_admin

SHA = "967e41e04fc306fe604e2a693f488995a8b41e5047418f8a5c8e4abd6deca784"


def extract(path):
    with path.open("rb") as f:
        if hashlib.file_digest(f, "sha256").hexdigest() != SHA:
            raise ValueError("Archive Olist différente de la version validée")
    with ZipFile(path) as z:
        def rows(table):
            with z.open(f"olist_{table}_dataset.csv") as raw:
                yield from DictReader(TextIOWrapper(raw, encoding="utf-8-sig"))
        products = {r["product_id"] for r in rows("products") if r["product_category_name"] == "automotivo"}
        orders = {r["order_id"]: r["order_purchase_timestamp"][:10] for r in rows("orders")
                  if r["order_status"] == "delivered"}
        cities = {r["seller_id"]: r["seller_city"].title() for r in rows("sellers")}
        sales = Counter((r["seller_id"], r["product_id"], orders[r["order_id"]])
                        for r in rows("order_items") if r["order_id"] in orders and r["product_id"] in products)
    sellers = {key: i for i, key in enumerate(sorted({s for s, _, _ in sales}), 1)}
    items = {key: i for i, key in enumerate(sorted({p for _, p, _ in sales}), 1)}
    return [dict(store=sellers[s], item=items[p], day=d, units=n, city=cities[s], name="Olist " + p[:10])
            for (s, p, d), n in sorted(sales.items())]


def select_history(records):
    end = max(date.fromisoformat(r["day"]) for r in records)
    boundary = end - timedelta(days=28)
    totals, daily, starts = Counter(), {}, {}
    for r in records:
        pair = r["store"], r["item"]
        day = date.fromisoformat(r["day"])
        daily[pair, day] = r["units"]
        if day <= boundary:
            totals[pair] += r["units"]
            starts[pair] = min(starts.get(pair, day), day)
    for pair, n in sorted(totals.items()):
        if n < 10 or (boundary - starts[pair]).days < 42:
            continue
        s, i = pair
        day = starts[pair]
        while day <= end:
            yield dict(event_id=f"olist:{s}:{i}:{day}", store=s, item=i, day=str(day),
                       units=daily.get((pair, day), 0), promotion=0, source="olist")
            day += timedelta(days=1)


def load(path):
    records = extract(path)
    history = list(select_history(records))
    setup_admin()
    if query("SELECT 1 FROM sales_events WHERE source NOT IN ('olist','simulation') LIMIT 1"):
        raise ValueError("Base dédiée Olist requise")
    with engine.begin() as conn:
        conn.execute(text("""CREATE TABLE IF NOT EXISTS olist_daily (
            store INTEGER, item INTEGER, day DATE, units INTEGER, city TEXT, name TEXT,
            PRIMARY KEY (store,item,day))"""))
        conn.execute(text("""INSERT INTO olist_daily VALUES (:store,:item,:day,:units,:city,:name)
                            ON CONFLICT DO NOTHING"""), records)
    if not query("SELECT 1 FROM sales_events WHERE source='olist' LIMIT 1"):
        publish_history(history, None, len(history))
    refresh()
    print("Olist", len(records), sum(r["units"] for r in records), len(history))


if __name__ == "__main__":
    import sys
    load(Path(sys.argv[1]))
