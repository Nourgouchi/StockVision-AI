import json

import pandas as pd
import streamlit as st

from stockvision.ui import request


def catalogue():
    st.title("Catalogue et confidentialité")
    assets, privacy = st.tabs(["Dictionnaire de données", "Mes données"])
    with assets:
        data = pd.DataFrame(request("/catalog"))
        st.caption("Schémas SQL lus en direct et contrats Delta déclarés. Aucune valeur métier affichée.")
        left, right = st.columns(2)
        selected = left.multiselect("Jeux de données", sorted(data.asset.unique()))
        search = right.text_input("Rechercher un champ, une origine ou un responsable")
        if selected:
            data = data[data.asset.isin(selected)]
        if search:
            data = data[data.apply(lambda r: search.casefold() in " ".join(r).casefold(), axis=1)]
        st.write(f"{data.asset.nunique()} jeux de données · {len(data)} champs")
        data.columns = ["Jeu", "Champ", "Type", "Origine", "Responsable", "Finalité",
                        "Définition", "Classification", "Stockage", "Actualisation"]
        st.dataframe(data, hide_index=True, use_container_width=True)
        st.download_button("Exporter la sélection", data.to_csv(index=False).encode("utf-8-sig"),
                           "catalogue.csv", "text/csv")
    with privacy:
        st.write("Ton compte sert à contrôler les accès et à attribuer les décisions. "
                 "Les journaux ont une durée cible de 90 jours et les auteurs des décisions de 365 jours. "
                 "Contacte l’administrateur du projet pour une correction ou une demande d’effacement.")
        if st.button("Préparer mon export personnel"):
            st.download_button("Télécharger mes données", json.dumps(request("/privacy/me"),
                               ensure_ascii=False, indent=2), "mes-donnees.json", "application/json")
        if st.session_state.session["role"] == "administrateur":
            counts = request("/privacy/retention")
            st.subheader("Échéances de conservation")
            st.caption("Simulation sans suppression")
            st.write(f"{counts['audit']} traces à effacer · {counts['decisions']} décisions à dissocier")
