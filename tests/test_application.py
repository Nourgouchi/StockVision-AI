from datetime import date
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from streamlit.testing.v1 import AppTest

from stockvision import api, business, db, pipeline
from stockvision.dataset import demo
from stockvision.ml import scores, training_rows


@pytest.fixture
def instance(tmp_path, monkeypatch):
    engine = create_engine(f"sqlite:///{tmp_path / 'test.db'}")
    for module in (api, business, db, pipeline):
        monkeypatch.setattr(module, "engine", engine)
    monkeypatch.setenv("APP_SECRET", "test-key-not-for-use-outside-tests" * 2)
    monkeypatch.setenv("ADMIN_PASSWORD", "test-password-only")
    with TestClient(api.app) as client:
        yield client
    engine.dispose()


def headers(client, username="admin", password="test-password-only"):
    result = client.post("/auth/login", json=dict(username=username, password=password))
    assert result.status_code == 200
    return {"Authorization": "Bearer " + result.json()["token"]}


def test_api_roles_and_decisions(instance):
    assert instance.get("/health").json() == {"status": "up", "database": "sqlite"}
    assert instance.get("/stocks").status_code == 401
    assert instance.post("/auth/login", json={"username": "admin", "password": "wrong"}).status_code == 401
    assert pipeline.batch() == 3600
    assert pipeline.batch() == 0
    pipeline.refresh()
    admin = headers(instance)
    for role in ("analyste", "gestionnaire"):
        response = instance.post("/users", headers=admin, json=dict(username=role, role=role, password="test-password-only"))
        assert response.status_code == 201
    analyst = headers(instance, "analyste")
    manager = headers(instance, "gestionnaire")
    assert instance.get("/users", headers=manager).status_code == 403
    recs = instance.get("/recommendations", headers=analyst).json()
    url = f"/recommendations/{recs[0]['id']}/decision"
    assert instance.post(url, headers=analyst, json={"status": "accepted"}).status_code == 403
    assert instance.post(url, headers=manager, json={"status": "accepted"}).status_code == 200
    assert instance.post(url, headers=manager, json={"status": "rejected"}).status_code == 409
    assert instance.post(f"/recommendations/{recs[1]['id']}/decision", headers=manager,
                         json={"status": "rejected"}).status_code == 200
    dashboard = instance.get("/dashboard", headers=analyst).json()
    assert (dashboard["stores"], dashboard["products"], dashboard["acceptance"]) == (3, 8, 0.5)
    assert instance.get("/forecasts?store=1&item=1&horizon=14", headers=analyst).json() == []
    assert instance.get("/monitoring", headers=analyst).json()["events"] == [{"source": "demo", "count": 3600}]


def test_inventory_event_is_atomic_and_idempotent(instance):
    pipeline.batch()
    event = dict(event_id="replay:one", store=1, item=1, day="2025-05-31",
                 units=2, promotion=0, source="simulation")
    with db.engine.begin() as conn:
        assert business.ingest(conn, [event]) == 1
        assert business.ingest(conn, [event]) == 0
    assert db.query("SELECT quantity FROM inventory WHERE store=1 AND item=1")[0]["quantity"] == 7
    with pytest.raises(ValueError), db.engine.begin() as conn:
        business.ingest(conn, [dict(event, units=8, event_id="replay:two")])
    assert db.query("SELECT event_id FROM sales_events WHERE source='simulation'") == [{"event_id": "replay:one"}]
    assert db.query("SELECT simulated_units FROM sales_daily WHERE day='2025-05-31'") == [{"simulated_units": 2}]


def test_stockout_simulation_counts_only_orders_arriving_in_time():
    inventory = [
        dict(store=1, item=item, lead_days=2, quantity=qty, daily_demand=10, coverage_days=qty / 10)
        for item, qty in [(1, 20), (2, 10), (3, 20), (4, 90)]
    ]
    decisions = [dict(store=1, item=item, quantity=90, status=status)
                 for item, status in [(1, "accepted"), (2, "accepted"), (3, "rejected")]]
    assert business.simulated_stockouts(inventory, decisions) == {
        "at_risk": 3, "avoided": 1, "rate": 1 / 3,
    }


@pytest.mark.parametrize("horizon", [7, 14])
def test_no_target_overlap(horizon):
    rows = list(training_rows(list(demo()), {date(2025, 5, 27)}, horizon))
    training = [row for row in rows if row["split"] == "train"]
    testing = [row for row in rows if row["split"] == "test"]
    future = [row for row in rows if row["split"] == "future"]
    assert max(row["day"] for row in training) < min(row["day"] for row in testing)
    assert max(row["day"] for row in testing) < min(row["day"] for row in future)
    assert all(row["actual"] is None for row in future)
    assert scores([{"actual": 0, "baseline": 2}], "baseline") == {"mae": 2, "rmse": 2, "wape": None}


def test_streamlit_login_and_dashboard(instance, monkeypatch):
    pipeline.batch()

    def request(method, url, *, timeout, **kwargs):
        return instance.request(method, httpx.URL(url).path, **kwargs)

    monkeypatch.setattr(httpx, "request", request)
    app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "streamlit_app.py"), default_timeout=45)
    app.run()
    assert not app.exception
    app.text_input[0].input("admin")
    app.text_input[1].input("test-password-only")
    app.button[0].click().run()
    assert not app.exception
    assert app.session_state["session"]["role"] == "administrateur"
    assert any("Administration" in m.value for m in app.markdown)
    assert {metric.label: metric.value for metric in app.metric}["Comptes actifs"] == "1"
    overview = AppTest.from_string("from stockvision import ui; ui.dashboard()")
    overview.session_state["session"] = app.session_state["session"]
    overview.run()
    assert not overview.exception
    assert {metric.label: metric.value for metric in overview.metric}["Produits"] == "8"


@pytest.mark.parametrize(("view", "title"), [
    ("inventory", "Gestion des stocks"),
    ("forecasts", "Prévisions IA"),
    ("replenish", "Réapprovisionnement"),
    ("monitoring", "Monitoring Big Data"),
])
def test_streamlit_data_pages(instance, monkeypatch, view, title):
    pipeline.batch()
    pipeline.refresh()
    session = instance.post("/auth/login", json=dict(username="admin", password="test-password-only")).json()

    def request(method, url, *, timeout, **kwargs):
        return instance.request(method, httpx.URL(url).path, **kwargs)

    monkeypatch.setattr(httpx, "request", request)
    app = AppTest.from_string(f"from stockvision.ui import {view}\n{view}()", default_timeout=45)
    app.session_state["session"] = session
    app.run()
    assert not app.exception
    assert app.title[0].value == title
    if view == "replenish":
        next(button for button in app.button if button.label == "Accepter").click().run()
        assert not app.exception
        assert db.query("SELECT COUNT(*) AS n FROM recommendations WHERE status='accepted'")[0]["n"] == 1


def test_automotive(instance):
    assert pipeline.batch(auto=True) == 26280
    assert pipeline.batch(auto=True) == 0
    with pytest.raises(ValueError):
        pipeline.batch()
    rows = instance.get("/stocks", headers=headers(instance)).json()
    assert len(rows) == 36
    assert len({r["family"] for r in rows}) == 5
    assert {r["city"] for r in rows} == {"Casablanca", "Rabat", "Marrakech"}
    assert rows[0]["name"] == "Pare-soleil pliable"


def test_csv_auto(instance, tmp_path):
    file = tmp_path / "sales.csv"
    header = "date,store,item,units,promotion\n"
    row = "2025-01-01,2,101,5,1\n"
    for bad in (row, row.replace(",5,", ",-1,"), row.replace("101", "999")):
        file.write_text(header + row + bad)
        with pytest.raises(ValueError):
            pipeline.import_auto(file)
        assert not db.query("SELECT * FROM sales_events")
    file.write_text(header + row)
    assert pipeline.import_auto(file) == 1
    assert pipeline.import_auto(file) == 0
    assert pipeline.stocks()[0]["city"] == "Rabat"
    file.write_text(header + row.replace(",5,", ",6,"))
    with pytest.raises(ValueError):
        pipeline.import_auto(file)
    with pytest.raises(ValueError):
        pipeline.batch(auto=True)


def test_seed_auto(instance):
    from stockvision.seed_auto import seed
    seed()
    pipeline.replay(1, 0)
    before = pipeline.stocks()
    seed()
    assert before == pipeline.stocks()
    assert db.query("SELECT COUNT(*) AS n FROM forecasts WHERE actual IS NULL")[0]["n"] == 756


def test_period_metrics(instance):
    from stockvision.seed_auto import seed
    seed()
    results = instance.get("/metrics", headers=headers(instance)).json()["periods"]
    assert len(results) == 40
    for h in (7, 14):
        group = [r for r in results if r["horizon"] == h]
        assert len({r["start"] for r in group}) == 2
        assert {r["model"] for r in group} == {"baseline", "random_forest"}
        for row in group:
            assert (date.fromisoformat(row["end"]) - date.fromisoformat(row["start"])).days == h - 1
            assert row["rmse"] >= row["mae"] >= 0
    first = results[0]
    data = db.query("""SELECT f.predicted,f.actual FROM forecasts f JOIN products p ON p.item=f.item
                       WHERE p.family=:family AND f.day BETWEEN :start AND :end AND f.horizon=:horizon
                       AND f.actual IS NOT NULL""", **first)
    assert first["wape"] == pytest.approx(scores(data, "predicted")["wape"])


def test_gold_actor(monkeypatch):
    from stockvision.spark_jobs import decision_export_row
    row = dict(actor="gestionnaire-test", decided_at="2026-12-01")
    monkeypatch.setenv("APP_SECRET", "x" * 40)
    alias = decision_export_row(row)["actor"]
    assert len(alias) == 64 and alias == decision_export_row(row)["actor"]
    assert row["actor"] == "gestionnaire-test"
    monkeypatch.setenv("APP_SECRET", "y" * 40)
    assert alias != decision_export_row(row)["actor"]
    monkeypatch.delenv("APP_SECRET")
    with pytest.raises(ValueError):
        decision_export_row(row)


def test_olist_selection_excludes_holdout():
    from stockvision.olist import select_history
    rows = [
        dict(store=1, item=11, day="2018-01-01", units=10),
        dict(store=1, item=12, day="2018-01-01", units=9),
        dict(store=1, item=12, day="2018-08-28", units=50),
        dict(store=1, item=11, day="2018-08-27", units=1),
    ]
    selected = list(select_history(rows))
    assert {r["item"] for r in selected} == {11}
    assert selected[-1]["day"] == "2018-08-28" and selected[-1]["units"] == 0
    assert sum(r["units"] for r in selected) == 11


def test_olist_archive(instance):
    from stockvision import olist
    archive = Path("data/local/olist.zip")
    if not archive.exists():
        pytest.skip("Olist archive not downloaded")
    from unittest.mock import patch
    with patch.object(olist, "engine", db.engine):
        olist.load(archive)
        olist.load(archive)
    dashboard = instance.get("/dashboard", headers=headers(instance)).json()
    assert sum(r["units"] for r in dashboard["archive"]) == 4140
    assert (dashboard["stores"], dashboard["products"], dashboard["units"]) == (20, 37, 1026)
    assert len(pipeline.stocks()) == 37
    with pytest.raises(ValueError):
        pipeline.batch(auto=True)


def test_user_lifecycle(instance):
    admin = headers(instance)
    for role in ("analyste", "gestionnaire"):
        payload = dict(username=role, role=role, password="test-password-only")
        assert instance.post("/users", json=payload, headers=admin).status_code == 201
        assert instance.post("/users", json=payload, headers=admin).status_code == 409
        token = headers(instance, role)
        assert instance.get("/audit", headers=token).status_code == 403
        assert instance.patch("/users/admin", headers=token, json={"enabled": False}).status_code == 403
    assert instance.patch("/users/admin", headers=admin, json={"enabled": False}).status_code == 409
    url = "/users/analyste"
    old = headers(instance, "analyste")
    assert instance.patch(url, headers=admin, json={"enabled": False}).status_code == 200
    assert instance.get("/stocks", headers=old).status_code == 401
    assert instance.post("/auth/login", json=dict(username="analyste",password="test-password-only")).status_code == 401
    assert instance.patch(url, headers=admin, json={"enabled": True, "role": "gestionnaire"}).status_code == 200
    assert instance.get("/stocks", headers=old).status_code == 401
    token = headers(instance, "analyste")
    assert instance.post("/recommendations/refresh", headers=token).status_code == 200
    assert instance.patch(url, headers=admin, json={"password": "updated-password"}).status_code == 200
    assert instance.get("/stocks", headers=token).status_code == 401
    assert headers(instance, "analyste", "updated-password")
    assert "updated-password" not in instance.get("/audit", headers=admin).text
    assert "password" not in instance.get("/users", headers=admin).text


def test_administration_screen(instance, monkeypatch):
    def proxy(method, url, *, timeout, **kwargs):
        return instance.request(method, httpx.URL(url).path, **kwargs)
    monkeypatch.setattr(httpx, "request", proxy)
    app = AppTest.from_string("from stockvision.ui import accounts\naccounts()", default_timeout=30)
    app.session_state["session"] = instance.post("/auth/login", json=dict(username="admin",password="test-password-only")).json()
    app.run()
    assert not app.exception
    app.text_input[0].input("testaccount")
    for field in app.text_input[1:]:
        field.input("account-test-password")
    app.button[0].click().run()
    assert not app.exception
    assert headers(instance, "testaccount", "account-test-password")
    next(x for x in app.selectbox if x.label == "État").select("Suspendu")
    next(x for x in app.button if x.label == "Enregistrer les modifications").click().run()
    assert not app.exception
    assert instance.post("/auth/login", json=dict(username="testaccount",password="account-test-password")).status_code == 401


def test_mfcs_catalogue(instance):
    from stockvision import pieces
    if not pieces.DATA.exists():
        pytest.skip("Sélection MFCS absente")
    pieces.load()
    pieces.load()
    auth = headers(instance)
    parts = instance.get("/products", headers=auth).json()
    assert len(parts) == len({p["reference"] for p in parts}) == 55
    assert len({p["family"] for p in parts}) == 12
    assert next(p["name"] for p in parts if p["reference"] == "1CSA2PI718900I99") == "Filtre à huile"
    assert all(p["name"] and p["original_label"] for p in parts)
    rows = instance.get("/stocks", headers=auth).json()
    assert len(rows) == 109 and all(r["reference"] for r in rows)
    dash = instance.get("/dashboard", headers=auth).json()
    assert dash["units"] == 7532 and dash["stores"] == 13 and len(dash["trend"]) == 366
    with pytest.raises(ValueError):
        pipeline.batch(auto=True)


def test_privacy_catalog_and_retention(instance):
    from stockvision.governance import retention
    from sqlalchemy import text
    admin = headers(instance)
    assert instance.get("/catalog").status_code == 401
    instance.post("/users", headers=admin, json=dict(username="lea", role="analyste", password="test-password-only"))
    user = headers(instance,"lea")
    assert instance.get("/privacy/retention", headers=user).status_code == 403
    rows = instance.get("/catalog", headers=user).json()
    assert {"gold/sales", "gold_daily", "bronze/kafka"} <= {r["asset"] for r in rows}
    assert not {"audit", "account_access", "users"} & {r["asset"] for r in rows}
    assert "password_hash" not in instance.get("/catalog", headers=admin).text
    with db.engine.begin() as conn:
        conn.execute(text("INSERT INTO audit VALUES ('old','admin','test','old','2000-01-01')"))
        conn.execute(text("INSERT INTO recommendations VALUES ('x',1,1,1,'normal','accepted','admin','2000-01-01')"))
    assert instance.get("/recommendations",headers=user).json()[0]["actor"] is None
    personal = instance.get("/privacy/me?username=admin", headers=user).json()
    assert personal["account"] == [{"username":"lea","role":"analyste"}]
    assert personal["decisions"] == []
    assert instance.get("/privacy/retention",headers=admin).json() == {"audit":1,"decisions":1}
    assert retention(True) == {"audit":1,"decisions":1}
    assert retention() == {"audit":0,"decisions":0}
    assert db.query("SELECT actor FROM recommendations")[0]["actor"] is None


def test_atomic_gold(instance):
    from stockvision.controls import publish, check_models
    from sqlalchemy import text
    with pytest.raises(ValueError):
        check_models()
    with db.engine.begin() as conn:
        conn.execute(text("INSERT INTO sales_events VALUES ('a',1,1,'2025-01-01',5,0,'demo',CURRENT_TIMESTAMP)"))
    rows = db.query("SELECT * FROM sales_daily")
    publish(rows)
    with pytest.raises(ValueError):
        publish([dict(rows[0],units=99)])
    assert db.query("SELECT units FROM gold_daily")[0]["units"] == 5
    with db.engine.begin() as conn:
        conn.execute(text("INSERT INTO sales_events VALUES ('b',1,1,'2025-01-01',1,0,'simulation',CURRENT_TIMESTAMP)"))
    assert db.query("SELECT units FROM reporting_daily")[0]["units"] == 6
