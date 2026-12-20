"""Blocking checks shared by Spark, SQL and Airflow."""
import math
import sys

from sqlalchemy import text

from stockvision import db


def publish(rows):
    fields = "store,item,day,historical_units,simulated_units,units"
    if not rows:
        raise ValueError("Gold vide")
    with db.engine.begin() as conn:
        if conn.dialect.name == "postgresql":
            conn.execute(text("LOCK TABLE gold_daily IN EXCLUSIVE MODE"))
        conn.execute(text("DELETE FROM gold_daily"))
        conn.execute(text(f"INSERT INTO gold_daily ({fields}) VALUES "
                          "(:store,:item,:day,:historical_units,:simulated_units,:units)"), rows)
        reconcile(conn)


def reconcile(conn):
    rows = conn.execute(text("""
        SELECT g.units,g.simulated_units,g.historical_units,
               s.units,s.simulated_units,s.historical_units
        FROM gold_daily g LEFT JOIN sales_daily s
        ON s.item=g.item AND s.store=g.store AND s.day=g.day"""))
    count = 0
    for row in rows:
        count += 1
        if any(a is None or b is None or not math.isfinite(a) or
               not math.isclose(a,b,abs_tol=1e-7) for a,b in zip(row[:3],row[3:])):
            raise ValueError("Écart entre Gold et SQL")
    if not count or count != conn.scalar(text("SELECT count(*) FROM sales_daily")):
        raise ValueError("Clés manquantes entre SQL et Gold")
    return count


def check_models():
    metrics = db.query("SELECT * FROM metrics")
    expected = {(h,m) for h in (7,14) for m in ("baseline","random_forest")}
    if not expected.issubset({(r["horizon"], r["model"]) for r in metrics}):
        raise ValueError("Évaluation incomplète")
    for row in metrics:
        for k in ("mae","rmse","wape"):
            if k == "wape" and row[k] is None:
                continue
            if not math.isfinite(row[k]) or row[k] < 0:
                raise ValueError("Métrique invalide")
    future = db.query("SELECT horizon,predicted FROM forecasts WHERE actual IS NULL")
    if {r["horizon"] for r in future} != {7,14} or any(
            not math.isfinite(r["predicted"]) or r["predicted"] < 0 for r in future):
        raise ValueError("Prévisions invalides")
    return len(future)


if __name__ == "__main__":
    if sys.argv[1] == "preflight":
        db.init()
        print(db.query("SELECT COUNT(*) AS sources FROM sales_events"))
    elif sys.argv[1] == "reconcile":
        with db.engine.connect() as connection:
            print(reconcile(connection))
    elif sys.argv[1] == "models":
        print(check_models())
    else:
        raise SystemExit("Contrôle inconnu")
