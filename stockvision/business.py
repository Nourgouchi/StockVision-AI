import math
from uuid import uuid4

from sqlalchemy import text

from stockvision.db import engine


def audit(conn, actor, action, target):
    conn.execute(text("INSERT INTO audit(id,actor,action,target) VALUES (:id,:actor,:action,:target)"),
                 dict(id=str(uuid4()), actor=actor, action=action, target=target))


def ingest(conn, events):
    if not events:
        return 0
    statement = """INSERT INTO sales_events(event_id,store,item,day,units,promotion,source)
        VALUES (:event_id,:store,:item,:day,:units,:promotion,:source)
        ON CONFLICT (event_id) DO NOTHING"""
    if all(event["source"] != "simulation" for event in events):
        return conn.execute(text(statement), events).rowcount
    if len(events) > 1:
        return sum(ingest(conn, [event]) for event in events)
    result = conn.execute(text(statement + " RETURNING store,item,units"), events[0])
    row = result.mappings().first()
    if row is None:
        return 0
    stock = conn.execute(text("""UPDATE inventory SET quantity=quantity-:units
               WHERE store=:store AND item=:item AND quantity>=:units"""), dict(row))
    if stock.rowcount != 1:
        raise ValueError("Stock insuffisant ou couple magasin-produit inconnu")
    return 1


def stock_indicators(quantity, lead_days, daily, deviation):
    safety = 1.65 * deviation * math.sqrt(lead_days)
    threshold = daily * lead_days + safety
    coverage = quantity / daily if daily > 0 else None
    order = max(0, math.ceil(daily * (lead_days + 7) + safety - quantity))
    if quantity == 0:
        status = "rupture"
    elif quantity <= threshold:
        status = "risque"
    elif quantity > daily * (lead_days + 14) + safety:
        status = "surstock"
    else:
        status = "normal"
    return dict(safety_stock=round(safety, 2), coverage_days=coverage,
                status=status, recommended=order)


def simulated_stockouts(inventory, decisions):
    """Compare projected availability over the supplier lead time plus seven days."""
    accepted = {(row["store"], row["item"]): row["quantity"] for row in decisions
                if row["status"] == "accepted"}
    at_risk = avoided = 0
    for row in inventory:
        days = row["coverage_days"]
        lead = row["lead_days"]
        if days is None or days >= lead + 7:
            continue
        at_risk += 1
        order = accepted.get((row["store"], row["item"]), 0)
        if order and days >= lead and row["quantity"] + order >= row["daily_demand"] * (lead + 7):
            avoided += 1
    return dict(at_risk=at_risk, avoided=avoided, rate=avoided / at_risk if at_risk else None)


def decide(identifier, actor, status):
    with engine.begin() as conn:
        result = conn.execute(text("""UPDATE recommendations SET status=:status, actor=:actor,
            decided_at=CURRENT_TIMESTAMP WHERE id=:id AND status='pending'"""),
            dict(status=status, actor=actor, id=identifier))
        if result.rowcount != 1:
            return False
        audit(conn, actor, status, identifier)
        return True

