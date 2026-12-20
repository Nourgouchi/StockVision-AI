"""Streamlit interface for the StockVision API."""
import os
import unicodedata

import httpx
import pandas as pd
import streamlit as st
from dotenv import load_dotenv

load_dotenv()

API = os.getenv("API_URL") or "http://127.0.0.1:8000"
STATUS = {"normal": "Normal", "rupture": "Rupture", "risque": "À risque", "surstock": "Surstock"}


def request(path, method="GET", **kwargs):
    session = st.session_state.get("session", {})
    headers = {"Authorization": f"Bearer {session['token']}"} if session else {}
    try:
        response = httpx.request(method, API + path, headers=headers, timeout=15, **kwargs)
    except httpx.RequestError:
        st.error("L’API StockVision est inaccessible.")
        st.stop()
    if response.status_code == 401 and session:
        st.session_state.pop("session")
        st.rerun()
    if response.is_error:
        detail = response.json().get("detail")
        st.error(detail if isinstance(detail, str) else "Vérifie les champs du formulaire.")
        st.stop()
    return response.json()


def login():
    _, main, _ = st.columns([1, 2, 1])
    with main:
        st.title("StockVision AI")
        st.caption("Prévision de la demande et gestion des stocks")
        with st.form("login", border=True):
            username = st.text_input("Identifiant")
            password = st.text_input("Mot de passe", type="password")
            if st.form_submit_button("Se connecter", type="primary"):
                st.session_state.session = request("/auth/login", "POST", json=dict(username=username, password=password))
                st.rerun()


def table(rows, labels=None, empty="Aucune donnée disponible."):
    if len(rows):
        st.dataframe(pd.DataFrame(rows).rename(columns=labels or {}), hide_index=True)
    else:
        st.info(empty)


def line(rows, date, series):
    if rows:
        frame = pd.DataFrame(rows).rename(columns=series)
        frame[date] = pd.to_datetime(frame[date])
        st.line_chart(frame, x=date, y=list(series.values()), x_label="Date", y_label="Unités")
    else:
        st.info("Aucune série disponible.")


def dashboard():
    st.title("Vue d’ensemble")
    data = request("/dashboard")
    source = {r["source"] for r in data["source"]}
    if "pieces" in source:
        st.subheader("Pièces automobiles · Ateliers en Inde")
        st.caption("Quantités facturées par Mahindra First Choice Services · Références d’origine et désignations traduites en français. Stocks et délais simulés.")
    elif "olist" in source:
        st.subheader("Ventes automobiles au Brésil · Olist")
        st.caption("Commandes livrées, par date d’achat · Références anonymisées · "
                   "[Olist sur Kaggle](https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce) · CC BY-NC-SA 4.0")
        st.write(f"Historique complet · {sum(r['units'] for r in data['archive']):,} articles livrés".replace(",", " "))
        line(data["archive"], "day", {"units": "Unités livrées"})
        st.subheader("Sélection pour la prévision")
        st.info("Un magasin représente un vendeur. Seuls les couples vendeur-produit avec au moins 10 unités "
                "et 42 jours de recul avant le test sont retenus. Stocks et délais simulés.")
    elif "auto" in source:
        st.info("Accessoires automobiles · Ventes, stocks et délais simulés à Casablanca, Rabat et Marrakech.")
    elif "auto_csv" in source:
        st.caption("Ventes automobiles importées · Stocks initiaux et délais simulés.")
    elif "demo" in source:
        st.info("Historique de démonstration généré. Stocks, délais et ventes de caisse simulés.", icon=":material/info:")
    elif "favorita" in source:
        st.caption("Historique Corporación Favorita · Stocks, délais et ventes de caisse simulés.")
    for col, label, value in zip(st.columns(4), ("Magasins", "Produits", "Unités historiques", "Alertes stock"),
                                 (data["stores"], data["products"], f"{data['units']:,.0f}".replace(",", " "), data["alerts"])):
        col.metric(label, value, border=True)
    if "pieces" in source:
        with st.container(border=True):
            st.subheader("Catalogue des pièces")
            parts = request("/products")
            group = st.selectbox("Famille de pièces", ["Toutes", *sorted({r["family"] for r in parts})])
            part_rows = [{"Désignation": r["name"], "Référence d’origine": r["reference"], "Famille": r["family"]}
                         for r in parts if group == "Toutes" or r["family"] == group]
            st.dataframe(part_rows, hide_index=True, height=245)
    with st.container(border=True):
        st.subheader("Évolution des ventes")
        line(data["trend"], "day", {"historical": "Historique", "simulated": "Rejeu de caisse"})
    if data["acceptance"] is not None:
        st.metric("Taux d’acceptation", f"{data['acceptance']:.0%}", border=True)
    simulation = data.get("stockout_simulation")
    if simulation and simulation["rate"] is not None:
        st.metric("Ruptures évitées · simulation", f"{simulation['rate']:.0%}", border=True,
                  help="Part des couples à risque dont la commande acceptée couvrirait la demande "
                       "jusqu’à sept jours après la livraison supposée.")
    evaluation = request("/metrics")["overall"]
    if evaluation:
        st.subheader("Performance des prévisions")
        table(evaluation, {"horizon": "Horizon (j)", "model": "Modèle", "wape": "WAPE (%)"})


def inventory():
    st.title("Gestion des stocks")
    st.caption("Stocks initiaux et délais de livraison simulés.")
    data = request("/stocks")
    a, b, c, d = st.columns([1.2, 1, 1, 1.5])
    cities = {r["store"]: r["city"] for r in data}
    store = a.selectbox("Magasin", [None, *sorted(cities)],
                        format_func=lambda val: cities[val] if val is not None else "Tous")
    state = b.selectbox("Statut", [None, *STATUS], format_func=lambda val: STATUS.get(val, "Tous"))
    family = c.selectbox("Famille", [None, *sorted({r["family"] for r in data})],
                         format_func=lambda f: f or "Toutes")
    def normalize(value):
        return "".join(ch for ch in unicodedata.normalize("NFKD", value.casefold()) if not unicodedata.combining(ch))
    term = normalize(d.text_input("Pièce ou référence", placeholder="Filtre à huile…").strip())
    filtered = [dict(r, status=STATUS[r["status"]]) for r in data if family is None or r["family"] == family
                if (store is None or r["store"] == store) and (state is None or r["status"] == state)
                and term in normalize(f"{r['item']} {r.get('reference') or ''} {r.get('name') or ''} {r['family']}")]
    if any(r.get("reference") for r in data):
        filtered = [dict(name=r["name"], reference=r["reference"], family=r["family"], city=r["city"],
                         **{k: v for k, v in r.items() if k not in ("item","store","name","reference","city","family")})
                    for r in sorted(filtered, key=lambda r: r["name"])]
        st.caption(f"{len({r['reference'] for r in filtered})} références · {len(filtered)} lignes de stock")
    else:
        for row in filtered:
            row.pop("reference", None)
    table(filtered, dict(store="Magasin", item="Référence", reference="Référence", name="Désignation", family="Famille", city="Ville",
                         quantity="Disponible", lead_days="Délai (j)", daily_demand="Demande (unités/j)",
                         safety_stock="Stock de sécurité",
                         coverage_days="Couverture (j)", status="Statut", recommended="Quantité suggérée"))


def forecasts():
    st.title("Prévisions IA")
    data = request("/stocks")
    if not data:
        st.info("Importer un historique pour sélectionner un produit.")
        return
    a, b, c = st.columns(3)
    cities = {r["store"]: r["city"] for r in data}
    store = a.selectbox("Magasin", sorted(cities), format_func=lambda i: f"{i} · {cities[i]}")
    names = {r["item"]: f"{r.get('name') or 'Produit'} · {r.get('reference') or r['item']}" for r in data if r["store"] == store}
    item = b.selectbox("Produit", sorted(names, key=names.get), format_func=names.get)
    horizon = c.segmented_control("Horizon", [7, 14], default=7, required=True, format_func=lambda n: f"{n} jours")
    data = request("/forecasts", params=dict(store=store, item=item, horizon=horizon))
    if not data:
        st.info("Aucune prévision publiée pour ce couple. Lancer l’entraînement.")
        return
    forecast, backtest = st.tabs(["Prévision future", "Évaluation historique"])
    with forecast:
        line([r for r in data if r["actual"] is None], "day", {"predicted": "Random Forest", "baseline": "Référence"})
    with backtest:
        line([r for r in data if r["actual"] is not None], "day",
             {"predicted": "Random Forest", "baseline": "Référence", "actual": "Réel"})
    metric_data = request("/metrics")
    if metric_data["source"] == "pieces":
        st.caption("Prévisions historiques à partir du 1ᵉʳ novembre 2016 · Promotions non renseignées. Un jour sans ligne de facture compte pour zéro.")
    if metric_data["source"] == "olist":
        st.caption("Olist · Projection historique à partir du 29 août 2018. Les jours sans commande sont comptés à zéro. Promotions non renseignées.")
        st.warning("Les ventes sont peu fréquentes. Consulter les erreurs sur les périodes de test avant toute décision de stock.")
    if metric_data["source"] in ("demo", "auto"):
        st.caption("Prévisions et métriques calculées sur l’historique de démonstration.")
    with st.expander("Erreurs par période de test et par famille", expanded=True):
        periods = [r for r in metric_data.get("periods", []) if r["horizon"] == horizon]
        families = sorted({r["family"] for r in periods})
        if families:
            family = st.selectbox("Famille évaluée", families)
            st.caption("Tous magasins confondus. Une erreur plus faible indique une meilleure prévision.")
            table([dict(r, model="Random Forest" if r["model"] == "random_forest" else "Référence")
                   for r in periods if r["family"] == family],
                  dict(horizon="Horizon (j)", start="Début", end="Fin", family="Famille",
                       model="Modèle", mae="MAE", rmse="RMSE", wape="WAPE (%)"))
        else:
            st.info("Aucune période de test disponible.")
    with st.expander("Métriques par modèle et famille", expanded=True):
        table([r for r in metric_data["overall"] if r["horizon"] == horizon], {"wape": "WAPE (%)"})
        table([r for r in metric_data["families"] if r["horizon"] == horizon], {"wape": "WAPE (%)"})


def replenish():
    st.title("Réapprovisionnement")
    can_decide = st.session_state.session["role"] in ("administrateur", "gestionnaire")
    if can_decide and st.button("Recalculer les recommandations", icon=":material/refresh:"):
        request("/recommendations/refresh", "POST")
    data = request("/recommendations")
    pending = [r for r in data if r["status"] == "pending"]
    now, history = st.tabs(["En attente", "Historique"])
    with now:
        table(pending, dict(store="Magasin", item="N° interne", reference="Référence", name="Pièce", quantity="Quantité", priority="Priorité"))
        if can_decide and pending:
            options = {r["id"]: f"Magasin {r['store']} · {r.get('name') or r['item']} · {r['quantity']} unités" for r in pending}
            choice = st.selectbox("Recommandation à traiter", list(options), format_func=options.get)
            left, right = st.columns(2)
            action = "accepted" if left.button("Accepter", type="primary") else None
            if right.button("Refuser"):
                action = "rejected"
            if action:
                request(f"/recommendations/{choice}/decision", "POST", json={"status": action})
                st.rerun()
    with history:
        table([r for r in data if r["status"] != "pending"], dict(name="Produit", actor="Gestionnaire", decided_at="Date de décision"))


@st.fragment(run_every=5)
def monitoring():
    st.title("Monitoring Big Data")
    data = request("/monitoring")
    st.caption(f"API joignable · Base {data['database']} · Actualisation toutes les 5 secondes")
    for col, row in zip(st.columns(3), data["events"]):
        names = {"pieces": "Jours par pièce et atelier", "olist": "Jours vendeur-produit", "auto_csv": "Ventes importées", "auto": "Accessoires auto simulés", "demo": "Historique généré", "favorita": "Historique Favorita", "simulation": "Ventes simulées"}
        col.metric(names.get(row["source"], row["source"]), row["count"], border=True)
    st.subheader("Dernières ventes de caisse")
    table(data["recent"], empty="Aucune vente reçue. Lancer le simulateur pour alimenter ce tableau.")
    st.subheader("Traitements et qualité")
    table(data["runs"], empty="Aucun traitement enregistré.")
    st.subheader("Services")
    table([{"Service": name, "État": status} for name, status in data["services"].items()])




def accounts():
    if st.session_state.session["role"] != "administrateur":
        st.error("Accès réservé à l’administration.")
        return
    st.title("Utilisateurs")
    st.caption("Gère les accès à StockVision et consulte les dernières actions.")
    if message := st.session_state.pop("access_notice", None):
        st.success(message)
    users = request("/users")
    roles = ["analyste", "gestionnaire", "administrateur"]
    labels = {"analyste": "Consultation des stocks et prévisions",
              "gestionnaire": "Consultation et décisions de réapprovisionnement",
              "administrateur": "Tous les droits, comptes et journal d’audit"}
    roster, create, history = st.tabs(["Comptes", "Créer un compte", "Journal d’audit"])
    with roster:
        table([dict(username=r["username"], role=r["role"].capitalize(),
                    state="Actif" if r["enabled"] else "Suspendu", rights=labels[r["role"]]) for r in users],
              dict(username="Identifiant", role="Rôle", state="État", rights="Droits"))
        others = {r["username"]: r for r in users if r["username"] != st.session_state.session["username"]}
        if others:
            st.subheader("Modifier un compte")
            name = st.selectbox("Compte à modifier", list(others))
            user = others[name]
            with st.form("edit-" + name, clear_on_submit=True):
                a, b = st.columns(2)
                role = a.selectbox("Rôle attribué", roles, index=roles.index(user["role"]),
                                   format_func=str.capitalize, key="role-" + name)
                active = b.selectbox("État", ["Actif", "Suspendu"], index=int(not user["enabled"]),
                                     key="status-" + name) == "Actif"
                password = st.text_input("Nouveau mot de passe", type="password", max_chars=128,
                                         help="Laisser vide pour conserver le mot de passe actuel.")
                confirm = st.text_input("Confirmer le nouveau mot de passe", type="password", max_chars=128)
                st.caption("Tout changement déconnecte ce compte. Le mot de passe doit contenir au moins 12 caractères.")
                if st.form_submit_button("Enregistrer les modifications", type="primary"):
                    changes = {}
                    if role != user["role"]:
                        changes["role"] = role
                    if active != bool(user["enabled"]):
                        changes["enabled"] = active
                    if password:
                        changes["password"] = password
                    if password != confirm or (password and len(password) < 12):
                        st.error("Saisis deux mots de passe identiques de 12 caractères minimum.")
                    elif not changes:
                        st.info("Aucun changement.")
                    else:
                        request("/users/" + name, "PATCH", json=changes)
                        st.session_state.access_notice = f"Compte {name} mis à jour."
                        st.rerun()
    with create:
        with st.form("create-account", clear_on_submit=True):
            username = st.text_input("Identifiant du compte", max_chars=80,
                                     help="Lettres sans accent, chiffres, point, tiret et tiret bas.").strip()
            role = st.selectbox("Rôle", roles, format_func=str.capitalize)
            password = st.text_input("Mot de passe initial", type="password", max_chars=128)
            confirm = st.text_input("Confirmer le mot de passe initial", type="password", max_chars=128)
            st.caption("12 caractères minimum. Le rôle analyste donne uniquement accès à la consultation.")
            if st.form_submit_button("Créer le compte", type="primary"):
                if not username or len(password) < 12 or password != confirm:
                    st.error("Vérifie l’identifiant et les deux mots de passe.")
                else:
                    request("/users", "POST", json=dict(username=username, role=role, password=password))
                    st.session_state.access_notice = f"Compte {username} créé."
                    st.rerun()
    with history:
        actions = {"login": "Connexion", "create_user": "Création de compte", "change_role": "Changement de rôle",
                   "disable_user": "Suspension", "enable_user": "Réactivation", "reset_password": "Mot de passe réinitialisé",
                   "accepted": "Commande acceptée", "rejected": "Commande refusée"}
        st.caption("100 dernières actions, de la plus récente à la plus ancienne.")
        table([dict(date=r["created_at"], actor=r["actor"], action=actions.get(r["action"], r["action"]),
                    target=r["target"]) for r in request("/audit")],
              dict(date="Date", actor="Utilisateur", action="Action", target="Cible"))
