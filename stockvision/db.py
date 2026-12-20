import os
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import create_engine, text

load_dotenv()
Path("data/local").mkdir(parents=True, exist_ok=True)
engine = create_engine(os.getenv("DATABASE_URL") or "sqlite:///data/local/stockvision.db",
                       pool_pre_ping=True)

SCHEMA = (
    """CREATE TABLE IF NOT EXISTS users (
       username VARCHAR(80) PRIMARY KEY, password_hash TEXT NOT NULL, role VARCHAR(20) NOT NULL)""",
    """CREATE TABLE IF NOT EXISTS account_access (
       username VARCHAR(80) PRIMARY KEY REFERENCES users(username),
       enabled INTEGER NOT NULL DEFAULT 1, revision INTEGER NOT NULL DEFAULT 0)""",
    """CREATE TABLE IF NOT EXISTS sales_events (
       event_id VARCHAR(120) PRIMARY KEY, store INTEGER NOT NULL, item INTEGER NOT NULL,
       day DATE NOT NULL, units DOUBLE PRECISION NOT NULL CHECK (units >= 0),
       promotion INTEGER NOT NULL, source VARCHAR(30) NOT NULL, received_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)""",
    """CREATE TABLE IF NOT EXISTS inventory (
       store INTEGER NOT NULL, item INTEGER NOT NULL, quantity DOUBLE PRECISION NOT NULL,
       lead_days INTEGER NOT NULL, PRIMARY KEY (store, item))""",
    """CREATE TABLE IF NOT EXISTS forecasts (
       store INTEGER NOT NULL, item INTEGER NOT NULL, origin DATE NOT NULL, day DATE NOT NULL,
       horizon INTEGER NOT NULL, predicted DOUBLE PRECISION NOT NULL,
       actual DOUBLE PRECISION, baseline DOUBLE PRECISION, PRIMARY KEY (store, item, origin, day, horizon))""",
    """CREATE TABLE IF NOT EXISTS metrics (
       horizon INTEGER NOT NULL, model VARCHAR(30) NOT NULL, mae DOUBLE PRECISION NOT NULL,
       rmse DOUBLE PRECISION NOT NULL, wape DOUBLE PRECISION, PRIMARY KEY (horizon, model))""",
    """CREATE TABLE IF NOT EXISTS family_metrics (
       family VARCHAR(80) NOT NULL, horizon INTEGER NOT NULL, model VARCHAR(30) NOT NULL,
       mae DOUBLE PRECISION NOT NULL, rmse DOUBLE PRECISION NOT NULL, wape DOUBLE PRECISION,
       PRIMARY KEY (family,horizon,model))""",
    """CREATE TABLE IF NOT EXISTS part_details (
       item INTEGER PRIMARY KEY, reference VARCHAR(80) UNIQUE NOT NULL, original_label TEXT NOT NULL)""",
    """CREATE TABLE IF NOT EXISTS product_names (item INTEGER PRIMARY KEY, name VARCHAR(120) NOT NULL)""",
    """CREATE TABLE IF NOT EXISTS products (item INTEGER PRIMARY KEY, family VARCHAR(80) NOT NULL)""",
    """CREATE TABLE IF NOT EXISTS stores (store INTEGER PRIMARY KEY, city VARCHAR(80) NOT NULL)""",
    """CREATE TABLE IF NOT EXISTS holidays (day DATE PRIMARY KEY)""",
    """CREATE TABLE IF NOT EXISTS recommendations (
       id VARCHAR(120) PRIMARY KEY, store INTEGER NOT NULL, item INTEGER NOT NULL,
       quantity INTEGER NOT NULL, priority VARCHAR(20) NOT NULL, status VARCHAR(20) NOT NULL,
       actor VARCHAR(80), decided_at TIMESTAMP)""",
    """CREATE TABLE IF NOT EXISTS audit (
       id VARCHAR(36) PRIMARY KEY, actor VARCHAR(80) NOT NULL, action VARCHAR(40) NOT NULL,
       target TEXT NOT NULL, created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)""",
    """CREATE TABLE IF NOT EXISTS pipeline_runs (
       id VARCHAR(36) PRIMARY KEY, stage VARCHAR(40) NOT NULL, status VARCHAR(20) NOT NULL,
       records INTEGER NOT NULL, created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)""",
    "CREATE INDEX IF NOT EXISTS sales_day_idx ON sales_events(day)",
    "CREATE INDEX IF NOT EXISTS sales_pair_idx ON sales_events(store, item, day)",
    """CREATE VIEW IF NOT EXISTS sales_daily AS
       SELECT store,item,day,SUM(CASE WHEN source <> 'simulation' THEN units ELSE 0 END) AS historical_units,
       SUM(CASE WHEN source = 'simulation' THEN units ELSE 0 END) AS simulated_units,
       SUM(units) AS units,MAX(promotion) AS promotion
       FROM sales_events GROUP BY store,item,day""",
    """CREATE TABLE IF NOT EXISTS gold_daily (
       store INTEGER NOT NULL, item INTEGER NOT NULL, day DATE NOT NULL,
       historical_units DOUBLE PRECISION NOT NULL, simulated_units DOUBLE PRECISION NOT NULL,
       units DOUBLE PRECISION NOT NULL, PRIMARY KEY(store,item,day))""",
    """CREATE VIEW IF NOT EXISTS reporting_daily AS
       WITH live AS (SELECT store,item,day,historical_units,simulated_units,units FROM sales_daily),
       valid AS (SELECT 1 AS ok WHERE NOT EXISTS (SELECT * FROM live EXCEPT SELECT * FROM gold_daily)
                 AND NOT EXISTS (SELECT * FROM gold_daily EXCEPT SELECT * FROM live))
       SELECT * FROM gold_daily WHERE EXISTS (SELECT 1 FROM valid)
       UNION ALL SELECT * FROM live WHERE NOT EXISTS (SELECT 1 FROM valid)""",
)


def init():
    with engine.begin() as conn:
        for statement in SCHEMA:
            if engine.dialect.name == "postgresql" and statement.startswith("CREATE VIEW"):
                statement = statement.replace("CREATE VIEW IF NOT EXISTS", "CREATE OR REPLACE VIEW")
            conn.execute(text(statement))


def query(sql, **params):
    with engine.connect() as conn:
        return [dict(row) for row in conn.execute(text(sql), params).mappings()]

