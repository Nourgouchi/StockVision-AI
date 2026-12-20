import os
from datetime import date

import pytest

from stockvision.spark_jobs import clean_frame, session, validate


@pytest.mark.skipif(os.getenv("TEST_SPARK") != "1", reason="Requires Java and the data dependencies")
def test_clean_and_validate_silver():
    spark = session("StockVision quality test")
    try:
        source = spark.sql("""
            SELECT * FROM VALUES
              ('test:1', 1, 1, '2025-01-01', 3.0D, 0, 'demo'),
              ('test:1', 1, 1, '2025-01-01', 3.0D, 0, 'demo'),
              ('test:2', 1, 1, '2025-01-01', -1.0D, 0, 'demo')
            AS sales(event_id,store,item,day,units,promotion,source)
        """)
        silver = clean_frame(source)
        assert [row.event_id for row in silver.collect()] == ["test:1"]
        from stockvision.spark_jobs import aggregate_sales
        combined = silver.unionByName(silver.selectExpr(
            "event_id", "store", "item", "day", "units", "1 AS promotion", "'simulation' AS source"))
        day = aggregate_sales(combined).first()
        assert (day.historical_units, day.simulated_units, day.units, day.promotion) == (3,3,6,0)
        assert validate(silver)
        assert validate(silver, date(2025, 1, 1))
        assert not validate(silver, date(2025, 1, 2))
    finally:
        spark.stop()


@pytest.mark.skipif(os.getenv("TEST_DELTA") != "1", reason="Requires Delta and Hadoop filesystem support")
def test_raw_and_gold(tmp_path, monkeypatch):
    from stockvision import spark_jobs as jobs
    monkeypatch.setenv("LAKEHOUSE_DIR", str(tmp_path))
    spark = session("StockVision Delta test", delta=True)
    try:
        raw = spark.sql("""SELECT * FROM VALUES ('bad-json'), ('{}'), ('{}') AS t(value)""")
        for _ in range(2):
            jobs.decode_lines(raw, "inbox", "4", 4)
        def read(name):
            return spark.read.format("delta").load(jobs.table_path(name))
        assert read("bronze/events").count() == 3
        assert read("bronze/events").where("payload = 'bad-json'").count() == 1
        events = spark.sql("""SELECT * FROM VALUES
            ('a',1,1,'2025-01-01',3.0D,0,'demo'),
            ('b',1,1,'2025-01-01',2.0D,1,'simulation'),
            ('c',1,1,'2025-01-02',1.0D,1,'simulation')
            AS t(event_id,store,item,day,units,promotion,source)""")
        jobs.merge(clean_frame(events), "silver/sales")
        jobs.gold(spark)
        a,b = read("gold/sales").orderBy("day").collect()
        assert (a.units,a.historical_units,a.simulated_units,a.promotion) == (5,3,2,0)
        assert b.promotion is None
    finally:
        spark.stop()
