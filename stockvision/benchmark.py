"""Isolated 125M-row distributed Spark/Delta benchmark, no SQL publication."""
import json
from tempfile import TemporaryDirectory
from time import monotonic
from pathlib import Path
from stockvision.spark_jobs import session

spark = session("StockVision 125M", delta=True)
spark.conf.set("spark.sql.shuffle.partitions", "96")
spark.conf.set("spark.databricks.delta.snapshotPartitions", "4")
n = 125_000_000
clock = monotonic()
try:
    with TemporaryDirectory(prefix="sv-load-") as tmp:
        def path(name):
            return (Path(tmp) / name).as_uri()
        raw = spark.range(n, numPartitions=64).selectExpr(
            "id AS event_id", "int(id % 100) + 1 AS store", "int((id DIV 100) % 1000) + 1 AS item",
            "date_add(date'2020-01-01', int(id DIV 100000)) AS day",
            "int((id * 17 + 3) % 20) AS units", "int(id % 11 = 0) AS promotion")
        raw.write.format("delta").save(path("bronze"))
        bronze_s = monotonic() - clock
        print("BRONZE", bronze_s, flush=True)
        bronze = spark.read.format("delta").load(path("bronze"))
        clean = bronze.where("event_id is not null and store > 0 and item > 0 and day is not null and units >= 0 and promotion in (0,1)")
        clean.write.format("delta").save(path("silver"))
        silver_s = monotonic() - clock - bronze_s
        print("SILVER", silver_s, flush=True)
        silver = spark.read.format("delta").load(path("silver"))
        from pyspark.sql import functions as f
        result = silver.groupBy("store","item").agg(f.count("*").alias("lines"),f.sum("units").alias("units"),
            f.sum("event_id").alias("checksum"),f.sum("promotion").alias("promos"))
        result.write.format("delta").save(path("gold"))
        stats = spark.read.format("delta").load(path("gold")).selectExpr(
            "count(*) as pairs","sum(lines) as rows","min(lines) as smallest","max(lines) as largest",
            "sum(units) as units","sum(checksum) as checksum","sum(promos) as promos").first().asDict()
        assert stats == dict(pairs=100000,rows=n,smallest=1250,largest=1250,units=n*19//2,
                             checksum=n*(n-1)//2,promos=(n+10)//11),stats
        stats.update(seconds=round(monotonic()-clock,2),bronze_seconds=round(bronze_s,2),
                     silver_seconds=round(silver_s,2),spark=spark.version,source="synthetic")
        print("BENCHMARK_OK",json.dumps(stats),flush=True)
finally:
    spark.stop()
