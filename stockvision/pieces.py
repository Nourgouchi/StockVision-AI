"""Demand from MFCS workshop invoices, with a curated French parts directory."""
import csv
from datetime import date, timedelta
from pathlib import Path

from stockvision.db import query
from stockvision.pipeline import setup_admin, publish_history, refresh

START = date(2015, 11, 1)
END = date(2016, 10, 31)
DATA = Path("/input/selection.csv")
if not DATA.exists():
    DATA = Path("data/local/mfcs/selection.csv")


def read_data():
    with Path(__file__).with_name("catalogue_fr.csv").open(encoding="utf-8-sig", newline="") as f:
        products = {r["reference"]: dict(r, item=i) for i,r in enumerate(csv.DictReader(f,delimiter=";"), 1001)}
    workshops, quantities = {}, {}
    with DATA.open(encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f):
            product = products[r["reference"]]
            store = int(r["plant"][2:])
            day = date.fromisoformat(r["day"])
            units = int(r["qty"])
            key = store, product["item"], day
            if not START <= day <= END or units <= 0 or key in quantities:
                raise ValueError("Ligne de facture agrégée invalide")
            if workshops.setdefault(store,r["city"]) != r["city"]:
                raise ValueError("Atelier incohérent")
            if product.setdefault("original_label",r["original_label"]) != r["original_label"]:
                raise ValueError("Désignation source incohérente")
            quantities[key] = units
    if not quantities or any("original_label" not in p for p in products.values()):
        raise ValueError("Catalogue incomplet")
    return {p["item"]:p for p in products.values()}, workshops, quantities


def catalog():
    products, workshops, _ = read_data()
    return products, workshops


def history():
    _, _, quantities = read_data()
    for store,item in sorted({(s,i) for s,i,d in quantities}):
        for offset in range((END-START).days+1):
            day = START + timedelta(days=offset)
            yield dict(event_id=f"pieces:{store}:{item}:{day}",store=store,item=item,
                       day=day.isoformat(),units=quantities.get((store,item,day),0),
                       promotion=0,source="pieces")


def check_database():
    if query("SELECT 1 FROM sales_events WHERE source NOT IN ('pieces','simulation') LIMIT 1"):
        raise ValueError("Utiliser une base dédiée aux pièces MFCS")


def load():
    setup_admin()
    check_database()
    if not query("SELECT 1 FROM sales_events WHERE source='pieces' LIMIT 1"):
        rows=list(history())
        publish_history(rows,None,len(rows))
    refresh()


if __name__ == "__main__":
    load()
