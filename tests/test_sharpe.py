"""Ratio de Sharpe : non défini lorsque l'écart-type du titre est nul."""

from __future__ import annotations

import math
from dataclasses import replace

import pytest

from core import (
    TOLERANCE_SIGMA_NUL,
    Diagnostic,
    Scenario,
    calculer_capm,
)
from tests.conftest import RF_REFERENCE, scenarios_reference


def _scenarios_avec_a_constant(rendement_a: float) -> list[Scenario]:
    return [replace(s, r_a=rendement_a) for s in scenarios_reference()]


def test_sharpe_non_defini_si_sigma_nul() -> None:
    resultat = calculer_capm(_scenarios_avec_a_constant(0.05), RF_REFERENCE)
    a = resultat.titre_a
    assert a.variance == 0.0
    assert a.ecart_type == 0.0
    assert a.sharpe is None
    # Un titre sans dispersion a un bêta nul et est jugé sur Rf.
    assert a.beta == pytest.approx(0.0, abs=1e-15)
    assert a.rendement_requis == pytest.approx(0.05, abs=1e-15)
    assert a.alpha == pytest.approx(0.0, abs=1e-15)
    assert a.diagnostic is Diagnostic.EQUILIBRE
    # Le titre B garde un Sharpe défini ; l'écart A - B n'est alors pas défini.
    assert resultat.titre_b.sharpe is not None
    assert resultat.ecart_sharpe is None


def test_titre_constant_alpha_positif() -> None:
    """Titre A constant à 8 % avec Rf = 5 % : requis = 5 %, alpha = +3 points."""
    resultat = calculer_capm(_scenarios_avec_a_constant(0.08), 0.05)
    a = resultat.titre_a
    assert a.sharpe is None
    assert a.alpha == pytest.approx(0.03, abs=1e-15)
    assert a.diagnostic is Diagnostic.SOUS_EVALUE


def test_titre_constant_alpha_negatif() -> None:
    resultat = calculer_capm(_scenarios_avec_a_constant(0.02), 0.05)
    a = resultat.titre_a
    assert a.sharpe is None
    assert a.alpha == pytest.approx(-0.03, abs=1e-15)
    assert a.diagnostic is Diagnostic.SUR_EVALUE


def test_les_deux_titres_constants() -> None:
    scenarios = [
        replace(s, r_a=0.05, r_b=0.05) for s in scenarios_reference()
    ]
    resultat = calculer_capm(scenarios, RF_REFERENCE)
    assert resultat.titre_a.sharpe is None
    assert resultat.titre_b.sharpe is None
    assert resultat.ecart_sharpe is None
    assert resultat.ecart_beta == pytest.approx(0.0, abs=1e-15)
    assert resultat.ecart_alpha == pytest.approx(0.0, abs=1e-15)


def test_dispersion_tres_faible_sous_la_tolerance() -> None:
    """Une dispersion de l'ordre de 1e-16 est traitée comme nulle."""
    scenarios = [
        replace(s, r_a=0.05 + (1e-16 if s.nom == "Central" else 0.0))
        for s in scenarios_reference()
    ]
    resultat = calculer_capm(scenarios, RF_REFERENCE)
    a = resultat.titre_a
    assert 0.0 <= a.ecart_type <= TOLERANCE_SIGMA_NUL
    assert a.sharpe is None


def test_sharpe_reference() -> None:
    resultat = calculer_capm(scenarios_reference(), RF_REFERENCE)
    a, b = resultat.titre_a, resultat.titre_b
    assert a.sharpe == pytest.approx((0.12 - 0.05) / math.sqrt(0.03456), rel=1e-12)
    assert b.sharpe == pytest.approx((0.09 - 0.05) / math.sqrt(0.00294), rel=1e-12)
    assert a.sharpe > 0 and b.sharpe > 0
    assert resultat.ecart_sharpe == pytest.approx(a.sharpe - b.sharpe, abs=1e-15)
    assert resultat.ecart_sharpe < 0  # B a le meilleur Sharpe


def test_sharpe_negatif_si_esperance_sous_rf() -> None:
    """Un titre dispersé dont l'espérance est sous Rf a un Sharpe négatif."""
    scenarios = [
        Scenario("Bas", 0.5, -0.05, 0.00, -0.05),
        Scenario("Haut", 0.5, 0.15, 0.02, 0.25),
    ]
    resultat = calculer_capm(scenarios, 0.05)
    a = resultat.titre_a
    assert a.rendement_attendu == pytest.approx(0.01, abs=1e-15)
    assert a.ecart_type == pytest.approx(0.01, rel=1e-12)
    assert a.sharpe == pytest.approx((0.01 - 0.05) / 0.01, rel=1e-12)
    assert a.sharpe == pytest.approx(-4.0, rel=1e-12)
