"""Train and evaluate two direct, daily-demand Random Forest models."""
import argparse
import csv
import math
import os
import tempfile
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path

from sqlalchemy import text

from stockvision.db import engine, query
from stockvision.pipeline import refresh, run_record

FEATURES = ["store", "item", "step", "weekday", "month", "holiday", "lag1",
            "lag7", "lag14", "mean7", "mean28", "promo7"]


def training_rows(history, holidays, horizon):
    grouped = defaultdict(dict)
    for row in history:
        day = date.fromisoformat(str(row["day"]))
        grouped[row["store"], row["item"]][day] = (row["units"], row["promotion"])
    cutoff = max(day for series in grouped.values() for day in series)
    boundary = cutoff - timedelta(days=2 * horizon)
    for (store, item), series in grouped.items():
        first = min(series)
        units = lambda day: series.get(day, (0, 0))[0]
        origin = first + timedelta(days=27)
        while origin <= cutoff:
            test = origin in (boundary, boundary + timedelta(days=horizon))
            train = origin + timedelta(days=horizon) <= boundary and (origin - first).days % 7 == 0
            if train or test or origin == cutoff:
                lags = [units(origin - timedelta(days=i)) for i in range(28)]
                prep = sum(series.get(origin - timedelta(days=i), (0, 0))[1] for i in range(7))
                for step in range(1, horizon + 1):
                    target = origin + timedelta(days=step)
                    yield dict(store=store, item=item, origin=str(origin), day=str(target),
                               split="train" if train else "test" if test else "future",
                               step=step, weekday=target.weekday(), month=target.month,
                               holiday=int(target in holidays), lag1=lags[0], lag7=lags[6], lag14=lags[13],
                               mean7=sum(lags[:7]) / 7, mean28=sum(lags) / 28, promo7=prep,
                               actual=units(target) if target <= cutoff else None,
                               baseline=lags[6 - ((step - 1) % 7)])
            origin += timedelta(days=1)


def scores(rows, column):
    errors = [abs(row[column] - row["actual"]) for row in rows]
    total = sum(abs(row["actual"]) for row in rows)
    return dict(mae=sum(errors) / len(rows),
                rmse=math.sqrt(sum(error ** 2 for error in errors) / len(rows)),
                wape=100 * sum(errors) / total if total else None)


def train(output, persist_model=True):
    import mlflow
    from pyspark.ml.feature import VectorAssembler
    from pyspark.ml.regression import RandomForestRegressionModel, RandomForestRegressor
    from stockvision.spark_jobs import session

    output = Path(output).resolve()
    output.mkdir(parents=True, exist_ok=True)
    use_gold = bool(os.getenv("LAKEHOUSE_DIR"))
    if not query("SELECT 1 FROM sales_events WHERE source <> 'simulation' LIMIT 1"):
        raise ValueError("Charger un historique avant l'entraînement")
    if not use_gold:
        history = query("""SELECT store,item,day,SUM(units) AS units,MAX(promotion) AS promotion
                           FROM sales_events WHERE source <> 'simulation' GROUP BY store,item,day""")
    holidays = {date.fromisoformat(str(row["day"])) for row in query("SELECT day FROM holidays")}
    families = {row["item"]: row["family"] for row in query("SELECT * FROM products")}
    source = query("SELECT DISTINCT source FROM sales_events WHERE source <> 'simulation'")[0]["source"]
    mlflow.set_tracking_uri(os.getenv("MLFLOW_TRACKING_URI") or f"sqlite:///{(output / 'mlflow.db').as_posix()}")
    mlflow.set_experiment("StockVision AI")
    spark = session("StockVision ML", delta=use_gold)
    forecasts, metrics, family_metrics = [], [], []
    try:
        if use_gold:
            from stockvision.spark_jobs import table_path
            from stockvision.controls import reconcile
            with engine.connect() as conn:
                reconcile(conn)
            history = [r.asDict() for r in spark.read.format("delta").load(table_path("gold/sales"))
                       .where("promotion IS NOT NULL")
                       .selectExpr("store", "item", "day", "historical_units AS units", "promotion")
                       .toLocalIterator()]
        for horizon in (7, 14):
            rows = list(training_rows(history, holidays, horizon))
            if {row["split"] for row in rows} != {"train", "test", "future"}:
                raise ValueError("Historique insuffisant pour un test chronologique")
            with tempfile.TemporaryDirectory() as folder:
                file = Path(folder) / "features.csv"
                with file.open("w", newline="", encoding="utf-8") as stream:
                    writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
                    writer.writeheader()
                    writer.writerows(rows)
                frame = spark.read.csv(file.as_uri(), header=True, inferSchema=True)
                features = VectorAssembler(inputCols=FEATURES, outputCol="features").transform(frame)
                model = RandomForestRegressor(labelCol="actual", numTrees=24, maxDepth=7, seed=41)
                fitted = model.fit(features.where("split = 'train'"))
                if persist_model:
                    model_path = (output / f"rf-{horizon}").as_uri()
                    fitted.write().overwrite().save(model_path)
                    fitted = RandomForestRegressionModel.load(model_path)
                predicted = fitted.transform(features.where("split <> 'train'"))
                results = [dict(store=r.store, item=r.item, origin=str(r.origin), day=str(r.day),
                                horizon=horizon, predicted=r.prediction, actual=r.actual, baseline=r.baseline)
                           for r in predicted.collect()]
            forecasts.extend(results)
            evaluated = [row for row in results if row["actual"] is not None]
            with mlflow.start_run(run_name=f"{source}-J{horizon}"):
                mlflow.log_params(dict(horizon=horizon, source=source, trees=24, max_depth=7,
                                       seed=41, model_persisted=persist_model))
                for model_name, column in (("random_forest", "predicted"), ("baseline", "baseline")):
                    values = scores(evaluated, column)
                    metrics.append(dict(horizon=horizon, model=model_name, **values))
                    mlflow.log_metrics({f"{model_name}_{k}": v for k, v in values.items() if v is not None})
                    groups = defaultdict(list)
                    for row in evaluated:
                        groups[families[row["item"]]].append(row)
                    for family, group in groups.items():
                        family_metrics.append(dict(family=family, horizon=horizon, model=model_name,
                                                   **scores(group, column)))
    finally:
        spark.stop()
    with engine.begin() as conn:
        for table in ("forecasts", "metrics", "family_metrics"):
            conn.execute(text(f"DELETE FROM {table}"))
        conn.execute(text("INSERT INTO forecasts VALUES (:store,:item,:origin,:day,:horizon,:predicted,:actual,:baseline)"),
                     forecasts)
        conn.execute(text("INSERT INTO metrics VALUES (:horizon,:model,:mae,:rmse,:wape)"), metrics)
        conn.execute(text("INSERT INTO family_metrics VALUES (:family,:horizon,:model,:mae,:rmse,:wape)"), family_metrics)
    run_record("training", len(forecasts))
    refresh()
    return metrics


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", default=os.getenv("MODEL_DIR", "artifacts/models"))
    parser.add_argument("--evaluation-only", action="store_true",
                        help="Publier l’évaluation et les prévisions sans persister le modèle Spark")
    args = parser.parse_args()
    print(train(args.output, persist_model=not args.evaluation_only))
