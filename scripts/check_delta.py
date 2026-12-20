"""Verify a local Delta round trip without writing into project tables."""

from pathlib import Path
from tempfile import TemporaryDirectory

from delta import configure_spark_with_delta_pip
from pyspark.sql import SparkSession


def main():
    builder = (
        SparkSession.builder.master("local[2]")
        .appName("StockVision Delta smoke test")
        .config("spark.driver.memory", "768m")
        .config("spark.sql.shuffle.partitions", "2")
        .config("spark.sql.extensions", "io.delta.sql.DeltaSparkSessionExtension")
        .config(
            "spark.sql.catalog.spark_catalog",
            "org.apache.spark.sql.delta.catalog.DeltaCatalog",
        )
    )
    spark = configure_spark_with_delta_pip(builder).getOrCreate()
    try:
        with TemporaryDirectory(prefix="check-", dir="/lakehouse") as directory:
            path = str(Path(directory) / "sales")
            spark.range(3).write.format("delta").save(path)
            rows = spark.read.format("delta").load(path).orderBy("id").collect()
            if [row.id for row in rows] != [0, 1, 2]:
                raise RuntimeError("Delta round trip returned unexpected values")
        print("Spark / Delta OK")
    finally:
        spark.stop()


if __name__ == "__main__":
    main()
