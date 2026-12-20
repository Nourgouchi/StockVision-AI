"""Build a Superset dashboard import bundle without embedding database secrets."""
import json
import sys
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

DB = "2a162705-bc96-4ee0-a494-5b9495d59d56"
DATASET = "e3ebcddd-a913-4b2f-8bd1-a0477886fef7"
CHART = "8336847e-00a0-48d2-a4da-60b39ccec139"
DASHBOARD = "bc4ce17a-c621-40b1-bfa2-282159d6f63b"


def build(destination):
    sql = Path(__file__).with_name("analytics.sql").read_text(encoding="utf-8").rstrip().removesuffix(";")
    assets = {
        "metadata.yaml": {"version": "1.0.0", "type": "Dashboard"},
        "databases/stockvision.yaml": {
            "database_name": "StockVision", "sqlalchemy_uri": "postgresql+psycopg2://stockvision@postgres:5432/stockvision",
            "uuid": DB, "version": "1.0.0", "expose_in_sqllab": True, "allow_csv_upload": False, "extra": {},
        },
        "datasets/stockvision/ventes.yaml": {
            "table_name": "ventes_journalieres", "uuid": DATASET, "database_uuid": DB, "version": "1.0.0",
            "schema": "public", "sql": sql, "main_dttm_col": "day",
            "columns": [
                {"column_name": "day", "type": "DATE", "is_dttm": True, "groupby": True, "filterable": True},
                {"column_name": "store", "type": "INTEGER", "groupby": True, "filterable": True},
                {"column_name": "family", "type": "VARCHAR", "groupby": True, "filterable": True},
                {"column_name": "historical_units", "type": "FLOAT"},
                {"column_name": "simulated_units", "type": "FLOAT"},
            ],
            "metrics": [
                {"metric_name": "ventes_historiques", "expression": "SUM(historical_units)"},
                {"metric_name": "ventes_simulees", "expression": "SUM(simulated_units)"},
            ],
        },
        "charts/ventes.yaml": {
            "slice_name": "Ventes par magasin et famille", "viz_type": "table",
            "uuid": CHART, "dataset_uuid": DATASET, "version": "1.0.0",
            "params": {"viz_type": "table", "query_mode": "aggregate", "groupby": ["store", "family"],
                       "metrics": ["ventes_historiques", "ventes_simulees"], "row_limit": 1000},
        },
        "dashboards/stockvision.yaml": {
            "dashboard_title": "StockVision · Ventes par magasin", "slug": "stockvision-ventes",
            "uuid": DASHBOARD, "version": "1.0.0", "published": True, "metadata": {},
            "position": {
                "DASHBOARD_VERSION_KEY": "v2",
                "ROOT_ID": {"type": "ROOT", "id": "ROOT_ID", "children": ["GRID_ID"]},
                "GRID_ID": {"type": "GRID", "id": "GRID_ID", "children": ["ROW-stockvision"], "parents": ["ROOT_ID"]},
                "ROW-stockvision": {"type": "ROW", "id": "ROW-stockvision", "children": ["CHART-stockvision"],
                                    "parents": ["ROOT_ID", "GRID_ID"], "meta": {"background": "BACKGROUND_TRANSPARENT"}},
                "CHART-stockvision": {"type": "CHART", "id": "CHART-stockvision", "children": [],
                                      "parents": ["ROOT_ID", "GRID_ID", "ROW-stockvision"],
                                      "meta": {"chartId": 1, "uuid": CHART, "width": 12, "height": 60}},
            },
        },
    }
    destination = Path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    with ZipFile(destination, "w", ZIP_DEFLATED) as bundle:
        for name, data in assets.items():
            bundle.writestr(f"stockvision/{name}", json.dumps(data, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    build(sys.argv[1])

