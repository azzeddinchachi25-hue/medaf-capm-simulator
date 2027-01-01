"""Graphiques Plotly de l'application : droite SML et barres attendu vs requis.

Les fonctions sont pures : elles reçoivent un ``CAPMResult`` et retournent une
figure Plotly, sans dépendre de Streamlit (testables directement).
"""

from __future__ import annotations

import plotly.graph_objects as go

from core import (
    CAPMResult,
    Diagnostic,
    formater_beta,
    formater_points,
    formater_pourcentage,
)

COULEUR_A = "#2563eb"
COULEUR_B = "#d97706"
COULEUR_MARCHE = "#0f172a"
COULEUR_RF = "#0f766e"
COULEUR_SML = "#64748b"
COULEUR_GRILLE = "#eef2f7"
COULEUR_AXE = "#cbd5e1"
COULEUR_TEXTE = "#0f172a"
COULEUR_REQUIS_BARRE = "#e2e8f0"
COULEUR_REQUIS_CONTOUR = "#64748b"

COULEUR_DIAGNOSTIC = {
    Diagnostic.SOUS_EVALUE: "#0b7a53",  # vert : titre sous-évalué (alpha positif)
    Diagnostic.SUR_EVALUE: "#b42318",  # rouge : titre surévalué (alpha négatif)
    Diagnostic.EQUILIBRE: "#64748b",  # gris : proche de l'équilibre
}

POLICE = "Inter, 'Segoe UI', system-ui, -apple-system, sans-serif"


def couleur_actif(cle: str) -> str:
    """Couleur identitaire d'un titre (A en bleu, B en orange)."""
    return COULEUR_A if cle == "A" else COULEUR_B


def couleur_diagnostic(diagnostic: Diagnostic) -> str:
    """Couleur associée au diagnostic alpha (vert / rouge / gris)."""
    return COULEUR_DIAGNOSTIC[diagnostic]


def _mise_en_page_commune(figure: go.Figure) -> None:
    figure.update_layout(
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="#ffffff",
        font=dict(family=POLICE, color=COULEUR_TEXTE, size=13),
        hoverlabel=dict(
            bgcolor=COULEUR_MARCHE,
            bordercolor=COULEUR_MARCHE,
            font=dict(family=POLICE, color="#ffffff", size=12.5),
        ),
        separators=",\u202f",
    )


def figure_sml(resultat: CAPMResult) -> go.Figure:
    """Droite de marché (SML) avec Rf, M, A et B, et écarts α de Jensen.

    * Rf est placé en (β = 0 ; Rf) ;
    * M est placé en (β = 1 ; E(R_M)) ;
    * chaque titre est placé en (β_i ; E(R_i)) ; un cercle ouvert marque son
      rendement requis en (β_i ; Requis_i), sur la droite SML, et un segment
      pointillé relie les deux points : sa longueur signée est l'alpha.
    """
    rf = resultat.rf
    e_m = resultat.marche.rendement_attendu
    prime = resultat.marche.prime_marche
    a, b = resultat.titre_a, resultat.titre_b

    # --- Bornes de l'axe des bêtas -----------------------------------------
    betas = [a.beta, b.beta]
    x_min_donnees = min(0.0, *betas)
    x_max_donnees = max(1.0, *betas)
    etendue_x = max(x_max_donnees - x_min_donnees, 1e-6)
    x_min = x_min_donnees - 0.14 * etendue_x
    x_max = x_max_donnees + 0.16 * etendue_x

    def y_sml(beta: float) -> float:
        """Rendement requis par le MEDAF en %, pour un bêta donné."""
        return (rf + beta * prime) * 100.0

    # --- Bornes de l'axe des rendements (%) --------------------------------
    valeurs_y = [rf * 100.0, e_m * 100.0, y_sml(x_min), y_sml(x_max)]
    for actif in (a, b):
        valeurs_y.extend([actif.rendement_attendu * 100.0, actif.rendement_requis * 100.0])
    y_min_donnees, y_max_donnees = min(valeurs_y), max(valeurs_y)
    etendue_y = y_max_donnees - y_min_donnees
    if etendue_y < 1e-9:
        etendue_y = 0.02  # ± 1 point de pourcentage autour d'une droite plate
    y_min = y_min_donnees - 0.22 * etendue_y
    y_max = y_max_donnees + 0.26 * etendue_y

    figure = go.Figure()

    # 1. Droite de marché (SML)
    figure.add_trace(
        go.Scatter(
            x=[x_min, x_max],
            y=[y_sml(x_min), y_sml(x_max)],
            mode="lines",
            name="Droite de marché (MEDAF)",
            line=dict(color=COULEUR_SML, width=2.6),
            hoverinfo="skip",
            meta={"role": "sml"},
        )
    )

    # 2. Taux sans risque Rf (β = 0)
    figure.add_trace(
        go.Scatter(
            x=[0.0],
            y=[rf * 100.0],
            mode="markers",
            name="Rf",
            marker=dict(
                size=14,
                color=COULEUR_RF,
                symbol="diamond",
                line=dict(color="#ffffff", width=1.8),
            ),
            hovertemplate=(
                "<b>Taux sans risque Rf</b><br>β = 0"
                f"<br>Rf = {formater_pourcentage(rf)}<extra></extra>"
            ),
            meta={"role": "rf"},
        )
    )

    # 3. Marché M (β = 1)
    figure.add_trace(
        go.Scatter(
            x=[1.0],
            y=[e_m * 100.0],
            mode="markers",
            name="M — marché",
            marker=dict(
                size=15,
                color=COULEUR_MARCHE,
                symbol="square",
                line=dict(color="#ffffff", width=1.8),
            ),
            hovertemplate=(
                "<b>Marché M</b><br>β = 1"
                f"<br>E(R_M) = {formater_pourcentage(e_m)}"
                f"<br>Prime de marché = {formater_points(prime)}<extra></extra>"
            ),
            meta={"role": "marche"},
        )
    )

    # 4. Titres A et B : point attendu, rendement requis, écart alpha
    annotations: list[dict] = []

    # Étiquettes Rf et M, placées du côté libre de la droite selon la pente.
    sens = 1.0 if prime >= 0.0 else -1.0
    annotations.append(
        dict(
            x=0.0,
            y=rf * 100.0,
            xref="x",
            yref="y",
            text=f"<b>Rf</b> = {formater_pourcentage(rf)}",
            showarrow=False,
            xanchor="left",
            xshift=10,
            yanchor="top" if sens > 0 else "bottom",
            yshift=-12 * sens,
            font=dict(family=POLICE, size=12.5, color=COULEUR_RF),
        )
    )
    annotations.append(
        dict(
            x=1.0,
            y=e_m * 100.0,
            xref="x",
            yref="y",
            text=f"<b>M — marché</b><br>E(R_M) = {formater_pourcentage(e_m)}",
            showarrow=False,
            xanchor="right",
            xshift=-8,
            yanchor="bottom" if sens > 0 else "top",
            yshift=10 * sens,
            font=dict(family=POLICE, size=12.5, color=COULEUR_MARCHE),
        )
    )

    for actif, autre in ((a, b), (b, a)):
        beta = actif.beta
        y_attendu = actif.rendement_attendu * 100.0
        y_requis = actif.rendement_requis * 100.0
        couleur_actif_courant = couleur_actif(actif.cle)
        couleur_alpha = couleur_diagnostic(actif.diagnostic)

        # Segment vertical : écart entre rendement attendu et rendement requis.
        figure.add_trace(
            go.Scatter(
                x=[beta, beta],
                y=[y_attendu, y_requis],
                mode="lines",
                line=dict(color=couleur_alpha, width=3.2, dash="dot"),
                showlegend=False,
                hoverinfo="skip",
                meta={"role": "alpha", "cle": actif.cle},
            )
        )

        # Rendement requis : point sur la droite SML (cercle ouvert).
        figure.add_trace(
            go.Scatter(
                x=[beta],
                y=[y_requis],
                mode="markers",
                marker=dict(
                    symbol="circle-open",
                    size=12,
                    color=couleur_alpha,
                    line=dict(width=2.2),
                ),
                showlegend=False,
                hovertemplate=(
                    f"{actif.libelle} — rendement requis : "
                    f"{formater_pourcentage(actif.rendement_requis)}<extra></extra>"
                ),
                meta={"role": "requis", "cle": actif.cle},
            )
        )

        # Point du titre : rendement attendu.
        figure.add_trace(
            go.Scatter(
                x=[beta],
                y=[y_attendu],
                mode="markers",
                name=actif.libelle,
                marker=dict(
                    size=15,
                    color=couleur_actif_courant,
                    line=dict(color="#ffffff", width=2.2),
                ),
                hovertemplate=(
                    f"<b>{actif.libelle}</b>"
                    f"<br>β = {formater_beta(actif.beta)}"
                    f"<br>E(R) = {formater_pourcentage(actif.rendement_attendu)}"
                    f"<br>Requis = {formater_pourcentage(actif.rendement_requis)}"
                    f"<br>α = {formater_points(actif.alpha)}<extra></extra>"
                ),
                meta={"role": "actif", "cle": actif.cle},
            )
        )

        # Étiquette du point : sous le point si alpha < 0 (segment vers le haut),
        # au-dessus si alpha > 0 (segment vers le bas).
        if actif.alpha > 0.0:
            yanchor_point, yshift_point = "bottom", 12
        else:
            yanchor_point, yshift_point = "top", -12
        annotations.append(
            dict(
                x=beta,
                y=y_attendu,
                xref="x",
                yref="y",
                text=(
                    f"<b>{actif.libelle}</b>"
                    f"<br>E(R) = {formater_pourcentage(actif.rendement_attendu)}"
                ),
                showarrow=False,
                xanchor="center",
                yanchor=yanchor_point,
                yshift=yshift_point,
                font=dict(family=POLICE, size=12.5, color=couleur_actif_courant),
            )
        )

        # Étiquette de l'alpha, au milieu du segment, du côté extérieur
        # (à droite pour le titre au bêta le plus élevé, à gauche pour l'autre).
        a_droite = beta >= autre.beta
        annotations.append(
            dict(
                x=beta,
                y=(y_attendu + y_requis) / 2.0,
                xref="x",
                yref="y",
                text=f"<b>α {actif.cle} = {formater_points(actif.alpha)}</b>",
                showarrow=False,
                xanchor="left" if a_droite else "right",
                xshift=14 if a_droite else -14,
                yanchor="middle",
                font=dict(family=POLICE, size=12.5, color=couleur_alpha),
            )
        )

    figure.update_layout(
        height=560,
        margin=dict(l=78, r=24, t=78, b=58),
        legend=dict(
            orientation="h",
            yanchor="bottom",
            y=1.02,
            xanchor="left",
            x=0.0,
            bgcolor="rgba(255,255,255,0)",
            font=dict(size=12.5),
            itemsizing="constant",
        ),
        annotations=annotations,
        xaxis=dict(
            title=dict(text="Bêta (β) — sensibilité au marché", font=dict(size=13)),
            range=[x_min, x_max],
            gridcolor=COULEUR_GRILLE,
            zeroline=False,
            linecolor=COULEUR_AXE,
            ticks="outside",
            tickcolor=COULEUR_AXE,
            tickformat=".2f",
            automargin=True,
            fixedrange=True,
        ),
        yaxis=dict(
            title=dict(text="Rendement attendu E(R) en %", font=dict(size=13)),
            range=[y_min, y_max],
            gridcolor=COULEUR_GRILLE,
            zeroline=True,
            zerolinecolor=COULEUR_AXE,
            zerolinewidth=1,
            linecolor=COULEUR_AXE,
            ticks="outside",
            tickcolor=COULEUR_AXE,
            tickformat=".1f",
            ticksuffix=" %",
            automargin=True,
            fixedrange=True,
        ),
    )
    _mise_en_page_commune(figure)
    return figure


def figure_attendu_vs_requis(resultat: CAPMResult) -> go.Figure:
    """Barres groupées : rendement attendu E(R) contre rendement requis (MEDAF)."""
    actifs = list(resultat.actifs)
    noms = [actif.libelle for actif in actifs]
    attendus = [actif.rendement_attendu * 100.0 for actif in actifs]
    requis = [actif.rendement_requis * 100.0 for actif in actifs]
    couleurs = [couleur_actif(actif.cle) for actif in actifs]

    figure = go.Figure()

    figure.add_trace(
        go.Bar(
            name="Rendement attendu E(R)",
            x=noms,
            y=attendus,
            marker=dict(color=couleurs, line=dict(color="#ffffff", width=1.5)),
            text=[formater_pourcentage(actif.rendement_attendu) for actif in actifs],
            textposition="outside",
            textfont=dict(family=POLICE, size=12.5, color=COULEUR_TEXTE),
            cliponaxis=False,
            customdata=[formater_pourcentage(actif.rendement_attendu) for actif in actifs],
            hovertemplate=(
                "<b>%{x}</b><br>Rendement attendu : %{customdata}<extra></extra>"
            ),
            meta={"role": "attendu"},
        )
    )
    figure.add_trace(
        go.Bar(
            name="Rendement requis (MEDAF)",
            x=noms,
            y=requis,
            marker=dict(
                color=COULEUR_REQUIS_BARRE,
                line=dict(color=COULEUR_REQUIS_CONTOUR, width=1.2),
                pattern=dict(shape="/", fgcolor="#cbd5e1", solidity=0.25),
            ),
            text=[formater_pourcentage(actif.rendement_requis) for actif in actifs],
            textposition="outside",
            textfont=dict(family=POLICE, size=12.5, color="#334155"),
            cliponaxis=False,
            customdata=[formater_pourcentage(actif.rendement_requis) for actif in actifs],
            hovertemplate=(
                "<b>%{x}</b><br>Rendement requis : %{customdata}<extra></extra>"
            ),
            meta={"role": "requis"},
        )
    )

    # Bornes verticales avec marge pour les étiquettes de valeurs et d'alpha.
    valeurs = attendus + requis
    min_v, max_v = min(0.0, *valeurs), max(0.0, *valeurs)
    etendue = max(max_v - min_v, 1e-6)
    marge = max(0.35 * etendue, 0.35)
    y_min = min_v - (1.3 * marge if min_v < 0.0 else 0.3 * marge)
    y_max = max_v + (1.3 * marge if max_v > 0.0 else 0.3 * marge)

    annotations: list[dict] = []
    for actif in actifs:
        sommet = max(actif.rendement_attendu, actif.rendement_requis) * 100.0
        vers_le_haut = sommet >= 0.0
        annotations.append(
            dict(
                x=actif.libelle,
                y=sommet,
                xref="x",
                yref="y",
                text=f"<b>α = {formater_points(actif.alpha)}</b>",
                showarrow=False,
                xanchor="center",
                yanchor="bottom" if vers_le_haut else "top",
                yshift=34 if vers_le_haut else -34,
                font=dict(
                    family=POLICE,
                    size=13,
                    color=couleur_diagnostic(actif.diagnostic),
                ),
            )
        )

    figure.update_layout(
        height=430,
        margin=dict(l=70, r=22, t=62, b=44),
        barmode="group",
        bargap=0.36,
        bargroupgap=0.08,
        legend=dict(
            orientation="h",
            yanchor="bottom",
            y=1.02,
            xanchor="left",
            x=0.0,
            bgcolor="rgba(255,255,255,0)",
            font=dict(size=12.5),
        ),
        annotations=annotations,
        xaxis=dict(
            type="category",
            showgrid=False,
            zeroline=False,
            linecolor=COULEUR_AXE,
            ticks="",
            automargin=True,
            fixedrange=True,
        ),
        yaxis=dict(
            title=dict(text="Rendement (%)", font=dict(size=13)),
            range=[y_min, y_max],
            gridcolor=COULEUR_GRILLE,
            zeroline=True,
            zerolinecolor="#94a3b8",
            zerolinewidth=1,
            linecolor=COULEUR_AXE,
            ticks="outside",
            tickcolor=COULEUR_AXE,
            tickformat=".1f",
            ticksuffix=" %",
            automargin=True,
            fixedrange=True,
        ),
    )
    _mise_en_page_commune(figure)
    return figure
