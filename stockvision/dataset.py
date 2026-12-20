"""Historical sales sources."""
import csv
import heapq
import random
from collections import Counter
from datetime import date, timedelta
from pathlib import Path


def favorita(directory):
    directory = Path(directory)
    path = directory / "train.csv"
    start, end = "2015-10-01", "2017-07-31"
    counts = Counter()
    with path.open(encoding="utf-8-sig", newline="") as stream:
        for row in csv.DictReader(stream):
            if row["date"] > end:
                break
            if start <= row["date"]:
                counts[int(row["store_nbr"]), int(row["item_nbr"])] += 1
    store_totals = Counter()
    for (store, _), count in counts.items():
        store_totals[store] += count
    stores = [store for store, _ in store_totals.most_common(3)]
    candidates = {item for store, item in counts if store in stores}
    items = heapq.nlargest(50, sorted(candidates),
                           key=lambda item: min(counts[s, item] for s in stores))
    if len(stores) != 3 or len(items) != 50:
        raise ValueError("Historique Favorita insuffisant pour cet échantillon")
    with path.open(encoding="utf-8-sig", newline="") as stream:
        for row in csv.DictReader(stream):
            if row["date"] > end:
                break
            store, item = int(row["store_nbr"]), int(row["item_nbr"])
            if start <= row["date"] and store in stores and item in items:
                yield dict(event_id=f"favorita:{row['id']}", store=store, item=item,
                           day=row["date"], units=float(row["unit_sales"]),
                           promotion=int(row["onpromotion"].lower() == "true"), source="favorita")


CITIES = {1: "Casablanca", 2: "Rabat", 3: "Marrakech"}
# Désignation, famille, ventes quotidiennes de référence, saison forte
CATALOG = {
    101: ("Pare-soleil pliable", "Habitacle", 4, "été"),
    102: ("Tapis de sol universels", "Habitacle", 3, "hiver"),
    103: ("Housses de sièges", "Habitacle", 2, ""),
    201: ("Chargeur USB-C 12 V", "Multimédia", 6, ""),
    202: ("Support smartphone magnétique", "Multimédia", 5, ""),
    203: ("Transmetteur Bluetooth FM", "Multimédia", 2, ""),
    301: ("Balais d’essuie-glace 55 cm", "Visibilité", 4, "hiver"),
    302: ("Spray antibuée", "Visibilité", 2, "hiver"),
    401: ("Kit de lavage microfibre", "Entretien", 5, ""),
    402: ("Nettoyant pour jantes", "Entretien", 3, ""),
    501: ("Organisateur de coffre", "Voyage", 2, "été"),
    502: ("Glacière électrique 12 V", "Voyage", 1, "été"),
}


def automotive():
    rng = random.Random(2026)
    for offset in range(730):
        day = date(2024, 12, 14) + timedelta(days=offset)
        season = "été" if 6 <= day.month <= 9 else "hiver" if day.month in (11, 12, 1, 2) else None
        for store, traffic in ((1, 1.3), (2, 1), (3, 0.85)):
            for item, (_, _, base, peak) in CATALOG.items():
                promotion = int((offset + item + store) % 31 < 3)
                demand = base * traffic * (1.8 if peak == season else 1)
                demand *= (1 + 0.5 * promotion + 0.3 * (day.weekday() >= 5))
                yield dict(event_id=f"auto:{store}:{item}:{day}", store=store,
                           item=item, day=day.isoformat(), units=max(0, round(rng.gauss(demand, demand ** .5))),
                           promotion=promotion, source="auto")


def demo():
    rng = random.Random(41)
    for offset in range(150):
        day = date(2025, 1, 1) + timedelta(days=offset)
        for store in range(1, 4):
            for item in range(1, 9):
                promotion = int((offset + item) % 11 == 0)
                units = max(0, 2 + item + store + (day.weekday() >= 5) * 3
                            + promotion * 5 + rng.randint(-3, 3))
                yield dict(event_id=f"demo:{store}:{item}:{day}", store=store,
                           item=item, day=day.isoformat(), units=units,
                           promotion=promotion, source="demo")
