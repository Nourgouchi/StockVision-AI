"""Role-specific home pages for StockVision AI."""
import streamlit as st
from stockvision import ui

st.set_page_config(page_title="StockVision AI", page_icon=":material/inventory_2:", layout="wide")
import pandas as pd
import altair as alt
from html import escape

st.markdown("""
<style>
.stApp {background:#f5f8fa;color:#162e39}
[data-testid="stHeader"] {background:transparent}
[data-testid="stSidebar"] {background:#e6eff1;border-right:1px solid #dbe5e8}
[data-testid="stMainBlockContainer"] {max-width:1480px;padding-top:4rem}
[data-testid="stMetric"], [data-testid="stForm"] {
 background:white;border:1px solid #dae5e9;border-radius:14px;padding:16px;
 box-shadow:0 3px 8px rgba(12,44,61,.035)}
[data-testid="stMetricValue"] {font-weight:650;color:#133d48;font-variant-numeric:tabular-nums}
[data-testid="stMetricLabel"] {color:#496373}
[data-testid="stSidebarNav"] a[aria-current="page"] {background:#c9e2df;font-weight:600}
h1,h2,h3 {letter-spacing:-.025em}
.svhero {padding:24px 28px;border-radius:16px;background:linear-gradient(115deg,#10303d,var(--accent));
color:white;margin-bottom:16px;position:relative;overflow:hidden}
.svhero:after {content:"";position:absolute;right:-35px;top:-105px;width:280px;height:280px;
border:32px solid #ffffff0c;border-radius:50%;box-shadow:0 0 0 32px #ffffff08;pointer-events:none}
.svhero strong {display:block;font-size:clamp(25px,3vw,34px);letter-spacing:-.03em;line-height:1.2;margin:8px 0}
.svhero small {letter-spacing:2px;font-weight:600;font-size:11px;color:#daefef}
.svhero span {font-size:15px;color:#f0fafa}
@media(prefers-color-scheme:dark){
.stApp,[data-testid="stSidebar"],[data-testid="stMetric"],[data-testid="stForm"],
[data-testid="stMetricValue"],[data-testid="stMetricLabel"] {background:inherit;color:inherit}}
</style>""", unsafe_allow_html=True)


def banner(label, heading, description, accent="#106455"):
    st.markdown(f'<div class="svhero" style="--accent:{accent}"><small>{escape(label.upper())}</small>'
                f'<strong>{escape(heading)}</strong><span>{escape(description)}</span></div>',
                unsafe_allow_html=True)


def export_csv(frame, filename):
    if frame.empty:
        return
    clean = frame.copy()
    for col in clean.select_dtypes(include=["object", "string"]):
        clean[col] = clean[col].map(lambda v: "'" + v if isinstance(v, str) and
                                    v.lstrip().startswith(("=", "+", "-", "@")) else v)
    st.download_button("Exporter la sélection · CSV", clean.to_csv(index=False, sep=";", decimal=",").encode("utf-8-sig"),
                       file_name=filename, mime="text/csv", icon=":material/download:", on_click="ignore")


def stock_risks():
    banner("Stocks  /  Suivi", "Alertes par magasin", "Stocks et délais simulés. Les quantités proposées restent à valider.", color)
    rows = ui.request("/stocks")
    if not rows:
        st.info("Aucune ligne de stock disponible.")
        return
    sites = {r["store"]: r["city"] for r in rows}
    a, b, c = st.columns(3)
    site = a.selectbox("Magasin", [None, *sorted(sites)], format_func=lambda i: "Tous" if i is None else f"{i} · {sites[i]}")
    family = b.selectbox("Famille", ["Toutes", *sorted({r["family"] for r in rows})])
    scope = c.selectbox("État du stock", ["Alertes", "Tous", *ui.STATUS.values()])
    rows = [r for r in rows if (site is None or r["store"] == site) and
            (family == "Toutes" or r["family"] == family)]
    order = ["rupture", "risque", "surstock", "normal"]
    metrics([(ui.STATUS[k], sum(r["status"] == k for r in rows)) for k in order])
    st.caption("Les compteurs couvrent le magasin et la famille sélectionnés. Le filtre d’état s’applique au tableau.")
    search = st.text_input("Rechercher une pièce", placeholder="Nom ou référence").strip().casefold()
    matches = [r for r in rows if (scope == "Tous" or (scope == "Alertes" and r["status"] in order[:2])
               or ui.STATUS[r["status"]] == scope) and search in
               f"{r.get('name')} {r.get('reference')} {r['item']}".casefold()]
    matches.sort(key=lambda r: (order.index(r["status"]), r["coverage_days"] if r["coverage_days"] is not None else float("inf")))
    if not matches:
        st.info("Aucune pièce ne correspond aux filtres.")
        return
    decisions = {(r["store"], r["item"]): r for r in ui.request("/recommendations")}
    labels = {"pending": "En attente", "accepted": "Acceptée", "rejected": "Refusée"}
    records = []
    for r in matches:
        rec = decisions.get((r["store"], r["item"]), {})
        records.append({"État": ui.STATUS[r["status"]], "Magasin": f"{r['store']} · {r['city']}",
                        "Pièce": r.get("name") or str(r["item"]), "Référence": r.get("reference") or str(r["item"]),
                        "Stock": r["quantity"], "Délai (j)": r["lead_days"], "Couverture (j)": r["coverage_days"],
                        "Suggestion": r["recommended"], "Décision": labels.get(rec.get("status"), "Aucune")})
    frame = pd.DataFrame(records)
    st.subheader(f"Résultats · {len(frame)}")
    st.dataframe(frame, hide_index=True, width="stretch",
                 column_config={"Couverture (j)": st.column_config.NumberColumn(format="%.1f")})
    export_csv(frame, "stockvision-stocks.csv")
    st.subheader("Détail de la couverture")
    idx = st.selectbox("Ligne de stock", range(len(records)), format_func=lambda i:
                       " · ".join(records[i][k] for k in ("Magasin", "Pièce", "Référence")))
    r = matches[idx]
    cover = r["coverage_days"]
    if cover is None:
        st.info("La demande estimée ne permet pas de calculer la couverture.")
    else:
        gap = cover - r["lead_days"]
        (st.warning if gap < 0 else st.info)(
            f"Couverture estimée de {cover:.1f} j pour un délai de {r['lead_days']} j. "
            f"Marge avant livraison : {gap:+.1f} j, hors stock de sécurité.")
    st.caption(f"Demande estimée de {r['daily_demand']:.2f} unité(s) par jour · Stock de sécurité de {r['safety_stock']:g} unité(s).")
    with st.expander("Comment la suggestion est-elle calculée ?"):
        st.write("Le seuil d’alerte couvre la demande pendant le délai fournisseur, plus le stock de sécurité. La suggestion couvre aussi les sept jours suivants.")
        st.latex(r"Q = \max(0, \lceil d(L + 7) + S - q \rceil)")
        st.write(f"Demande quotidienne d ≈ {r['daily_demand']:.3f} · Délai L = {r['lead_days']} j · "
                 f"Sécurité S ≈ {r['safety_stock']:g} · Disponible q = {r['quantity']:g}")
        st.metric("Quantité proposée par l’API", r["recommended"])
        st.caption("Le calcul utilise les valeurs non arrondies. La décision enregistrée peut porter sur une suggestion antérieure.")
    with st.expander("Inventaire détaillé"):
        ui.table(matches, {"store":"Magasin", "item":"N°", "city":"Ville", "name":"Pièce", "family":"Famille", "reference":"Référence", "status":"État", "quantity":"Stock", "recommended":"Suggestion", "daily_demand":"Demande par jour", "lead_days":"Délai (j)", "coverage_days":"Couverture (j)", "safety_stock":"Stock de sécurité"})
    st.page_link(replenish, label="Consulter les décisions", icon=":material/local_shipping:")


def model_review():
    scores = ui.request("/metrics")["overall"]
    if not scores:
        st.info("Aucune évaluation publiée.")
        return
    horizon = st.radio("Horizon de prévision", sorted({r["horizon"] for r in scores}),
                       format_func=lambda n: f"{n} jours", horizontal=True)
    rows = [r for r in scores if r["horizon"] == horizon]
    values = {r["model"]: r["wape"] for r in rows}
    if all(values.get(k) is not None for k in ("baseline", "random_forest")):
        delta = values["random_forest"] - values["baseline"]
        st.markdown(f"**Écart de WAPE à {horizon} jours**")
        st.write(f"Random Forest affiche {abs(delta):.2f} points de {'plus' if delta > 0 else 'moins'} que la référence."
                 if abs(delta) >= .005 else "Les deux modèles sont à égalité après arrondi.")
        if min(values["random_forest"], values["baseline"]) >= 100:
            st.warning("Pour les deux modèles, la somme des erreurs absolues atteint ou dépasse le volume réel. Vérifier les besoins avant commande.")
    names = {"random_forest": "Random Forest", "baseline": "Référence"}
    frame = pd.DataFrame([{"Modèle": names.get(r["model"], r["model"]), "MAE": r["mae"],
                           "RMSE": r["rmse"], "WAPE (%)": r["wape"]} for r in rows])
    st.dataframe(frame.round(2), hide_index=True, width="stretch")
    st.caption("Une erreur plus faible est préférable. MAE et RMSE sont exprimées en unités, WAPE en pourcentage.")
    export_csv(frame, f"stockvision-modeles-{horizon}j.csv")


def history_chart(data):
    if not data["trend"]:
        st.info("Aucun historique disponible.")
        return
    df = pd.DataFrame(data["trend"])
    df["day"] = pd.to_datetime(df["day"])
    step = st.segmented_control("Regrouper les ventes", ["Jour", "Semaine", "Mois"], default="Semaine", required=True)
    trend = df.set_index("day")[["historical", "simulated"]].resample(
        {"Jour": "D", "Semaine": "W-MON", "Mois": "MS"}[step], label="left", closed="left").sum().reset_index()
    trend.columns = ["Date", "Historique", "Simulation"]
    long = trend.melt("Date", var_name="Série", value_name="Unités")
    chart = alt.Chart(long).mark_line(strokeWidth=2.5, point=len(trend)<20).encode(
        x=alt.X("Date:T", title=None), y=alt.Y("Unités:Q", scale=alt.Scale(zero=True)),
        color=alt.Color("Série:N", scale=alt.Scale(range=["#355ba5", "#ce7924"]), legend=alt.Legend(orient="top", title=None)),
        tooltip=[alt.Tooltip("Date:T", format="%d/%m/%Y", title="Début"), "Série:N", "Unités:Q"])
    st.altair_chart(chart.properties(height=275), width="stretch")
    st.caption(f"Du {df.day.min():%d/%m/%Y} au {df.day.max():%d/%m/%Y} · Les périodes aux extrémités peuvent être partielles.")
    export_csv(trend, "stockvision-ventes.csv")

def platform_view():
    banner("Architecture  /  Exploitation", "Données et déploiement",
           "Du fichier de facturation à la décision de réapprovisionnement.", "#365677")
    from datetime import datetime, timezone
    st.button("Actualiser les contrôles", icon=":material/refresh:")
    info = ui.request("/monitoring")
    services = info["services"]
    active = sum(v == "up" for v in services.values())
    st.caption("Contrôle effectué à " + datetime.now(timezone.utc).strftime("%H:%M:%S UTC") +
               " · Les indicateurs proviennent de l’API de cette instance.")
    metrics([("Services disponibles", f"{active} / {len(services)}"),
             ("Événements en base", f"{sum(r['count'] for r in info['events']):,}".replace(",", " ")),
             ("Ventes simulées", sum(r["count"] for r in info["events"] if r["source"] == "simulation"))])
    big, dev = st.tabs(["Big Data", "Développement et déploiement"])
    with big:
        st.subheader("Architecture Lambda")
        left, right = st.columns(2)
        with left.container(border=True):
            st.markdown("**Traitement par lots**")
            st.write("Spark lit les factures historiques. Airflow orchestre les traitements du DAG stockvision_batch.")
        with right.container(border=True):
            st.markdown("**Flux de caisse simulé**")
            st.write("Debezium capture les entrées PostgreSQL. Kafka les transmet à Spark Structured Streaming.")
        st.caption("Architecture prévue par le projet. La disponibilité des services ne démontre pas à elle seule le passage d’un événement.")
        for col, layer, text in zip(st.columns(3), ["01   Bronze", "02   Silver", "03   Gold"],
                ["Événements bruts dans Delta Lake.", "Nettoyage, dédoublonnage et contrôles de qualité.",
                 "Agrégats métier et export des décisions."]):
            with col.container(border=True):
                st.markdown(f"**{layer}**")
                st.write(text)
        st.subheader("Exécutions enregistrées")
        st.caption("Les traitements apparaissent du plus récent au plus ancien. La table contient au maximum 40 exécutions.")
        ui.table(info["runs"], {"stage":"Étape","status":"État","records":"Lignes","created_at":"Horodatage"},
                 empty="Aucun traitement enregistré dans cette base.")
        with st.expander("Événements par source et dernières ventes simulées"):
            ui.table(info["events"], {"source":"Source","count":"Événements"})
            ui.table(info["recent"], empty="Aucune vente simulée reçue.")
        st.page_link(forecasts, label="Comparer prévisions et observations", icon=":material/query_stats:")
    with dev:
        st.subheader("Disponibilité des services")
        st.dataframe([{"Service": k, "État": "Disponible" if v == "up" else v.capitalize()}
                      for k, v in services.items()], hide_index=True, width="stretch")
        st.caption("FastAPI sert cette page via /monitoring. PostgreSQL fournit les lignes affichées. Kafka et Spark ne sont pas sondés directement.")
        st.subheader("Contrôle des accès")
        st.dataframe([{"Rôle": name, "Lecture": "Oui", "Décisions": decide, "Comptes et audit": manage}
                      for name, decide, manage in [("Analyste","Non","Non"),("Gestionnaire","Oui","Non"),("Administrateur","Oui","Oui")]],
                     hide_index=True, width="stretch")
        st.write("FastAPI vérifie le rôle avant chaque décision et chaque modification de compte. PostgreSQL conserve les décisions après redémarrage.")
        if info["database"] == "sqlite":
            st.info("Démonstration SQLite. Les outils Big Data sont disponibles dans le déploiement complet.")
            st.link_button("Swagger", "http://127.0.0.1:8002/docs")
            return
        st.caption("Liens de la configuration Docker locale pour les pièces automobiles.")
        for col, (label, path) in zip(st.columns(4), [("Swagger", "8002/docs"), ("Airflow", "8080"), ("Grafana", "3000"), ("Superset", "8088")]):
            col.link_button(label, "http://127.0.0.1:" + path, width="stretch")



if not st.session_state.get("session"):
    banner("StockVision AI", "Pilotage des stocks", "Ventes historiques, prévisions à 7 et 14 jours et suivi des commandes.")
    _, main, _ = st.columns([1, 2, 1])
    with main:
        with st.form("login"):
            st.subheader("Connexion")
            username = st.text_input("Identifiant", autocomplete="username")
            password = st.text_input("Mot de passe", type="password", autocomplete="current-password")
            if st.form_submit_button("Se connecter", type="primary", width="stretch"):
                if not username.strip() or not password:
                    st.warning("Renseignez les deux champs.")
                else:
                    st.session_state.session = ui.request("/auth/login", "POST",
                        json=dict(username=username.strip(), password=password))
                    st.rerun()
        st.caption("Accès selon votre rôle · Administration, gestion des stocks ou analyse.")
    st.stop()

user = st.session_state.session
role = user["role"]
admin = role == "administrateur"
manager = role == "gestionnaire"
title, color, note = {
    "administrateur": ("Administration", "#126455", "Comptes, activité et supervision des services"),
    "gestionnaire": ("Priorités de stock", "#994217", "Commandes à traiter et suivi des décisions"),
    "analyste": ("Analyse de la demande", "#324899", "Ventes et qualité des prévisions · Lecture seule"),
}[role]


def metrics(items):
    for col, (label, value) in zip(st.columns(len(items)), items):
        col.metric(label, value, border=True)


def home():
    banner("StockVision AI  /  " + role, title, note, color)
    data = ui.request("/dashboard")
    if any(s["source"] == "auto" for s in data["source"]):
        st.caption("Démonstration automobile · Ventes et stocks simulés · Prévisions précalculées.")
    if any(s["source"] == "pieces" for s in data["source"]):
        st.caption("Mahindra First Choice Services · Inde · Ventes historiques réelles, stocks et délais simulés. Les décisions ne déclenchent aucun achat.")
    if admin:
        users = ui.request("/users")
        events = ui.request("/audit")
        active = sum(bool(u["enabled"]) for u in users)
        metrics([("Comptes actifs", active), ("Suspendus", len(users)-active),
                 ("Magasins", data["stores"]), ("Alertes de stock", data["alerts"])])
        left, right = st.columns([1, 2])
        with left:
            st.subheader("Accès par rôle")
            for name in ("administrateur", "gestionnaire", "analyste"):
                count = sum(u["role"] == name and bool(u["enabled"]) for u in users)
                st.progress(count / max(active, 1), text=f"{name.capitalize()} · {count}")
            st.page_link(accounts, label="Gérer les comptes", icon=":material/manage_accounts:")
            st.page_link(monitor, label="Vérifier les services", icon=":material/monitoring:")
        with right:
            st.subheader("Dernières actions")
            actions = dict(login="Connexion", create_user="Création", change_role="Changement de rôle",
                           enable_user="Réactivation", disable_user="Suspension",
                           reset_password="Nouveau mot de passe", accepted="Acceptation", rejected="Refus")
            st.dataframe([{"Date": e["created_at"], "Utilisateur": e["actor"],
                           "Action": actions.get(e["action"], e["action"]), "Cible": e["target"]}
                          for e in events[:8]], hide_index=True, width="stretch")
    elif manager:
        recs = ui.request("/recommendations")
        pending = [r for r in recs if r["status"] == "pending"]
        metrics([("À traiter", len(pending)), ("Priorité rupture", sum(r["priority"] == "rupture" for r in pending)),
                 ("Unités proposées", sum(r["quantity"] for r in pending)),
                 ("Taux d’acceptation", "—" if data["acceptance"] is None else f"{data['acceptance']:.0%}")])
        st.subheader("File de réapprovisionnement")
        st.caption("Les ruptures apparaissent en premier. Stocks et délais simulés.")
        if pending:
            st.dataframe([{"Priorité": ui.STATUS.get(r["priority"], r["priority"]),
                           "Magasin": r["store"], "Produit": r.get("name") or r["item"],
                           "Référence": r.get("reference"), "Quantité": r["quantity"]}
                          for r in pending[:10]], hide_index=True, width="stretch")
            st.caption(f"{min(10, len(pending))} sur {len(pending)} recommandations en attente")
        else:
            st.success("Toutes les recommandations ont été traitées.")
        st.page_link(replenish, label="Examiner les commandes et l’historique", icon=":material/local_shipping:")
        st.page_link(stock, label="Consulter les alertes de stock", icon=":material/inventory_2:")
    else:
        metrics([("Unités historiques", f"{data['units']:,.0f}".replace(",", " ")),
                 ("Produits", data["products"]), ("Magasins", data["stores"]),
                 ("Jours observés", len(data["trend"]))])
        left, right = st.columns([3, 2])
        with left:
            st.subheader("Évolution des ventes")
            history_chart(data)
        with right:
            st.subheader("Fiabilité des modèles")
            model_review()
            st.page_link(forecasts, label="Explorer les prévisions", icon=":material/query_stats:")


st.sidebar.title("StockVision AI")
st.sidebar.caption(f"{user['username']} · {role.capitalize()}")
if st.sidebar.button("Se déconnecter", icon=":material/logout:"):
    st.session_state.clear()
    st.rerun()

def page(view, name, icon):
    return st.Page(view, title=name, icon=f":material/{icon}:")

start = st.Page(home, title=title, icon=":material/dashboard:", default=True)
overview = page(ui.dashboard, "Vue d’ensemble", "analytics")
stock = st.Page(stock_risks, title="Alertes et stocks", url_path="inventory", icon=":material/inventory_2:")

forecasts = page(ui.forecasts, "Prévisions IA", "query_stats")
replenish = page(ui.replenish, "Réapprovisionnement" if admin or manager else "Suivi des commandes", "local_shipping")
monitor = page(ui.monitoring, "Monitoring Big Data", "monitoring")
if admin:
    accounts = st.Page(ui.accounts, title="Utilisateurs", icon=":material/manage_accounts:", url_path="utilisateurs")
    pages = {"Supervision": [start, accounts, monitor], "Activité": [overview, stock, forecasts, replenish]}
elif manager:
    pages = {"Opérations": [start, replenish, stock], "Analyse": [forecasts, overview, monitor]}
else:
    pages = {"Études": [start, forecasts, overview], "Consultation": [stock, replenish, monitor]}
platform = st.Page(platform_view, title="Données et déploiement", icon=":material/hub:", url_path="plateforme")
from stockvision.catalog_ui import catalogue
pages["Plateforme"] = [platform, page(catalogue, "Catalogue et confidentialité", "menu_book")]
st.navigation(pages).run()

