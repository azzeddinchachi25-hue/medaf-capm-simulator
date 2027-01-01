"""Diagnostic alpha : seuils de ±0,10 point et stabilité numérique des bornes."""

from __future__ import annotations

from dataclasses import replace

import pytest

from core import (
    SEUIL_DIAGNOSTIC_ALPHA,
    TOLERANCE_NUMERIQUE,
    Diagnostic,
    Scenario,
    calculer_capm,
    classer_alpha,
)
from tests.conftest import RF_REFERENCE, scenarios_reference


# ---------------------------------------------------------------------------
# Fonction de classement prise isolément
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("alpha", "attendu"),
    [
        (0.0100, Diagnostic.SOUS_EVALUE),
        (0.0011, Diagnostic.SOUS_EVALUE),
        (0.001 + 1e-9, Diagnostic.SOUS_EVALUE),
        (0.001, Diagnostic.EQUILIBRE),
        (0.0009, Diagnostic.EQUILIBRE),
        (0.0, Diagnostic.EQUILIBRE),
        (-0.0009, Diagnostic.EQUILIBRE),
        (-0.001, Diagnostic.EQUILIBRE),
        (-0.0011, Diagnostic.SUR_EVALUE),
        (-0.001 - 1e-9, Diagnostic.SUR_EVALUE),
        (-0.0100, Diagnostic.SUR_EVALUE),
    ],
)
def test_classer_alpha_defaut(alpha: float, attendu: Diagnostic) -> None:
    assert classer_alpha(alpha) is attendu


def test_seuil_par_defaut_egal_0_001() -> None:
    assert SEUIL_DIAGNOSTIC_ALPHA == pytest.approx(0.001, abs=0.0)


@pytest.mark.parametrize(
    ("alpha", "attendu"),
    [
        (0.0, Diagnostic.EQUILIBRE),
        (0.001, Diagnostic.EQUILIBRE),
        (0.0021, Diagnostic.SOUS_EVALUE),
        (-0.0021, Diagnostic.SUR_EVALUE),
    ],
)
def test_classer_alpha_seuil_personnalise(alpha: float, attendu: Diagnostic) -> None:
    assert classer_alpha(alpha, seuil_alpha=0.002) is attendu


def test_marge_numerique_autour_des_bornes() -> None:
    """Un dépassement inférieur ou égal à 1e-12 en décimal reste « équilibre »."""
    demi_marge = TOLERANCE_NUMERIQUE / 2.0
    assert classer_alpha(0.001 + demi_marge) is Diagnostic.EQUILIBRE
    assert classer_alpha(-0.001 - demi_marge) is Diagnostic.EQUILIBRE
    deux_marges = 2.0 * TOLERANCE_NUMERIQUE
    assert classer_alpha(0.001 + deux_marges) is Diagnostic.SOUS_EVALUE
    assert classer_alpha(-0.001 - deux_marges) is Diagnostic.SUR_EVALUE


def test_libelles_francais_des_diagnostics() -> None:
    assert Diagnostic.SOUS_EVALUE.libelle == "Sous-évalué"
    assert Diagnostic.SUR_EVALUE.libelle == "Surévalué"
    assert Diagnostic.EQUILIBRE.libelle == "Proche de l'équilibre"
    # Les valeurs d'énumération sont stables (utilisables comme clés).
    assert Diagnostic.SOUS_EVALUE.value == "sous_evalue"
    assert Diagnostic.SUR_EVALUE.value == "sur_evalue"
    assert Diagnostic.EQUILIBRE.value == "equilibre"


@pytest.mark.parametrize("alpha", [float("nan"), float("inf"), float("-inf")])
def test_classer_alpha_non_fini(alpha: float) -> None:
    with pytest.raises(ValueError):
        classer_alpha(alpha)


@pytest.mark.parametrize("seuil", [-0.001, float("nan"), float("inf")])
def test_classer_alpha_seuil_invalide(seuil: float) -> None:
    with pytest.raises(ValueError):
        classer_alpha(0.01, seuil_alpha=seuil)


@pytest.mark.parametrize("mauvais", ["0.01", True, None])
def test_classer_alpha_type_invalide(mauvais: object) -> None:
    with pytest.raises(TypeError):
        classer_alpha(mauvais)  # type: ignore[arg-type]


# ---------------------------------------------------------------------------
# Intégration dans le moteur : alpha = delta quand le titre vaut R_M + delta
# ---------------------------------------------------------------------------


def _scenarios_titre_a_decale(delta: float) -> list[Scenario]:
    """Titre A = R_M + delta : bêta = 1, requis = E(R_M), alpha = delta."""
    return [
        replace(scenario, r_a=scenario.r_marche + delta)
        for scenario in scenarios_reference()
    ]


@pytest.mark.parametrize(
    ("delta", "attendu"),
    [
        (0.0011, Diagnostic.SOUS_EVALUE),
        (0.0009, Diagnostic.EQUILIBRE),
        (0.0, Diagnostic.EQUILIBRE),
        (-0.0009, Diagnostic.EQUILIBRE),
        (-0.0011, Diagnostic.SUR_EVALUE),
    ],
)
def test_diagnostic_integre_dans_le_moteur(delta: float, attendu: Diagnostic) -> None:
    resultat = calculer_capm(_scenarios_titre_a_decale(delta), RF_REFERENCE)
    a = resultat.titre_a
    assert a.beta == pytest.approx(1.0, rel=1e-12)
    assert a.rendement_requis == pytest.approx(resultat.marche.rendement_attendu, abs=1e-15)
    assert a.alpha == pytest.approx(delta, abs=1e-15)
    assert a.diagnostic is attendu


@pytest.mark.parametrize("delta", [0.001, -0.001])
def test_alpha_exactement_au_seuil_est_proche_de_l_equilibre(delta: float) -> None:
    """À ±0,10 point exactement, le titre est « proche de l'équilibre »."""
    resultat = calculer_capm(_scenarios_titre_a_decale(delta), RF_REFERENCE)
    a = resultat.titre_a
    assert a.alpha == pytest.approx(delta, abs=1e-15)
    assert round(100.0 * a.alpha, 2) == pytest.approx(100.0 * delta, abs=1e-9)
    assert a.diagnostic is Diagnostic.EQUILIBRE


def test_seuil_de_diagnostic_personnalise_dans_le_moteur() -> None:
    resultat = calculer_capm(
        _scenarios_titre_a_decale(0.015), RF_REFERENCE, seuil_alpha=0.02
    )
    assert resultat.titre_a.alpha == pytest.approx(0.015, abs=1e-15)
    assert resultat.titre_a.diagnostic is Diagnostic.EQUILIBRE
    assert resultat.seuil_alpha == 0.02
