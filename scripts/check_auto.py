"""Check the live StockVision Auto deployment without altering inventory."""
import os
from collections import Counter
from pathlib import Path

import httpx
from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parents[1] / ".env")
with httpx.Client(base_url="http://127.0.0.1:8002", timeout=35, trust_env=False) as client:
    def get(path):
        return client.get(path).raise_for_status().json()

    assert client.get("http://127.0.0.1:8503/_stcore/health").text.strip() == "ok"
    assert get("/health")["database"] == "postgresql"
    assert client.get("/stocks").status_code == 401
    token = client.post("/auth/login", json={"username": "admin", "password": os.environ["ADMIN_PASSWORD"]}).raise_for_status().json()["token"]
    client.headers["Authorization"] = "Bearer " + token
    dashboard = get("/dashboard")
    olist = dashboard["source"] == [{"source": "olist"}]
    pieces = dashboard["source"] == [{"source": "pieces"}]
    if pieces:
        products = get("/products")
        assert len({p["reference"] for p in products}) == 55
        assert dashboard["units"] == 7532 and dashboard["stores"] == 13
    elif olist:
        assert sum(r["units"] for r in dashboard["archive"]) == 4140
        assert dashboard["units"] == 1026
    else:
        assert dashboard["source"] == [{"source": "auto"}]
    stocks = get("/stocks")
    assert len(stocks) == (109 if pieces else 37 if olist else 36) and all(r["name"] for r in stocks)
    assert len(get("/metrics")["families"]) == (48 if pieces else 4 if olist else 20)
    demand = Counter()
    for horizon in (7, 14):
        for stock in stocks:
            rows = get(f"/forecasts?store={stock['store']}&item={stock['item']}&horizon={horizon}")
            future = [r for r in rows if r["actual"] is None]
            assert len(future) == horizon and all(r["predicted"] >= 0 for r in future)
            demand[horizon] += len(future)
    report = get("/monitoring")
    print("Prévisions", dict(demand), "Ventes", report["events"], "Alertes", dashboard["alerts"])
    print("Services", report["services"])
    sales = Counter()
    for row in report["recent"]:
        sales[row["store"], row["item"]] += row["units"]
    if sum(e["count"] for e in report["events"] if e["source"] == "simulation") <= 30:
        for stock in stocks:
            s, i = stock["store"], stock["item"]
            assert stock["quantity"] == (s * i % 10) * 9 - sales[s, i]
        print("Stocks rapprochés avec les ventes de caisse", sum(sales.values()))
