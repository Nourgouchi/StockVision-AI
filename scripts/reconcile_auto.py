"""Bring direct SQL replays into Delta, then compare each daily total."""
from stockvision.db import query
from stockvision.spark_jobs import SCHEMA, process, session, table_path


def reconcile():
    spark = session("StockVision reconciliation", delta=True)
    try:
        direct = query("""SELECT event_id,store,item,day,units,promotion,source FROM sales_events
                          WHERE source='simulation' AND event_id LIKE 'simulation:%'""")
        if direct:
            frame = spark.createDataFrame([dict(r, day=str(r["day"])) for r in direct], SCHEMA)
            process(frame)
        gold = spark.read.format("delta").load(table_path("gold/sales"))
        actual = {(r.store, r.item, str(r.day)): (r.historical_units, r.simulated_units)
                  for r in gold.collect()}
        expected = {(r["store"], r["item"], str(r["day"])): (r["historical_units"], r["simulated_units"])
                    for r in query("SELECT * FROM sales_daily")}
        if actual != expected:
            raise RuntimeError("Divergence Delta / PostgreSQL. Vérifier les flux en cours.")
        from stockvision.controls import publish
        publish([r.asDict() for r in gold.select("store","item","day","historical_units",
                                                 "simulated_units","units").toLocalIterator()])
        print("Delta / PostgreSQL OK", len(actual))
    finally:
        spark.stop()


if __name__ == "__main__":
    reconcile()
