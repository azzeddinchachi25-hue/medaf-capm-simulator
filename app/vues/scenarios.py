"""Onglet « Scénarios A vs B » : saisie, contrôles et comparatif côte à côte."""

from __future__ import annotations

from typing import Any

import streamlit as st

from app.state import (
    ContexteSimulation,
    callback_normaliser,
    callback_reinitialiser,
    construire_contexte,
    dataframe_affichage,
    dataframe_vers_scenarios,
)
from app.ui import (
    html_carte_actif,
    html_ecarts,
    html_note_unite,
    html_panneau_erreurs,
    html_section_titre,
    html_tableau_detail,
)


def configuration_colonnes(unite: str) -> dict[str, Any]:
    """Configuration des colonnes de l'éditeur, libellés explicites selon l'unité."""
    if unite == "pct":
        suffixe = "(%)"
        format_taux = "%.2f"
        pas_taux = 0.1
    else:
        suffixe = "(déc.)"
        format_taux = "%.4f"
        pas_taux = 0.001

    return {
        "nom": st.column_config.TextColumn(
            "Scénario",
            help="Libellé du scénario (facultatif).",
            width="medium",
        ),
        "probabilite": st.column_config.NumberColumn(
            "P",
            help=(
                "Probabilité du scénario, en fraction entre 0 et 1. "
                "La somme des P est contrôlée à ± 0,001 près."
            ),
            format="%.4f",
            step=0.01,
            width="small",
        ),
        "r_marche": st.column_config.NumberColumn(
            f"R_M {suffixe}",
            help="Rendement du marché sur ce scénario : identique pour A et B.",
            format=format_taux,
            step=pas_taux,
            width="small",
        ),
        "r_a": st.column_config.NumberColumn(
            f"R_A {suffixe}",
            help="Rendement du titre A sur ce scénario.",
            format=format_taux,
            step=pas_taux,
            width="small",
        ),
        "r_b": st.column_config.NumberColumn(
            f"R_B {suffixe}",
            help="Rendement du titre B sur ce scénario.",
            format=format_taux,
            step=pas_taux,
            width="small",
        ),
    }


def rendre_onglet_scenarios() -> ContexteSimulation:
    """Affiche l'onglet et retourne le contexte de simulation à jour.

    Le contexte est calculé après relecture du tableau édité : le bandeau de
    contrôle, le comparatif et l'onglet SML partagent ainsi exactement le même
    instantané de données.
    """
    st.html(
        html_section_titre(
            "Étape 1 · Hypothèses",
            "Scénarios & probabilités",
            "Renseignez les probabilités et les rendements de chaque scénario. "
            "Le marché (P, R_M) est commun aux deux titres. Ajoutez ou supprimez "
            "des lignes avec les commandes du tableau.",
        )
    )

    flash = st.session_state.pop("flash", None)
    if flash is not None:
        niveau, message = flash[0], flash[1]
        titre = flash[2] if len(flash) > 2 else "Contrôle refusé"
        if niveau == "success":
            st.success(message)
        else:
            st.html(html_panneau_erreurs([message], titre=titre))

    colonne_normaliser, colonne_reinitialiser, colonne_note = st.columns(
        [1.15, 1.45, 2.2], vertical_alignment="center", gap="small"
    )
    with colonne_normaliser:
        st.button(
            "Normaliser les probabilités",
            key="bouton_normaliser",
            on_click=callback_normaliser,
            type="primary",
            width="stretch",
            help=(
                "Divise chaque probabilité P par la somme des P. Refusé si une "
                "probabilité est manquante, hors de [0, 1] ou si la somme est nulle."
            ),
        )
    with colonne_reinitialiser:
        st.button(
            "Recharger le cas de référence",
            key="bouton_reinitialiser",
            on_click=callback_reinitialiser,
            width="stretch",
            help="Restaure les trois scénarios fictifs du cas test et Rf = 5 %.",
        )
    unite = st.session_state["unite_taux"]
    with colonne_note:
        st.html(html_note_unite(unite))

    revision = int(st.session_state["revision"])
    df_affiche = dataframe_affichage(st.session_state["scenarios"], unite)

    with st.container(border=True):
        edite = st.data_editor(
            df_affiche,
            key=f"editeur_scenarios_{revision}",
            num_rows="dynamic",
            hide_index=True,
            width="stretch",
            row_height=44,
            column_config=configuration_colonnes(unite),
        )

    # Relecture du tableau édité : l'état canonique est mis à jour avant tout calcul.
    scenarios = dataframe_vers_scenarios(edite, unite)
    st.session_state["scenarios"] = scenarios

    ctx = construire_contexte(
        scenarios=scenarios,
        rf=st.session_state["rf"],
        unite=unite,
    )

    if not ctx.calcul_valide:
        st.html(html_panneau_erreurs(ctx.erreurs))
        st.html(
            '<div class="panneau-info">Le calcul, le comparatif et les graphiques '
            "restent bloqués tant que ces contrôles ne sont pas satisfaits. "
            "Corrigez les cellules concernées, ajustez Rf dans la barre latérale, "
            "ou utilisez « Normaliser les probabilités » si l'écart porte sur ΣP.</div>"
        )
        return ctx

    resultat = ctx.resultat
    assert resultat is not None  # garanti par ctx.calcul_valide
    st.html(
        html_section_titre(
            "Étape 2 · Lecture comparative",
            "Deux titres, un même marché",
            "Rendements attendus, bêta, rendement requis et alpha de Jensen : "
            "comparaison côte à côte et écarts calculés comme A − B.",
        )
    )
    colonne_a, colonne_b = st.columns(2, gap="medium")
    with colonne_a:
        st.html(html_carte_actif(resultat.titre_a))
    with colonne_b:
        st.html(html_carte_actif(resultat.titre_b))

    st.html(html_ecarts(resultat))
    st.html(html_tableau_detail(resultat))
    return ctx
