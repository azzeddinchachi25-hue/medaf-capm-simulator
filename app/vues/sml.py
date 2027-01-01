"""Onglet « Graphiques & SML » : droite de marché et barres attendu vs requis."""

from __future__ import annotations

import streamlit as st

from app.charts import figure_attendu_vs_requis, figure_sml
from app.state import ContexteSimulation
from app.ui import (
    html_contexte_marche,
    html_info_sml,
    html_panneau_erreurs,
    html_points_cles,
    html_section_titre,
)
from core import CAPMResult, formater_beta, formater_points, formater_pourcentage

CONFIG_PLOTLY = {"displayModeBar": False, "responsive": True}


def _alt_sml(resultat: CAPMResult) -> str:
    """Description textuelle de la SML pour les lecteurs d'écran."""
    a, b = resultat.titre_a, resultat.titre_b
    return (
        f"Droite SML : Rf = {formater_pourcentage(resultat.rf)} à bêta 0 ; "
        f"marché M à bêta 1, E(R_M) = {formater_pourcentage(resultat.marche.rendement_attendu)}. "
        f"Titre A : bêta {formater_beta(a.beta)}, E(R) = {formater_pourcentage(a.rendement_attendu)}, "
        f"requis = {formater_pourcentage(a.rendement_requis)}, alpha = {formater_points(a.alpha)}, "
        f"{a.diagnostic.libelle.lower()}. "
        f"Titre B : bêta {formater_beta(b.beta)}, E(R) = {formater_pourcentage(b.rendement_attendu)}, "
        f"requis = {formater_pourcentage(b.rendement_requis)}, alpha = {formater_points(b.alpha)}, "
        f"{b.diagnostic.libelle.lower()}."
    )


def _alt_barres(resultat: CAPMResult) -> str:
    """Description textuelle des barres attendu vs requis pour les lecteurs d'écran."""
    a, b = resultat.titre_a, resultat.titre_b
    return (
        "Barres groupées rendement attendu contre rendement requis : "
        f"titre A, attendu {formater_pourcentage(a.rendement_attendu)} contre requis "
        f"{formater_pourcentage(a.rendement_requis)} (alpha {formater_points(a.alpha)}) ; "
        f"titre B, attendu {formater_pourcentage(b.rendement_attendu)} contre requis "
        f"{formater_pourcentage(b.rendement_requis)} (alpha {formater_points(b.alpha)})."
    )


def rendre_onglet_sml(ctx: ContexteSimulation) -> None:
    """Affiche la SML et les barres attendu vs requis pour le contexte courant."""
    st.html(
        html_section_titre(
            "Graphiques",
            "Droite de marché (SML) & écarts",
            "La droite SML relie Rf (β = 0) au marché M (β = 1) et se prolonge pour "
            "tout bêta. Chaque titre est positionné selon son bêta et son rendement "
            "attendu ; son alpha se lit comme l'écart vertical à la droite.",
        )
    )

    if ctx.resultat is None:
        st.html(
            html_panneau_erreurs(
                ctx.erreurs,
                titre="Graphiques indisponibles — le calcul est bloqué",
            )
        )
        st.html(
            '<div class="panneau-info">Corrigez les contrôles dans l\'onglet '
            "« Scénarios A vs B » : la SML et les barres se mettront à jour "
            "automatiquement dès que les hypothèses seront valides.</div>"
        )
        return

    resultat = ctx.resultat
    st.html(html_contexte_marche(resultat))

    st.plotly_chart(
        figure_sml(resultat),
        key="graphique_sml",
        theme=None,
        width="stretch",
        config=CONFIG_PLOTLY,
        alt=_alt_sml(resultat),
    )
    st.html(
        '<div class="legende-graphique">'
        "<strong>Lecture :</strong> point plein = rendement attendu E(R) du titre ; "
        "cercle ouvert = rendement requis par le MEDAF au même bêta, situé sur la droite ; "
        "segment pointillé = <strong>alpha de Jensen</strong> (E(R) − requis), vert si "
        "α &gt; 0 (sous-évalué), rouge si α &lt; 0 (surévalué), gris si le titre est proche "
        "de l'équilibre. Survolez chaque point pour retrouver β, E(R), le requis et α."
        "</div>"
    )

    colonne_graphique, colonne_lecture = st.columns([1.55, 1.0], gap="medium")
    with colonne_graphique:
        st.html(
            html_section_titre(
                "Attendu vs requis",
                "Rendement attendu et rendement requis",
                "Barres groupées par titre ; l'écart signé au-dessus de chaque groupe "
                "est l'alpha de Jensen.",
                niveau=3,
            )
        )
        st.plotly_chart(
            figure_attendu_vs_requis(resultat),
            key="graphique_barres",
            theme=None,
            width="stretch",
            config=CONFIG_PLOTLY,
            alt=_alt_barres(resultat),
        )
        st.html(
            '<div class="legende-graphique">'
            "La barre pleine (couleur du titre) est le rendement attendu E(R) ; la barre "
            "hachurée est le rendement requis par le MEDAF. Un titre dont la barre pleine "
            "dépasse la barre hachurée présente un alpha positif (sous-évalué)."
            "</div>"
        )
    with colonne_lecture:
        st.html(html_points_cles(resultat))

    st.html(html_info_sml())
