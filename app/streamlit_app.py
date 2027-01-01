"""Point d'entrée Streamlit de l'application MEDAF/CAPM.

Lancement depuis la racine du projet :

    streamlit run app/streamlit_app.py
"""

from __future__ import annotations

import sys
from pathlib import Path

# Permet « streamlit run app/streamlit_app.py » quel que soit le répertoire courant.
RACINE_PROJET = Path(__file__).resolve().parents[1]
if str(RACINE_PROJET) not in sys.path:
    sys.path.insert(0, str(RACINE_PROJET))

import streamlit as st  # noqa: E402

from app.state import (  # noqa: E402
    LIBELLES_UNITES,
    UNITES,
    callback_changement_unite,
    convertir_vers_affichage,
    convertir_vers_decimal,
    initialiser_etat,
)
from app.ui import (  # noqa: E402
    html_avertissement_sidebar,
    html_bandeau_controle,
    html_entete,
    html_marque_sidebar,
    html_pied_de_page,
    injecter_styles,
)
from app.vues.analyse import rendre_onglet_analyse  # noqa: E402
from app.vues.export import rendre_onglet_export  # noqa: E402
from app.vues.import_marches import rendre_onglet_import  # noqa: E402
from app.vues.scenarios import rendre_onglet_scenarios  # noqa: E402
from app.vues.sml import rendre_onglet_sml  # noqa: E402


def configurer_page() -> None:
    st.set_page_config(
        page_title="MEDAF / CAPM — Simulation A vs B",
        page_icon="📈",
        layout="wide",
        initial_sidebar_state="expanded",
    )


def rendre_barre_laterale() -> None:
    """Paramètres globaux : unité des taux et taux sans risque Rf."""
    with st.sidebar:
        st.html(html_marque_sidebar())
        st.markdown("#### Paramètres")
        st.radio(
            "Unité des taux",
            options=list(UNITES),
            format_func=lambda code: LIBELLES_UNITES[code],
            key="unite_taux",
            on_change=callback_changement_unite,
            help=(
                "Unité de saisie et d'affichage des taux (Rf et rendements). "
                "Le moteur conserve en interne des valeurs décimales."
            ),
        )

        unite = st.session_state["unite_taux"]
        revision = int(st.session_state["revision"])
        rf_affiche = convertir_vers_affichage(st.session_state["rf"], unite)

        if unite == "pct":
            format_nombre = "%.2f"
            pas = 0.1
            aide = "Rf saisi en % : 5,00 correspond à 5 %."
            exemple = "ex. 5,00"
        else:
            format_nombre = "%.4f"
            pas = 0.001
            aide = "Rf saisi en décimal : 0,0500 correspond à 5 %."
            exemple = "ex. 0,0500"

        rf_saisi = st.number_input(
            "Taux sans risque Rf",
            value=rf_affiche,
            step=pas,
            format=format_nombre,
            key=f"rf_saisie_{revision}_{unite}",
            help="Taux sans risque du MEDAF : rendement requis = Rf + β × (E(R_M) − Rf).",
            placeholder=exemple,
        )
        # Conversion explicite vers l'état canonique décimal.
        st.session_state["rf"] = convertir_vers_decimal(rf_saisi, unite)
        st.caption(aide)

        st.divider()
        st.markdown("**Repères de calcul**")
        st.markdown(
            "- Moments pondérés par P, sans correction n−1\n"
            "- Marché (P, R_M) unique, commun à A et B\n"
            "- Seuil de diagnostic : ± 0,10 point d'alpha\n"
            "- Somme des P contrôlée à ± 0,001 près"
        )
        st.divider()
        st.html(html_avertissement_sidebar())


def main() -> None:
    configurer_page()
    initialiser_etat()
    injecter_styles()
    rendre_barre_laterale()

    st.html(html_entete())

    # Le bandeau est placé au-dessus des onglets mais rempli après le rendu de
    # l'onglet Scénarios, afin de refléter immédiatement les cellules éditées.
    bandeau = st.empty()
    (
        onglet_scenarios,
        onglet_import,
        onglet_sml,
        onglet_analyse,
        onglet_export,
    ) = st.tabs(
        [
            "Scénarios A vs B",
            "Import marchés",
            "Graphiques & SML",
            "Analyse & Transparence",
            "Import/Export",
        ]
    )

    with onglet_scenarios:
        ctx = rendre_onglet_scenarios()

    with bandeau.container():
        st.html(html_bandeau_controle(ctx))

    with onglet_import:
        rendre_onglet_import(ctx)

    with onglet_sml:
        rendre_onglet_sml(ctx)

    with onglet_analyse:
        rendre_onglet_analyse(ctx)

    with onglet_export:
        rendre_onglet_export(ctx)

    st.html(html_pied_de_page())


main()
