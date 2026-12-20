"""Spark/Delta batch, decision export and Structured Streaming."""
import argparse
import hmac
import json
import os
import sys
import uuid
from datetime import date, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory

from stockvision.business import ingest
from stockvision.dataset import automotive, demo, favorita
from stockvision.db import engine, init, query
from stockvision.pipeline import check_source, publish_history, refresh, run_record, stocks

SCHEMA = "event_id STRING, store INT, item INT, day STRING, units DOUBLE, promotion INT, source STRING"


def session(name, delta=False, kafka=False):
    from pyspark.sql import SparkSession

    os.environ.setdefault("SPARK_LOCAL_IP", "127.0.0.1")
    os.environ.setdefault("PYSPARK_PYTHON", sys.executable)
    builder = (SparkSession.builder.master(os.getenv("SPARK_MASTER", "local[2]")).appName(name)
               .config("spark.sql.session.timeZone", "UTC")
               .config("spark.driver.memory", "1g").config("spark.sql.shuffle.partitions", "4")
               .config("spark.sql.warehouse.dir", Path("artifacts/warehouse").resolve().as_uri()))
    packages = []
    if kafka:
        packages.append("org.apache.spark:spark-sql-kafka-0-10_2.12:3.5.5")
    if delta:
        if os.getenv("DELTA_JARS"):
            builder = builder.config("spark.jars", os.environ["DELTA_JARS"])
        else:
            packages.append("io.delta:delta-spark_2.12:3.3.2")
        builder = (builder.config("spark.sql.extensions", "io.delta.sql.DeltaSparkSessionExtension")
                   .config("spark.sql.catalog.spark_catalog", "org.apache.spark.sql.delta.catalog.DeltaCatalog"))
    if packages:
        builder = builder.config("spark.jars.packages", ",".join(packages))
    if os.getenv("SPARK_MAVEN_REPOSITORY"):
        builder = builder.config("spark.jars.repositories", os.environ["SPARK_MAVEN_REPOSITORY"])
    return builder.getOrCreate()


def root():
    return Path(os.getenv("LAKEHOUSE_DIR", "artifacts/lakehouse")).resolve()


def table_path(name):
    return (root() / name).as_uri()


def validate(frame, expected_through=None):
    os.environ.setdefault("GX_ANALYTICS_ENABLED", "false")
    import great_expectations as gx
    import pandas as pd

    context = gx.get_context(mode="ephemeral")
    asset = context.data_sources.add_pandas("spark_silver").add_dataframe_asset("sales")
    data = pd.DataFrame([r.asDict() for r in frame.collect()], columns=frame.columns)
    data["day_ordinal"] = data["day"].map(date.toordinal)
    batch = asset.add_batch_definition_whole_dataframe("batch").get_batch(
        batch_parameters={"dataframe": data})
    expectations = [gx.expectations.ExpectColumnValuesToNotBeNull(column=name)
                    for name in ("event_id", "store", "item", "day", "units")]
    expectations += [gx.expectations.ExpectColumnValuesToBeBetween(column="units", min_value=0),
                     gx.expectations.ExpectColumnValuesToBeUnique(column="event_id"),
                     gx.expectations.ExpectColumnMaxToBeBetween(
                         column="day_ordinal", min_value=expected_through.toordinal() if expected_through else None,
                         max_value=date.today().toordinal())]
    return all(batch.validate(expectation).success for expectation in expectations)


def clean_frame(frame):
    from pyspark.sql import functions as f

    return (frame.where("event_id IS NOT NULL AND trim(event_id) <> '' AND source IS NOT NULL AND promotion IN (0,1) AND store > 0 AND item > 0 AND units >= 0 AND units < double('Infinity')")
            .withColumn("day", f.to_date("day")).where("day IS NOT NULL")
            .dropDuplicates(["event_id"]))


def merge(frame, name):
    from delta.tables import DeltaTable

    path = table_path(name)
    if DeltaTable.isDeltaTable(frame.sparkSession, path):
        (DeltaTable.forPath(frame.sparkSession, path).alias("old")
         .merge(frame.alias("new"), "old.event_id = new.event_id")
         .whenNotMatchedInsertAll().execute())
    else:
        frame.write.format("delta").save(path)


def gold(spark):
    silver = spark.read.format("delta").load(table_path("silver/sales"))
    (aggregate_sales(silver).write.format("delta").option("overwriteSchema", "true")
     .mode("overwrite").save(table_path("gold/sales")))


def aggregate_sales(silver):
    from pyspark.sql import functions as f

    return silver.groupBy("store", "item", "day").agg(
        f.sum(f.when(f.col("source") == "simulation", f.col("units")).otherwise(0)).alias("simulated_units"),
        f.sum(f.when(f.col("source") != "simulation", f.col("units")).otherwise(0)).alias("historical_units"),
        f.max(f.when(f.col("source") != "simulation", f.col("promotion"))).alias("promotion"),
        f.sum("units").alias("units"))


def process(frame, streaming=False, expected_through=None):
    if frame.isEmpty():
        return
    merge(frame.dropDuplicates(["event_id"]), "bronze/sales")
    clean = clean_frame(frame)
    if streaming:
        last = query("SELECT MAX(day) AS day FROM sales_events WHERE source <> 'simulation'")[0]["day"]
        if last:
            expected_through = date.fromisoformat(str(last)) + timedelta(days=1)
    if clean.isEmpty() or not validate(clean, expected_through):
        run_record("great_expectations", clean.count(), "failed")
        raise ValueError("Échec Great Expectations avant Silver")
    merge(clean, "silver/sales")
    gold(frame.sparkSession)
    count = clean.count()
    run_record("great_expectations", count)
    run_record("spark_silver_rejected", frame.count() - count)
    if streaming:
        rows = [dict(r.asDict(), day=str(r.day)) for r in clean.collect()]
        with engine.begin() as conn:
            inserted = ingest(conn, rows)
        run_record("stream_spark", inserted)
        refresh()
        inventory_gold(frame.sparkSession)
    return clean


def batch(directory, auto=False, olist=None, pieces=False):
    init()
    if pieces:
        from stockvision.pieces import DATA, history, check_database
        check_database()

    elif olist:
        from stockvision.olist import extract, select_history
        if query("SELECT 1 FROM sales_events WHERE source NOT IN ('olist','simulation') LIMIT 1"):
            raise ValueError("Base Olist dédiée requise")
        events = select_history(extract(olist))
    else:
        check_source(directory, auto)
        events = favorita(directory) if directory else automotive() if auto else demo()
    spark = session("StockVision Batch Delta", delta=True)
    try:
        with TemporaryDirectory() as temp:
            path = Path(temp) / "sales.json"
            batch_id = str(uuid.uuid4())
            if pieces:
                archive(spark.read.format("binaryFile").load(DATA.resolve().as_uri()),
                        "mfcs_files", "mfcs", batch_id)
                events = history()
            with path.open("w", encoding="utf-8") as stream:
                for event in events:
                    stream.write(json.dumps(event) + "\n")
            source = decode_lines(spark.read.text(path.as_uri()), "batch", batch_id)
            # Frozen datasets use their declared cutoff, independent of the replay date.
            cutoff = date(2016, 10, 31) if pieces else date(2018, 8, 28) if olist else date(2017, 7, 31) if directory else date(2026, 12, 13) if auto else date(2025, 5, 30)
            validated = process(source, expected_through=cutoff)
            rows = [] if validated is None else [
                dict(row.asDict(), day=str(row.day)) for row in validated.collect()
            ]
            publish_history(rows, directory, source.count())
            refresh()
            inventory_gold(spark)
    finally:
        spark.stop()


def archive(frame, name, source, batch_id, version=None):
    from pyspark.sql import functions as f

    raw = frame.withColumn("source", f.lit(source)).withColumn("ingested_at", f.current_timestamp())
    if batch_id is not None:
        raw = raw.withColumn("batch_id", f.lit(batch_id))
    writer = raw.write.format("delta").mode("append")
    if version is not None:
        app = os.getenv("BRONZE_STREAM_ID", "stockvision-v1")
        writer = writer.option("txnAppId", app + "-" + name).option("txnVersion", version)
    writer.save(table_path("bronze/" + name))


def decode_lines(frame, source, batch_id, version=None):
    from pyspark.sql import functions as f

    archive(frame.selectExpr("value AS payload"), "events", source, batch_id, version)
    return frame.select(f.from_json("value", SCHEMA).alias("sale")).select("sale.*")


def decode_kafka(data):
    from pyspark.sql import functions as f

    payload = f.col("value").cast("string")
    raw = data.select(f.coalesce(f.get_json_object(payload, "$.payload.after"),
                                 f.get_json_object(payload, "$.after")).alias("after"))
    rows = raw.where("after IS NOT NULL").select(f.from_json("after",
        "id LONG, store_nbr INT, item_nbr INT, sale_date INT, units DOUBLE, onpromotion BOOLEAN").alias("r"))
    return rows.select(f.concat(f.lit("cdc:"), f.col("r.id")).alias("event_id"),
                        f.col("r.store_nbr").alias("store"), f.col("r.item_nbr").alias("item"),
                        f.date_add(f.lit("1970-01-01"), f.col("r.sale_date")).cast("string").alias("day"),
                        f.col("r.units").alias("units"), f.col("r.onpromotion").cast("int").alias("promotion"),
                        f.lit("simulation").alias("source"))


def stream(inbox, brokers):
    from pyspark.sql import functions as f

    init()
    spark = session("StockVision Streaming", delta=True, kafka=bool(brokers))
    try:
        if brokers:
            data = (spark.readStream.format("kafka").option("kafka.bootstrap.servers", brokers)
                    .option("subscribe", "stockvision.public.sales")
                    .option("includeHeaders", "true").option("startingOffsets", "earliest").load())
        else:
            inbox = Path(inbox).resolve()
            inbox.mkdir(parents=True, exist_ok=True)
            data = spark.readStream.text(inbox.as_uri())
        checkpoint = "checkpoints/kafka" if brokers else "checkpoints/inbox"
        def consume(df, number):
            if df.isEmpty():
                return
            if brokers:
                archive(df, "kafka", "debezium", None, number)
                frame = decode_kafka(df)
            else:
                frame = decode_lines(df, "inbox", str(number), number)
            process(frame, streaming=True)

        job = (data.writeStream.foreachBatch(consume)
               .option("checkpointLocation", table_path(checkpoint)).start())
        job.awaitTermination()
    finally:
        spark.stop()


def decision_export_row(row):
    result = dict(row, decided_at=str(row["decided_at"]))
    if row["actor"] is not None:
        secret = os.environ.get("APP_SECRET", "")
        if len(secret) < 32:
            raise ValueError("APP_SECRET requis pour pseudonymiser les décisions")
        result["actor"] = hmac.digest(secret.encode(), ("gold:actor:" + row["actor"]).encode(), "sha256").hex()
    return result


def inventory_gold(spark):
    from pyspark.sql import functions as f

    schema = """store INT, item INT, name STRING, family STRING, city STRING,
                quantity DOUBLE, lead_days INT, daily_demand DOUBLE, safety_stock DOUBLE,
                coverage_days DOUBLE, status STRING, recommended INT"""
    snapshot = spark.createDataFrame(stocks(), schema)
    sales = spark.read.format("delta").load(table_path("gold/sales"))
    from stockvision.controls import publish
    publish([r.asDict() for r in sales.select("store", "item", "day", "historical_units",
                                            "simulated_units", "units").toLocalIterator()])
    totals = sales.groupBy("store", "item").agg(
        f.max("day").alias("last_day"), f.sum("historical_units").alias("historical_units"),
        f.sum("simulated_units").alias("simulated_units"))
    combined = snapshot.join(totals, ["store", "item"], "left").withColumn("updated_at", f.current_timestamp())
    combined.write.format("delta").mode("overwrite").save(table_path("gold/inventory"))
    dimensions = snapshot.select("store", "item", "family")
    daily = sales.join(dimensions, ["store", "item"])
    cube = daily.cube("day", "store", "family").agg(
        f.grouping_id().alias("aggregation_level"),
        f.sum("historical_units").alias("historical_units"),
        f.sum("simulated_units").alias("simulated_units"), f.sum("units").alias("units"))
    cube.write.format("delta").mode("overwrite").save(table_path("gold/sales_cube"))
    run_record("gold_inventory", snapshot.count())


def export_decisions():
    spark = session("StockVision Décisions", delta=True)
    try:
        inventory_gold(spark)
        rows = query("SELECT * FROM recommendations WHERE status <> 'pending'")
        schema = "id STRING, store INT, item INT, quantity INT, priority STRING, status STRING, actor STRING, decided_at STRING"
        data = spark.createDataFrame([decision_export_row(r) for r in rows], schema)
        data.write.format("delta").mode("overwrite").save(table_path("gold/decisions"))
    finally:
        spark.stop()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    source = commands.add_parser("batch").add_mutually_exclusive_group()
    source.add_argument("--auto", action="store_true")
    source.add_argument("--pieces", action="store_true")
    source.add_argument("--olist", type=Path)
    source.add_argument("--directory", type=Path)
    streaming = commands.add_parser("stream")
    streaming.add_argument("--inbox", default="data/local/inbox")
    streaming.add_argument("--brokers", default=os.getenv("KAFKA_BOOTSTRAP_SERVERS"))
    args = parser.parse_args()
    if args.command == "batch":
        batch(args.directory, args.auto, args.olist, args.pieces)
    else:
        stream(args.inbox, args.brokers)
