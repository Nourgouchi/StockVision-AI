"""StockVision serving API."""
import os
from contextlib import asynccontextmanager
from typing import Literal

from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from stockvision.business import audit, decide, simulated_stockouts
from stockvision.db import engine, init, query
from stockvision.pipeline import refresh, setup_admin, stocks
from stockvision.ml import scores
from stockvision.security import authenticate, issue, password_hash, verify


@asynccontextmanager
async def lifespan(app):
    init()
    if os.getenv("ADMIN_PASSWORD"):
        setup_admin()
    yield


app = FastAPI(title="StockVision AI", version="1.0", lifespan=lifespan)
bearer = HTTPBearer(auto_error=False)


class Login(BaseModel):
    username: str = Field(min_length=1, max_length=80)
    password: str = Field(min_length=1, max_length=128)


Role = Literal["administrateur", "analyste", "gestionnaire"]


class AccountChange(BaseModel):
    role: Role | None = None
    enabled: bool | None = None
    password: str | None = Field(default=None, min_length=12, max_length=128)


class User(Login):
    username: str = Field(min_length=1, max_length=80, pattern=r"^[a-zA-Z0-9_][a-zA-Z0-9_.-]*$")
    password: str = Field(min_length=12, max_length=128)
    role: Role


class Decision(BaseModel):
    status: Literal["accepted", "rejected"]


def current(credentials: HTTPAuthorizationCredentials | None = Depends(bearer)):
    actor = verify(credentials.credentials) if credentials else None
    if not actor:
        raise HTTPException(401, "Session absente ou expirée", headers={"WWW-Authenticate": "Bearer"})
    return actor


def require(actor, *roles):
    if actor["role"] not in roles:
        raise HTTPException(403, "Action interdite à ce rôle")


@app.get("/health")
def health():
    query("SELECT 1")
    return {"status": "up", "database": engine.dialect.name}


@app.post("/auth/login")
def login(payload: Login):
    actor = authenticate(payload.username, payload.password)
    if not actor:
        raise HTTPException(401, "Identifiants incorrects")
    if len(os.getenv("APP_SECRET", "")) < 32:
        raise HTTPException(503, "Secret de session à configurer")
    with engine.begin() as conn:
        audit(conn, actor["username"], "login", actor["username"])
    return dict(token=issue(actor["username"], actor["revision"]), role=actor["role"], username=actor["username"])


@app.get("/users")
def users(actor=Depends(current)):
    require(actor, "administrateur")
    return query("""SELECT u.username,u.role,COALESCE(a.enabled,1)=1 AS enabled
                   FROM users u LEFT JOIN account_access a ON a.username=u.username ORDER BY u.username""")


@app.post("/users", status_code=201)
def add_user(payload: User, actor=Depends(current)):
    require(actor, "administrateur")
    try:
        with engine.begin() as conn:
            conn.execute(text("INSERT INTO users VALUES (:username,:password,:role)"),
                         dict(username=payload.username, password=password_hash(payload.password), role=payload.role))
            audit(conn, actor["username"], "create_user", payload.username)
    except IntegrityError as exc:
        raise HTTPException(409, "Cet utilisateur existe déjà") from exc
    return {"username": payload.username, "role": payload.role}


@app.patch("/users/{username}")
def edit_user(username: str, payload: AccountChange, actor=Depends(current)):
    require(actor, "administrateur")
    if username == actor["username"]:
        raise HTTPException(409, "Vous ne pouvez pas modifier votre propre compte ici.")
    if not payload.model_dump(exclude_none=True):
        raise HTTPException(422, "Aucun changement demandé.")
    with engine.begin() as conn:
        if engine.dialect.name == "postgresql":
            conn.execute(text("LOCK TABLE users IN SHARE ROW EXCLUSIVE MODE"))
        admin = conn.execute(text("""SELECT u.role FROM users u LEFT JOIN account_access a
            ON a.username=u.username WHERE u.username=:name AND COALESCE(a.enabled,1)=1"""),
            dict(name=actor["username"])).scalar()
        if admin != "administrateur":
            raise HTTPException(403, "Accès refusé")
        if not conn.execute(text("SELECT 1 FROM users WHERE username=:name"), dict(name=username)).first():
            raise HTTPException(404, "Compte introuvable.")
        conn.execute(text("""INSERT INTO account_access(username,enabled,revision)
            VALUES (:name,COALESCE(:active,1),1) ON CONFLICT(username) DO UPDATE SET
            revision=account_access.revision+1, enabled=COALESCE(:active,account_access.enabled)"""),
            dict(name=username, active=None if payload.enabled is None else int(payload.enabled)))
        if payload.enabled is not None:
            audit(conn, actor["username"], "enable_user" if payload.enabled else "disable_user", username)
        if payload.role:
            conn.execute(text("UPDATE users SET role=:role WHERE username=:name"), dict(role=payload.role,name=username))
            audit(conn, actor["username"], "change_role", username + " → " + payload.role)
        if payload.password:
            conn.execute(text("UPDATE users SET password_hash=:digest WHERE username=:name"),
                         dict(digest=password_hash(payload.password), name=username))
            audit(conn, actor["username"], "reset_password", username)
    return {"username": username}


@app.get("/stores")
def stores(actor=Depends(current)):
    return query("SELECT * FROM stores ORDER BY store")


@app.get("/products")
def products(actor=Depends(current)):
    return query("SELECT p.*,n.name,d.reference,d.original_label FROM products p LEFT JOIN part_details d ON d.item=p.item LEFT JOIN product_names n ON n.item=p.item ORDER BY p.item")


@app.get("/sales")
def sales(store: int | None = None, item: int | None = None,
          limit: int = Query(200, ge=1, le=1000), actor=Depends(current)):
    return query("""SELECT * FROM sales_daily
                    WHERE store=COALESCE(:store,store) AND item=COALESCE(:item,item)
                    ORDER BY day DESC,store,item LIMIT :limit""", store=store, item=item, limit=limit)


@app.get("/stocks")
def inventory(actor=Depends(current)):
    return stocks()


@app.get("/forecasts")
def forecasts(store: int, item: int, horizon: int = 7, actor=Depends(current)):
    if horizon not in (7, 14):
        raise HTTPException(422, "Horizons disponibles : 7 et 14 jours")
    return query("""SELECT * FROM forecasts WHERE store=:store AND item=:item
                    AND horizon=:horizon ORDER BY day""", store=store, item=item, horizon=horizon)


def period_metrics():
    groups = {}
    rows = query("""SELECT f.horizon,f.origin,f.day,f.predicted,f.baseline,f.actual,p.family
                    FROM forecasts f JOIN products p ON p.item=f.item
                    WHERE f.actual IS NOT NULL AND f.baseline IS NOT NULL
                    ORDER BY f.horizon,f.origin,p.family,f.day""")
    for row in rows:
        groups.setdefault((row["horizon"], row["origin"], row["family"]), []).append(row)
    return [dict(horizon=h, start=group[0]["day"], end=group[-1]["day"], family=family,
                 model=model, **scores(group, column))
            for (h, _, family), group in groups.items()
            for model, column in (("random_forest", "predicted"), ("baseline", "baseline"))]


@app.get("/metrics")
def metrics(actor=Depends(current)):
    history = query("SELECT DISTINCT source FROM sales_events WHERE source <> 'simulation'")
    return {"source": history[0]["source"] if history else None,
            "periods": period_metrics(),
            "overall": query("SELECT * FROM metrics ORDER BY horizon,model"),
            "families": query("SELECT * FROM family_metrics ORDER BY family,horizon,model")}


@app.get("/recommendations")
def recommendations(actor=Depends(current)):
    rows = query("""SELECT r.*,n.name,d.reference FROM recommendations r LEFT JOIN part_details d ON d.item=r.item LEFT JOIN product_names n ON n.item=r.item
                    ORDER BY CASE WHEN status='pending' THEN 0 ELSE 1 END,
                             CASE WHEN priority='rupture' THEN 0 ELSE 1 END,store,r.item""")
    if actor["role"] != "administrateur":
        for row in rows:
            row["actor"] = None
    return rows


@app.post("/recommendations/refresh")
def refresh_recommendations(actor=Depends(current)):
    require(actor, "administrateur", "gestionnaire")
    refresh()
    return {"status": "updated"}


@app.post("/recommendations/{identifier}/decision")
def decision(identifier: str, payload: Decision, actor=Depends(current)):
    require(actor, "administrateur", "gestionnaire")
    if not decide(identifier, actor["username"], payload.status):
        raise HTTPException(409, "Recommandation absente ou déjà traitée")
    return {"status": payload.status}


@app.get("/dashboard")
def dashboard(actor=Depends(current)):
    inventory_rows = stocks()
    decisions = query("SELECT status,COUNT(*) AS count FROM recommendations GROUP BY status")
    counts = {row["status"]: row["count"] for row in decisions}
    decided = counts.get("accepted", 0) + counts.get("rejected", 0)
    source = query("SELECT DISTINCT source FROM sales_events WHERE source <> 'simulation'")
    archive = None
    if source == [{"source": "olist"}]:
        archive = query("""SELECT day, SUM(units) AS units FROM olist_daily GROUP BY day ORDER BY day""")
    return dict(archive=archive, stores=len(stores(actor)), products=len(products(actor)),
                units=query("SELECT COALESCE(SUM(units),0) AS units FROM sales_events WHERE source <> 'simulation'")[0]["units"],
                alerts=sum(row["status"] in ("rupture", "risque") for row in inventory_rows),
                source=query("SELECT DISTINCT source FROM sales_events WHERE source <> 'simulation'"),
                acceptance=counts.get("accepted", 0) / decided if decided else None,
                stockout_simulation=simulated_stockouts(inventory_rows, recommendations(actor)),
                trend=query("""SELECT day,SUM(historical_units) AS historical,SUM(simulated_units) AS simulated
                            FROM reporting_daily GROUP BY day ORDER BY day"""))


@app.get("/monitoring")
async def monitoring(actor=Depends(current)):
    import asyncio
    import httpx

    services = {"FastAPI": "up", engine.dialect.name: "up"}
    checks = {"Debezium": "CONNECT_HEALTH_URL", "MLflow": "MLFLOW_HEALTH_URL",
              "Airflow": "AIRFLOW_HEALTH_URL", "Grafana": "GRAFANA_HEALTH_URL",
              "Superset": "SUPERSET_HEALTH_URL"}

    async def probe(client, variable):
        url = os.getenv(variable)
        if not url:
            return "non configuré"
        try:
            response = await asyncio.wait_for(client.get(url), timeout=1.5)
            return "up" if response.is_success else "indisponible"
        except (httpx.RequestError, asyncio.TimeoutError):
            return "indisponible"

    async with httpx.AsyncClient(trust_env=False) as client:
        statuses = await asyncio.gather(*(probe(client, var) for var in checks.values()))
    services.update(zip(checks, statuses))
    return await asyncio.to_thread(monitoring_data, services)


def monitoring_data(services):
    return dict(database=engine.dialect.name, services=services,
                events=query("SELECT source,COUNT(*) AS count FROM sales_events GROUP BY source"),
                recent=query("""SELECT e.store,e.item,n.name AS "Pièce",e.day,e.units,e.received_at FROM sales_events e LEFT JOIN product_names n ON n.item=e.item
                              WHERE source='simulation' ORDER BY received_at DESC,event_id LIMIT 30"""),
                runs=query("SELECT stage,status,records,created_at FROM pipeline_runs ORDER BY created_at DESC LIMIT 40"))


@app.get("/audit")
def audit_log(actor=Depends(current)):
    require(actor, "administrateur")
    return query("SELECT * FROM audit ORDER BY created_at DESC LIMIT 100")


@app.get("/catalog")
def catalog(actor=Depends(current)):
    from stockvision.governance import catalog
    return catalog(actor["role"] == "administrateur")


@app.get("/privacy/me")
def privacy_export(actor=Depends(current)):
    from stockvision.governance import personal_data
    return personal_data(actor["username"])


@app.get("/privacy/retention")
def preview(actor=Depends(current)):
    require(actor, "administrateur")
    from stockvision.governance import retention
    return retention()
