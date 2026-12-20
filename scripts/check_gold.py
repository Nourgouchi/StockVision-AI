"""Read-only validation of the automotive Gold layer against current SQL data."""
from stockvision.db import query
from stockvision.pipeline import stocks
from stockvision.spark_jobs import session, table_path, decision_export_row

spark = session("StockVision Gold validation", delta=True)
try:
    def read(name):
        return spark.read.format("delta").load(table_path("gold/" + name))

    inventory = read("inventory").collect()
    current = {(r["store"], r["item"]): r for r in stocks()}
    assert len(inventory) == len(current)
    for row in inventory:
        ref = current[row.store, row.item]
        assert all(row[k] == ref[k] for k in ("quantity", "recommended", "status", "family"))
    cube = read("sales_cube")
    grand = cube.where("aggregation_level=7").collect()
    assert len(grand) == 1
    totals = query("SELECT SUM(historical_units) AS hist,SUM(simulated_units) AS sim FROM sales_daily")[0]
    assert (grand[0].historical_units, grand[0].simulated_units) == (totals["hist"], totals["sim"])
    assert cube.select("aggregation_level").distinct().count() == 8
    decisions = read("decisions").collect()
    aliases = {r["id"]: decision_export_row(r)["actor"] for r in query(
        "SELECT * FROM recommendations WHERE status <> 'pending'")}
    assert aliases == {r.id: r.actor for r in decisions}
    print("GOLD OK", len(inventory), totals, "decisions", len(decisions))
finally:
    spark.stop()
