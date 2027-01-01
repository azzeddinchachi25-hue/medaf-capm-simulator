"""Graphiques Plotly : géométrie de la SML, points Rf / M / A / B et écarts α."""

from __future__ import annotations

from dataclasses import replace

import pytest

from app.charts import (
    COULEUR_A,
    COULEUR_B,
    COULEUR_DIAGNOSTIC,
    COULEUR_MARCHE,
    COULEUR_RF,
    figure_attendu_vs_requis,
    figure_sml,
)
from core import (
    CAPMResult,
    Diagnostic,
    Scenario,
    calculer_capm,
    formater_points,
    formater_pourcentage,
)
from tests.conftest import RF_REFERENCE, scenarios_reference

VERT = COULEUR_DIAGNOSTIC[Diagnostic.SOUS_EVALUE]
ROUGE = COULEUR_DIAGNOSTIC[Diagnostic.SUR_EVALUE]
GRIS = COULEUR_DIAGNOSTIC[Diagnostic.EQUILIBRE]


def _trace(figure: object, role: str, cle: str | None = None) -> object:
    for trace in figure.data:  # type: ignore[attr-defined]
        meta = trace.meta or {}
        if meta.get("role") == role and (cle is None or meta.get("cle") == cle):
            return trace
    raise AssertionError(f"Trace absente : role={role!r}, cle={cle!r}")


def _avec_rendements_a(rendements_a: list[float]) -> CAPMResult:
    scenarios = tuple(
        replace(scenario, r_a=r_a)
        for scenario, r_a in zip(scenarios_reference(), rendements_a)
    )
    return calculer_capm(scenarios, RF_REFERENCE)


# ---------------------------------------------------------------------------
# SML
# ---------------------------------------------------------------------------


def test_sml_droite_passe_par_rf_et_le_marche(resultat_ref: CAPMResult) -> None:
    figure = figure_sml(resultat_ref)
    sml = _trace(figure, "sml")
    x = list(sml.x)
    y = list(sml.y)
    assert x[0] < 0.0 < 1.0 < x[1]  # la droite couvre Rf (β = 0), M (β = 1) et les titres
    pente = (y[1] - y[0]) / (x[1] - x[0])
    assert pente == pytest.approx(5.0, abs=1e-9)  # prime de marché : 5 points par unité de bêta
    assert y[0] + pente * (0.0 - x[0]) == pytest.approx(5.0, abs=1e-9)
    assert y[0] + pente * (1.0 - x[0]) == pytest.approx(10.0, abs=1e-9)
    assert sml.showlegend is not False


def test_sml_points_rf_marche_et_titres(resultat_ref: CAPMResult) -> None:
    figure = figure_sml(resultat_ref)

    rf = _trace(figure, "rf")
    assert list(rf.x) == [0.0]
    assert list(rf.y) == pytest.approx([5.0])
    assert rf.marker.color == COULEUR_RF
    assert rf.marker.symbol == "diamond"

    marche = _trace(figure, "marche")
    assert list(marche.x) == [1.0]
    assert list(marche.y) == pytest.approx([10.0])
    assert marche.marker.color == COULEUR_MARCHE
    assert marche.marker.symbol == "square"

    actif_a = _trace(figure, "actif", "A")
    assert list(actif_a.x) == pytest.approx([1.6])
    assert list(actif_a.y) == pytest.approx([12.0])
    assert actif_a.marker.color == COULEUR_A
    assert actif_a.name == "Titre A"

    actif_b = _trace(figure, "actif", "B")
    assert list(actif_b.x) == pytest.approx([7 / 15])
    assert list(actif_b.y) == pytest.approx([9.0])
    assert actif_b.marker.color == COULEUR_B
    assert actif_b.name == "Titre B"


def test_sml_rendements_requis_et_ecarts_alpha(resultat_ref: CAPMResult) -> None:
    figure = figure_sml(resultat_ref)

    requis_a = _trace(figure, "requis", "A")
    assert list(requis_a.x) == pytest.approx([1.6])
    assert list(requis_a.y) == pytest.approx([13.0])
    assert requis_a.marker.symbol == "circle-open"
    assert requis_a.marker.color == ROUGE  # alpha négatif → surévalué

    requis_b = _trace(figure, "requis", "B")
    assert list(requis_b.x) == pytest.approx([7 / 15])
    assert list(requis_b.y) == pytest.approx([resultat_ref.titre_b.rendement_requis * 100.0])
    assert requis_b.marker.symbol == "circle-open"
    assert requis_b.marker.color == VERT  # alpha positif → sous-évalué

    alpha_a = _trace(figure, "alpha", "A")
    assert list(alpha_a.x) == pytest.approx([1.6, 1.6])
    assert list(alpha_a.y) == pytest.approx([12.0, 13.0])
    assert alpha_a.line.color == ROUGE
    assert alpha_a.showlegend is False

    alpha_b = _trace(figure, "alpha", "B")
    assert list(alpha_b.x) == pytest.approx([7 / 15, 7 / 15])
    assert list(alpha_b.y) == pytest.approx([9.0, resultat_ref.titre_b.rendement_requis * 100.0])
    assert alpha_b.line.color == VERT


def test_sml_annotations_rf_marche_et_alpha(resultat_ref: CAPMResult) -> None:
    figure = figure_sml(resultat_ref)
    textes = [annotation.text for annotation in figure.layout.annotations]

    assert f"<b>Rf</b> = {formater_pourcentage(resultat_ref.rf)}" in textes
    assert (
        f"<b>M — marché</b><br>E(R_M) = {formater_pourcentage(resultat_ref.marche.rendement_attendu)}"
        in textes
    )
    assert f"<b>Titre A</b><br>E(R) = {formater_pourcentage(resultat_ref.titre_a.rendement_attendu)}" in textes
    assert f"<b>Titre B</b><br>E(R) = {formater_pourcentage(resultat_ref.titre_b.rendement_attendu)}" in textes
    assert f"<b>α A = {formater_points(resultat_ref.titre_a.alpha)}</b>" in textes
    assert f"<b>α B = {formater_points(resultat_ref.titre_b.alpha)}</b>" in textes


def test_sml_legende_et_axes(resultat_ref: CAPMResult) -> None:
    figure = figure_sml(resultat_ref)
    noms_visibles = [
        trace.name for trace in figure.data if getattr(trace, "showlegend", None) is not False
    ]
    assert noms_visibles == [
        "Droite de marché (MEDAF)",
        "Rf",
        "M — marché",
        "Titre A",
        "Titre B",
    ]
    assert figure.layout.xaxis.title.text.startswith("Bêta")
    assert figure.layout.yaxis.title.text.startswith("Rendement attendu")
    assert figure.layout.separators == ",\u202f"


def test_sml_titre_proche_de_equilibre() -> None:
    # A reproduit exactement le marché : bêta = 1, alpha = 0, requis = attendu.
    resultat = _avec_rendements_a([-0.05, 0.10, 0.25])
    assert resultat.titre_a.diagnostic is Diagnostic.EQUILIBRE
    figure = figure_sml(resultat)
    actif_a = _trace(figure, "actif", "A")
    assert list(actif_a.x) == pytest.approx([1.0])
    assert list(actif_a.y) == pytest.approx([10.0])
    segment = _trace(figure, "alpha", "A")
    assert list(segment.y) == pytest.approx([10.0, resultat.titre_a.rendement_requis * 100.0])
    assert segment.line.color == GRIS
    textes = [annotation.text for annotation in figure.layout.annotations]
    assert "<b>α A = 0,00\u00a0pt</b>" in textes


def test_sml_titre_sans_risque_et_sharpe_non_defini() -> None:
    # A est constant à 5 % : bêta = 0, sigma = 0, Sharpe non défini, alpha = 0.
    resultat = _avec_rendements_a([0.05, 0.05, 0.05])
    assert resultat.titre_a.sharpe is None
    assert resultat.titre_a.beta == pytest.approx(0.0, abs=1e-15)
    assert resultat.titre_a.diagnostic is Diagnostic.EQUILIBRE
    figure = figure_sml(resultat)
    actif_a = _trace(figure, "actif", "A")
    assert list(actif_a.x) == pytest.approx([0.0], abs=1e-12)
    assert list(actif_a.y) == pytest.approx([5.0])
    # Les barres attendu vs requis restent tracées sans erreur.
    barres = figure_attendu_vs_requis(resultat)
    assert list(_trace(barres, "attendu").y) == pytest.approx([5.0, 9.0])
    assert resultat.titre_a.rendement_requis == pytest.approx(0.05)


def test_sml_beta_negatif() -> None:
    # A varie à l'inverse du marché : bêta = -1, requis = 0 %, alpha = -10 pts.
    resultat = _avec_rendements_a([0.05, -0.10, -0.25])
    assert resultat.titre_a.beta == pytest.approx(-1.0, abs=1e-12)
    assert resultat.titre_a.rendement_requis == pytest.approx(0.0, abs=1e-12)
    assert resultat.titre_a.alpha == pytest.approx(-0.10, abs=1e-12)
    assert resultat.titre_a.diagnostic is Diagnostic.SUR_EVALUE
    figure = figure_sml(resultat)
    actif_a = _trace(figure, "actif", "A")
    assert list(actif_a.x) == pytest.approx([-1.0])
    assert list(actif_a.y) == pytest.approx([-10.0])
    requis_a = _trace(figure, "requis", "A")
    assert list(requis_a.y) == pytest.approx([0.0], abs=1e-9)
    # La droite SML est tracée jusqu'à un bêta négatif inclus dans l'axe.
    assert figure.layout.xaxis.range[0] < -1.0
    assert figure.layout.xaxis.range[1] > 1.0
    sml = _trace(figure, "sml")
    pente = (sml.y[1] - sml.y[0]) / (sml.x[1] - sml.x[0])
    assert sml.y[0] + pente * (-1.0 - sml.x[0]) == pytest.approx(0.0, abs=1e-9)


def test_sml_prime_de_marche_negative() -> None:
    # Marché peu rémunérateur (E(R_M) = 4,2 % < Rf = 5 %) : pente négative.
    scenarios = tuple(
        replace(scenario, r_marche=r_m)
        for scenario, r_m in zip(scenarios_reference(), [-0.02, 0.02, 0.12])
    )
    resultat = calculer_capm(scenarios, RF_REFERENCE)
    assert resultat.marche.prime_marche < 0.0
    figure = figure_sml(resultat)
    sml = _trace(figure, "sml")
    pente = (sml.y[1] - sml.y[0]) / (sml.x[1] - sml.x[0])
    assert pente == pytest.approx(resultat.marche.prime_marche * 100.0, abs=1e-9)
    # Les annotations Rf et M basculent de l'autre côté de la droite.
    annotations = {a.text: a for a in figure.layout.annotations}
    annotation_rf = annotations[f"<b>Rf</b> = {formater_pourcentage(resultat.rf)}"]
    assert annotation_rf.yanchor == "bottom"
    marche = next(a for a in figure.layout.annotations if a.text.startswith("<b>M — marché</b>"))
    assert marche.yanchor == "top"


def test_sml_metadonnees_traces_presents(resultat_ref: CAPMResult) -> None:
    figure = figure_sml(resultat_ref)
    roles = [(trace.meta or {}).get("role") for trace in figure.data]
    assert roles.count("actif") == 2
    assert roles.count("requis") == 2
    assert roles.count("alpha") == 2
    assert roles.count("rf") == 1
    assert roles.count("marche") == 1
    assert roles.count("sml") == 1


# ---------------------------------------------------------------------------
# Barres attendu vs requis
# ---------------------------------------------------------------------------


def test_barres_attendu_vs_requis_reference(resultat_ref: CAPMResult) -> None:
    figure = figure_attendu_vs_requis(resultat_ref)
    attendu = _trace(figure, "attendu")
    requis = _trace(figure, "requis")

    assert list(attendu.x) == ["Titre A", "Titre B"]
    assert list(attendu.y) == pytest.approx([12.0, 9.0])
    assert list(requis.x) == ["Titre A", "Titre B"]
    assert list(requis.y) == pytest.approx(
        [13.0, resultat_ref.titre_b.rendement_requis * 100.0]
    )

    assert list(attendu.text) == [
        formater_pourcentage(resultat_ref.titre_a.rendement_attendu),
        formater_pourcentage(resultat_ref.titre_b.rendement_attendu),
    ]
    assert list(requis.text) == [
        formater_pourcentage(resultat_ref.titre_a.rendement_requis),
        formater_pourcentage(resultat_ref.titre_b.rendement_requis),
    ]
    assert list(attendu.marker.color) == [COULEUR_A, COULEUR_B]
    assert attendu.textposition == "outside"
    assert requis.textposition == "outside"
    assert figure.layout.barmode == "group"


def test_barres_annotations_alpha_et_couleurs(resultat_ref: CAPMResult) -> None:
    figure = figure_attendu_vs_requis(resultat_ref)
    annotations = list(figure.layout.annotations)
    assert [a.text for a in annotations] == [
        f"<b>α = {formater_points(resultat_ref.titre_a.alpha)}</b>",
        f"<b>α = {formater_points(resultat_ref.titre_b.alpha)}</b>",
    ]
    assert [a.font.color for a in annotations] == [ROUGE, VERT]
    assert [a.x for a in annotations] == ["Titre A", "Titre B"]

    legende = [
        trace.name for trace in figure.data if getattr(trace, "showlegend", None) is not False
    ]
    assert legende == ["Rendement attendu E(R)", "Rendement requis (MEDAF)"]
    assert figure.layout.yaxis.title.text == "Rendement (%)"


def test_barres_titre_sans_risque() -> None:
    resultat = _avec_rendements_a([0.05, 0.05, 0.05])
    figure = figure_attendu_vs_requis(resultat)
    attendu = _trace(figure, "attendu")
    requis = _trace(figure, "requis")
    assert list(attendu.y) == pytest.approx([5.0, 9.0])
    assert list(requis.y) == pytest.approx([5.0, resultat.titre_b.rendement_requis * 100.0])
    textes = [a.text for a in figure.layout.annotations]
    assert "<b>α = 0,00\u00a0pt</b>" in textes


def test_barres_rendements_negatifs() -> None:
    # Les deux titres ont des rendements attendus négatifs, le requis reste positif.
    scenarios = (
        Scenario(nom="Bas", probabilite=0.5, r_marche=-0.20, r_a=-0.40, r_b=-0.30),
        Scenario(nom="Haut", probabilite=0.5, r_marche=-0.10, r_a=-0.10, r_b=-0.10),
    )
    resultat = calculer_capm(scenarios, RF_REFERENCE)
    figure = figure_attendu_vs_requis(resultat)
    attendu = _trace(figure, "attendu")
    assert all(valeur < 0 for valeur in attendu.y)
    assert figure.layout.yaxis.range[0] < min(attendu.y)
    # Les annotations restent présentes et correctement formatées.
    for annotation in figure.layout.annotations:
        assert "α =" in annotation.text
    # La SML reste également traçable.
    figure_sml(resultat)
