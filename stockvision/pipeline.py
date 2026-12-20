"""Batch ingestion, local replay and inventory snapshots."""
import argparse
import csv
import json
import math
import os
import random
import time
from datetime import date, timedelta
from pathlib import Path
from statistics import pstdev
from uuid import uuid4

from sqlalchemy import text

from stockvision.business import ingest, stock_indicators
from stockvision.dataset import CATALOG, CITIES, automotive, demo, favorita
from stockvision.db import engine, init, query
from stockvision.security import password_hash


def run_record(stage, count, status="success"):
    with engine.begin() as conn:
        conn.execute(text("INSERT INTO pipeline_runs(id,stage,status,records) VALUES (:id,:stage,:status,:count)"),
                     dict(id=str(uuid4()), stage=stage, status=status, count=count))


def clean(rows):
    seen = set()
    for row in rows:
        if row["event_id"] in seen or not math.isfinite(row["units"]) or row["units"] < 0:
            continue
        if not row["event_id"] or row["store"] <= 0 or row["item"] <= 0:
            continue
        date.fromisoformat(row["day"])
        seen.add(row["event_id"])
        yield row


def metadata(conn, directory, rows):
    items = {row["item"]: "Démonstration" for row in rows}
    stores = {row["store"]: "Simulation" for row in rows}
    if rows[0]["source"] == "pieces":
        from stockvision.pieces import catalog
        products, workshops = catalog()
        items = {i: products[i]["family"] for i in items}
        stores = {s: workshops[s] for s in stores}
        conn.execute(text("""INSERT INTO part_details(item,reference,original_label)
            VALUES (:item,:reference,:original_label) ON CONFLICT (item) DO UPDATE SET
            reference=excluded.reference,original_label=excluded.original_label"""), [products[i] for i in items])
        conn.execute(text("""INSERT INTO product_names VALUES (:item,:name)
            ON CONFLICT (item) DO UPDATE SET name=excluded.name"""), [products[i] for i in items])
    if rows[0]["source"] == "olist":
        items = dict.fromkeys(items, "Automobile")
        names = {}
        for r in conn.execute(text("SELECT DISTINCT store,item,city,name FROM olist_daily")).mappings():
            if r["store"] in stores:
                stores[r["store"]] = r["city"]
            if r["item"] in items:
                names[r["item"]] = r["name"]
        conn.execute(text("INSERT INTO product_names VALUES (:item,:name) ON CONFLICT DO NOTHING"),
                     [dict(item=k, name=v) for k,v in names.items()])
    if rows[0]["source"] in ("auto", "auto_csv"):
        items = {i: CATALOG[i][1] for i in items}
        stores = {s: CITIES[s] for s in stores}
        conn.execute(text("""INSERT INTO product_names(item,name) VALUES (:item,:name)
            ON CONFLICT (item) DO UPDATE SET name=excluded.name"""),
            [dict(item=i, name=CATALOG[i][0]) for i in items])
    if directory:
        with (directory / "items.csv").open(encoding="utf-8-sig", newline="") as stream:
            items.update({int(r["item_nbr"]): r["family"] for r in csv.DictReader(stream)
                          if int(r["item_nbr"]) in items})
        with (directory / "stores.csv").open(encoding="utf-8-sig", newline="") as stream:
            stores.update({int(r["store_nbr"]): r["city"] for r in csv.DictReader(stream)
                           if int(r["store_nbr"]) in stores})
        with (directory / "holidays_events.csv").open(encoding="utf-8-sig", newline="") as stream:
            holidays = {r["date"] for r in csv.DictReader(stream)
                        if r["locale"] == "National" and r["transferred"] == "False"}
        if holidays:
            conn.execute(text("INSERT INTO holidays(day) VALUES (:day) ON CONFLICT DO NOTHING"),
                         [{"day": day} for day in holidays])
    conn.execute(text("INSERT INTO products VALUES (:item,:family) ON CONFLICT (item) DO UPDATE SET family=excluded.family"),
                 [dict(item=item, family=family) for item, family in items.items()])
    conn.execute(text("INSERT INTO stores VALUES (:store,:city) ON CONFLICT (store) DO UPDATE SET city=excluded.city"),
                 [dict(store=store, city=city) for store, city in stores.items()])


def batch(directory=None, auto=False):
    init()
    check_source(directory, auto)
    rows = list(favorita(directory) if directory else automotive() if auto else demo())
    return publish_history(list(clean(rows)), directory, len(rows))


def import_auto(path):
    """Import daily totals for the automotive catalog in an isolated database."""
    init()
    check_source(None, csv_auto=True)
    seen, rows = set(), []
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        if reader.fieldnames != ["date", "store", "item", "units", "promotion"]:
            raise ValueError("En-tête attendu : date,store,item,units,promotion")
        for line, record in enumerate(reader, 2):
            try:
                day = date.fromisoformat(record["date"])
                store, item, units, promo = (int(record[k]) for k in ("store", "item", "units", "promotion"))
                if (None in record or store not in CITIES or item not in CATALOG or units < 0
                        or promo not in (0, 1) or day > date.today()):
                    raise ValueError
            except (ValueError, TypeError) as exc:
                raise ValueError(f"Vente invalide à la ligne {line}") from exc
            key = f"auto_csv:{store}:{item}:{day}"
            if key in seen:
                raise ValueError(f"Doublon à la ligne {line}")
            seen.add(key)
            rows.append(dict(event_id=key, store=store, item=item, day=day.isoformat(),
                             units=units, promotion=promo, source="auto_csv"))
    existing = {r["event_id"]: r for r in query(
        "SELECT event_id,units,promotion FROM sales_events WHERE source='auto_csv'")}
    for row in rows:
        old = existing.get(row["event_id"])
        if old and any(row[k] != old[k] for k in ("units", "promotion")):
            raise ValueError(f"Total existant différent pour {row['event_id']}")
    return publish_history(rows, None, len(rows))


def check_source(directory, auto=False, csv_auto=False):
    if directory:
        required = ("train.csv", "items.csv", "stores.csv", "holidays_events.csv")
        missing = [name for name in required if not (Path(directory) / name).is_file()]
        if missing:
            raise FileNotFoundError(f"Fichiers Favorita manquants dans {directory} : {', '.join(missing)}")
    source = "auto_csv" if csv_auto else "favorita" if directory else "auto" if auto else "demo"
    existing = query("SELECT DISTINCT source FROM sales_events WHERE source <> 'simulation'")
    if existing and existing != [{"source": source}]:
        raise ValueError("Utiliser une base distincte pour chaque source")


def publish_history(valid, directory, input_count):
    if not valid:
        raise ValueError("Aucune vente valide")
    pairs = {(r["store"], r["item"]) for r in valid}
    with engine.begin() as conn:
        metadata(conn, directory, valid)
        count = sum(ingest(conn, valid[i:i + 2000]) for i in range(0, len(valid), 2000))
        conn.execute(text("""INSERT INTO inventory VALUES (:store,:item,:quantity,:lead)
            ON CONFLICT DO NOTHING"""),
            [dict(store=s, item=i, quantity=(s * i % 10) * 9, lead=2 + i % 4)
             for s, i in sorted(pairs)])
    run_record("bronze", input_count)
    run_record("silver", len(valid))
    run_record("quality_rejected", input_count - len(valid))
    run_record("gold", query("SELECT COUNT(*) AS n FROM sales_daily")[0]["n"])
    return count


def stocks():
    items = query("""SELECT i.*,p.family,s.city,n.name,d.reference FROM inventory i LEFT JOIN part_details d ON d.item=i.item LEFT JOIN product_names n ON n.item=i.item
                     JOIN products p ON p.item=i.item JOIN stores s ON s.store=i.store
                     ORDER BY i.store,i.item""")
    recent = query("""WITH ranked AS (SELECT store,item,historical_units,
                      ROW_NUMBER() OVER (PARTITION BY store,item ORDER BY day DESC) AS rn
                      FROM sales_daily WHERE day <= (SELECT MAX(day) FROM sales_events WHERE source <> 'simulation'))
                      SELECT store,item,historical_units FROM ranked WHERE rn<=28""")
    by_pair = {}
    for row in recent:
        by_pair.setdefault((row["store"], row["item"]), []).append(row["historical_units"])
    forecasts = query("""SELECT store,item,AVG(predicted) AS daily FROM forecasts
                         WHERE horizon=7 AND actual IS NULL GROUP BY store,item""")
    daily = {(r["store"], r["item"]): r["daily"] for r in forecasts}
    for item in items:
        pair = (item["store"], item["item"])
        history = by_pair.get(pair, [0])
        demand = daily.get(pair, sum(history) / len(history))
        item["daily_demand"] = demand
        item.update(stock_indicators(item["quantity"], item["lead_days"], demand, pstdev(history)))
    return items


def refresh():
    with engine.begin() as conn:
        for row in stocks():
            if row["status"] in ("rupture", "risque") and row["recommended"] > 0:
                conn.execute(text("""INSERT INTO recommendations(id,store,item,quantity,priority,status)
                    VALUES (:id,:store,:item,:recommended,:priority,'pending')
                    ON CONFLICT (id) DO UPDATE SET quantity=excluded.quantity,priority=excluded.priority
                    WHERE recommendations.status='pending'"""),
                    dict(row, id=f"{row['store']}:{row['item']}", priority=row["status"]))


def setup_admin():
    init()
    password = os.environ.get("ADMIN_PASSWORD", "")
    if len(password) < 12:
        raise ValueError("Définir ADMIN_PASSWORD avec au moins 12 caractères")
    with engine.begin() as conn:
        conn.execute(text("INSERT INTO users VALUES ('admin',:password,'administrateur') ON CONFLICT DO NOTHING"),
                     dict(password=password_hash(password)))


def replay(count, interval, destination="sql", inbox="data/local/inbox"):
    rng = random.Random()
    available = query("SELECT store,item,quantity FROM inventory WHERE quantity>=1")
    last = query("SELECT MAX(day) AS day FROM sales_events WHERE source <> 'simulation'")[0]["day"]
    if last is None:
        raise ValueError("Charger un historique avant le rejeu")
    day = date.fromisoformat(str(last)) + timedelta(days=1)
    samples = {}
    for past in query("""SELECT store,item,units,promotion FROM sales_events
                       WHERE source <> 'simulation' AND units > 0 AND day >= :start""",
                      start=(day - timedelta(days=7)).isoformat()):
        samples.setdefault((past["store"], past["item"]), []).append(past)
    available = [row for row in available if (row["store"], row["item"]) in samples]
    for _ in range(count):
        if not available:
            break
        row = rng.choice(available)
        past = rng.choice(samples[row["store"], row["item"]])
        event = dict(event_id=f"simulation:{uuid4()}", store=row["store"], item=row["item"],
                     day=day.isoformat(), units=min(row["quantity"], past["units"]),
                     promotion=past["promotion"], source="simulation")
        if destination == "inbox":
            folder = Path(inbox)
            folder.mkdir(parents=True, exist_ok=True)
            identifier = uuid4().hex
            temp = folder / f".{identifier}.tmp"
            temp.write_text(json.dumps(event) + "\n", encoding="utf-8")
            temp.replace(folder / f"{identifier}.json")
        elif destination == "cdc":
            if engine.dialect.name != "postgresql":
                raise ValueError("Le mode CDC nécessite PostgreSQL")
            with engine.begin() as conn:
                conn.execute(text("""INSERT INTO public.sales(store_nbr,item_nbr,sale_date,units,onpromotion)
                                   VALUES (:store,:item,:day,:units,:promoted)"""),
                             dict(event, promoted=bool(event["promotion"])))
        else:
            with engine.begin() as conn:
                ingest(conn, [event])
            run_record("stream_local", 1)
        row["quantity"] -= event["units"]
        if row["quantity"] < 1:
            available.remove(row)
        time.sleep(interval)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("setup")
    commands.add_parser("auto-csv").add_argument("path", type=Path)
    commands.add_parser("auto")
    commands.add_parser("demo")
    commands.add_parser("refresh")
    commands.add_parser("export-decisions")
    source = commands.add_parser("favorita")
    source.add_argument("directory", type=Path)
    simulator = commands.add_parser("replay")
    simulator.add_argument("--count", type=int, default=20)
    simulator.add_argument("--interval", type=float, default=1)
    simulator.add_argument("--destination", choices=("sql", "inbox", "cdc"), default="sql")
    simulator.add_argument("--inbox", default="data/local/inbox")
    args = parser.parse_args()
    if args.command == "setup":
        setup_admin()
    elif args.command == "auto-csv":
        print(import_auto(args.path))
        refresh()
    elif args.command in ("auto", "demo", "favorita"):
        print(batch(getattr(args, "directory", None), auto=args.command == "auto"))
        refresh()
    elif args.command == "refresh":
        refresh()
    elif args.command == "export-decisions":
        from stockvision.spark_jobs import export_decisions

        export_decisions()
    else:
        replay(args.count, args.interval, args.destination, args.inbox)
        refresh()


if __name__ == "__main__":
    main()
