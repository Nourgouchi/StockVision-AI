"""Provision the local Superset dashboard using the environment, never a saved password."""
import json
import os
from pathlib import Path
import sys
import time

import httpx
from dotenv import load_dotenv

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root))
from infra.superset.dashboard import build

load_dotenv(root / ".env")
bundle = root / "artifacts/stockvision-superset.zip"
build(bundle)
with httpx.Client(base_url="http://127.0.0.1:8088", timeout=60, trust_env=False) as c:
    for _ in range(60):
        try:
            if c.get("/health").is_success:
                break
        except httpx.RequestError:
            pass
        time.sleep(3)
    else:
        raise RuntimeError("Superset indisponible")
    token = c.post("/api/v1/security/login", json={
        "username": "admin", "password": os.environ["SUPERSET_ADMIN_PASSWORD"],
        "provider": "db", "refresh": True}).raise_for_status().json()["access_token"]
    c.headers["Authorization"] = "Bearer " + token
    c.headers["X-CSRFToken"] = c.get("/api/v1/security/csrf_token/").raise_for_status().json()["result"]
    if not c.get("/api/v1/dashboard/stockvision-ventes").is_success:
        res = c.post("/api/v1/dashboard/import/", files={"formData": (bundle.name, bundle.read_bytes(), "application/zip")},
                     data={"overwrite": "false", "passwords": json.dumps({
                         "databases/stockvision.yaml": os.environ["POSTGRES_PASSWORD"]})})
        if not res.is_success:
            print(res.text.replace(os.environ["POSTGRES_PASSWORD"], "***")[:500])
            res.raise_for_status()
    board = c.get("/api/v1/dashboard/stockvision-ventes").raise_for_status().json()["result"]
    print(board["dashboard_title"], board["url"])

    chart = c.get(f"/api/v1/dashboard/{board['id']}/charts").raise_for_status().json()["result"][0]
    dataset_id = chart["form_data"]["datasource"].split("__")[0]
    response = c.post("/api/v1/chart/data", json={
        "datasource": {"id": int(dataset_id), "type": "table"},
        "queries": [{"columns": ["store", "family"], "metrics": ["ventes_historiques", "ventes_simulees"],
                     "row_limit": 100}], "result_format": "json", "result_type": "full"})
    rows = response.raise_for_status().json()["result"][0]["data"]
    assert rows and all('ventes_historiques' in r for r in rows)
    print("Groupes magasin / famille", len(rows))
