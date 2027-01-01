"""Blocage lorsque la variance du marché est nulle ou négligeable."""

from __future__ import annotations

from dataclasses import replace

import pytest

from core import (
    TOLERANCE_VARIANCE_MARCHE,
    ErreurValidationCAPM,
    Scenario,
    calculer_capm,
    valider_scenarios,
)
from tests.conftest import RF_REFERENCE, scenarios_reference


def _scenarios_marche_constant(rm: float, ecart: float = 0.0) -> list[Scenario]:
    """Trois scénarios dont les R_M valent ``rm``, ``rm + ecart``, ``rm``."""
    return [
        Scenario("Récession", 0.30, rm, -0.12, 0.02),
        Scenario("Central", 0.40, rm + ecart, 0.12, 0.09),
        Scenario("Expansion", 0.30, rm, 0.36, 0.16),
    ]


def test_marche_strictement_constant_bloque() -> None:
    scenarios = _scenarios_marche_constant(0.05)
    # Les entrées sont par ailleurs valides : le blocage vient de Var(R_M) = 0.
    valider_scenarios(scenarios, RF_REFERENCE)
    with pytest.raises(ErreurValidationCAPM) as excinfo:
        calculer_capm(scenarios, RF_REFERENCE)
    message = str(excinfo.value)
    assert "Variance du marché nulle ou négligeable" in message
    assert "Var(R_M) = 0.000e+00" in message
    assert "ne sont pas calculables" in message


def test_un_seul_scenario_bloque() -> None:
    with pytest.raises(ErreurValidationCAPM, match="Variance du marché nulle ou négligeable"):
        calculer_capm([Scenario("Unique", 1.0, 0.10, 0.12, 0.08)], RF_REFERENCE)


def test_deux_scenarios_identiques_bloquent() -> None:
    scenarios = [
        Scenario("Hausse", 0.5, 0.10, 0.12, 0.08),
        Scenario("Baisse", 0.5, 0.10, 0.12, 0.08),
    ]
    with pytest.raises(ErreurValidationCAPM, match="Variance du marché nulle ou négligeable"):
        calculer_capm(scenarios, RF_REFERENCE)


def test_ecart_de_marche_dans_la_tolerance_numerique_bloque() -> None:
    """Un écart de 1e-9 sur R_M donne une variance ~2,4e-19 <= 1e-12 : bloqué."""
    ecart = 1e-9
    scenarios = _scenarios_marche_constant(0.05, ecart=ecart)
    # Seul le scénario central (P = 0,40) s'écarte de l'écart : Var = P(1-P)·écart².
    variance_attendue = 0.40 * 0.60 * ecart**2  # 2,4e-19
    assert variance_attendue <= TOLERANCE_VARIANCE_MARCHE
    with pytest.raises(ErreurValidationCAPM, match="Variance du marché nulle ou négligeable"):
        calculer_capm(scenarios, RF_REFERENCE)


def test_variance_juste_au_dessus_de_la_tolerance_calculee() -> None:
    """Un écart de 0,01 point (1e-4) sur le scénario central donne 2,4e-9 > 1e-12."""
    scenarios = _scenarios_marche_constant(0.10, ecart=1e-4)
    resultat = calculer_capm(scenarios, RF_REFERENCE)
    # Seul le scénario central (P = 0,40) s'écarte : Var = P(1-P)·écart² = 2,4e-9.
    variance_attendue = 0.40 * 0.60 * (1e-4) ** 2
    assert variance_attendue == pytest.approx(2.4e-9, rel=1e-15)
    assert resultat.marche.variance == pytest.approx(variance_attendue, rel=1e-12)
    assert resultat.marche.variance > TOLERANCE_VARIANCE_MARCHE


def test_variance_negative_impossible_mais_garde_fous() -> None:
    """La variance pondérée est toujours >= 0 ; le seuil reste un garde-fou."""
    scenarios = scenarios_reference()
    resultat = calculer_capm(scenarios, RF_REFERENCE)
    assert resultat.marche.variance == pytest.approx(0.0135, rel=1e-12)
    assert resultat.marche.variance > TOLERANCE_VARIANCE_MARCHE


def test_trois_scenarios_dont_un_seul_avec_r_m_different() -> None:
    """Var(R_M) > 0 dès que R_M varie, même si les titres sont constants."""
    scenarios = _scenarios_marche_constant(0.10, ecart=0.02)
    scenarios_titres_constants = [
        replace(s, r_a=0.05, r_b=0.05) for s in scenarios
    ]
    resultat = calculer_capm(scenarios_titres_constants, 0.05)
    for actif in resultat.actifs:
        assert actif.beta == pytest.approx(0.0, abs=1e-15)
        assert actif.alpha == pytest.approx(0.0, abs=1e-15)
        assert actif.sharpe is None
        assert actif.diagnostic.libelle == "Proche de l'équilibre"
