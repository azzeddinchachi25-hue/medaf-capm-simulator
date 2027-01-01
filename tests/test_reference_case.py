"""Cas test de référence (fictif) : validation des chiffres attendus.

Rf = 5 %. Scénarios : Récession (0,30 ; −5 % ; −12 % ; 2 %),
Central (0,40 ; 10 % ; 12 % ; 9 %), Expansion (0,30 ; 25 % ; 36 % ; 16 %).
"""

from __future__ import annotations

import math
from dataclasses import replace

import pytest

from core import (
    CAPMResult,
    Diagnostic,
    Scenario,
    calculer_capm,
)
from tests.conftest import RF_REFERENCE, scenarios_reference


def test_marche_reference(resultat_ref: CAPMResult) -> None:
    marche = resultat_ref.marche
    assert resultat_ref.rf == pytest.approx(0.05, abs=1e-15)
    assert marche.rendement_attendu == pytest.approx(0.10, abs=1e-15)
    assert marche.variance == pytest.approx(0.0135, rel=1e-12)
    assert marche.ecart_type == pytest.approx(math.sqrt(0.0135), rel=1e-12)
    assert marche.prime_marche == pytest.approx(0.05, abs=1e-15)
    # Affichage attendu : E = 10,00 % ; σ = 11,62 %.
    assert round(100.0 * marche.rendement_attendu, 2) == 10.00
    assert round(100.0 * marche.ecart_type, 2) == 11.62


def test_titre_a_reference(resultat_ref: CAPMResult) -> None:
    a = resultat_ref.titre_a
    assert a.cle == "A"
    assert a.libelle == "Titre A"
    assert a.rendement_attendu == pytest.approx(0.12, abs=1e-15)
    assert a.variance == pytest.approx(0.03456, rel=1e-12)
    assert a.ecart_type == pytest.approx(math.sqrt(0.03456), rel=1e-12)
    assert a.covariance_marche == pytest.approx(0.0216, rel=1e-12)
    assert a.beta == pytest.approx(1.6, rel=1e-12)
    assert a.rendement_requis == pytest.approx(0.13, abs=1e-15)
    assert a.alpha == pytest.approx(-0.01, abs=1e-15)
    assert a.sharpe == pytest.approx(0.07 / math.sqrt(0.03456), rel=1e-12)
    assert a.diagnostic is Diagnostic.SUR_EVALUE
    assert a.diagnostic.libelle == "Surévalué"
    # Affichage attendu : σ = 18,59 % ; β = 1,600 ; requis = 13,00 % ;
    # α = −1,00 point ; Sharpe = 0,377.
    assert round(100.0 * a.ecart_type, 2) == 18.59
    assert round(a.beta, 3) == 1.600
    assert round(100.0 * a.rendement_requis, 2) == 13.00
    assert round(100.0 * a.alpha, 2) == -1.00
    assert round(a.sharpe, 3) == 0.377


def test_titre_b_reference(resultat_ref: CAPMResult) -> None:
    b = resultat_ref.titre_b
    assert b.cle == "B"
    assert b.libelle == "Titre B"
    assert b.rendement_attendu == pytest.approx(0.09, abs=1e-15)
    assert b.variance == pytest.approx(0.00294, rel=1e-12)
    assert b.ecart_type == pytest.approx(math.sqrt(0.00294), rel=1e-12)
    assert b.covariance_marche == pytest.approx(0.0063, rel=1e-12)
    assert b.beta == pytest.approx(7.0 / 15.0, rel=1e-12)
    assert b.rendement_requis == pytest.approx(0.05 + (7.0 / 15.0) * 0.05, abs=1e-15)
    assert b.alpha == pytest.approx(0.016666666666666666, abs=1e-15)
    assert b.sharpe == pytest.approx(0.04 / math.sqrt(0.00294), rel=1e-12)
    assert b.diagnostic is Diagnostic.SOUS_EVALUE
    assert b.diagnostic.libelle == "Sous-évalué"
    # Affichage attendu : σ = 5,42 % ; β = 0,467 ; requis = 7,33 % ;
    # α = +1,67 point ; Sharpe = 0,738.
    assert round(100.0 * b.ecart_type, 2) == 5.42
    assert round(b.beta, 3) == 0.467
    assert round(100.0 * b.rendement_requis, 2) == 7.33
    assert round(100.0 * b.alpha, 2) == 1.67
    assert round(b.sharpe, 3) == 0.738


def test_ecarts_et_proprietes(resultat_ref: CAPMResult) -> None:
    a, b = resultat_ref.titre_a, resultat_ref.titre_b
    assert resultat_ref.ecart_beta == pytest.approx(a.beta - b.beta, abs=1e-15)
    assert resultat_ref.ecart_beta > 0
    assert resultat_ref.ecart_alpha == pytest.approx(a.alpha - b.alpha, abs=1e-15)
    assert resultat_ref.ecart_alpha < 0
    assert resultat_ref.ecart_sharpe == pytest.approx(a.sharpe - b.sharpe, abs=1e-15)
    assert resultat_ref.actifs == (a, b)
    assert resultat_ref.actif("A") is a
    assert resultat_ref.actif("B") is b
    with pytest.raises(ValueError, match="Titre inconnu"):
        resultat_ref.actif("C")
    assert resultat_ref.somme_probabilites == pytest.approx(1.0, abs=1e-15)
    assert resultat_ref.seuil_alpha == pytest.approx(0.001, abs=0.0)


def test_identites_du_modele(resultat_ref: CAPMResult) -> None:
    """Vérifie les identités comptables du MEDAF sur le cas de référence."""
    rf = resultat_ref.rf
    prime = resultat_ref.marche.rendement_attendu - rf
    assert resultat_ref.marche.prime_marche == pytest.approx(prime, abs=1e-15)
    for actif in resultat_ref.actifs:
        assert actif.rendement_requis == pytest.approx(
            rf + actif.beta * prime, abs=1e-15
        )
        assert actif.alpha == pytest.approx(
            actif.rendement_attendu - actif.rendement_requis, abs=1e-15
        )
        assert actif.variance == pytest.approx(actif.ecart_type**2, rel=1e-12)
        assert actif.beta == pytest.approx(
            actif.covariance_marche / resultat_ref.marche.variance, rel=1e-12
        )


def test_homogeneite_en_points_de_pourcentage(resultat_ref: CAPMResult) -> None:
    """Multiplier tous les taux par 100 change les échelles, pas les bêtas."""
    scenarios_pct = [
        replace(
            s,
            r_marche=100.0 * s.r_marche,
            r_a=100.0 * s.r_a,
            r_b=100.0 * s.r_b,
        )
        for s in scenarios_reference()
    ]
    resultat_pct = calculer_capm(scenarios_pct, 100.0 * RF_REFERENCE)
    assert resultat_pct.marche.rendement_attendu == pytest.approx(
        100.0 * resultat_ref.marche.rendement_attendu, rel=1e-12
    )
    assert resultat_pct.marche.ecart_type == pytest.approx(
        100.0 * resultat_ref.marche.ecart_type, rel=1e-12
    )
    for actif_pct, actif in zip(resultat_pct.actifs, resultat_ref.actifs):
        assert actif_pct.beta == pytest.approx(actif.beta, rel=1e-12)
        assert actif_pct.rendement_attendu == pytest.approx(
            100.0 * actif.rendement_attendu, rel=1e-12
        )
        assert actif_pct.rendement_requis == pytest.approx(
            100.0 * actif.rendement_requis, rel=1e-12
        )
        assert actif_pct.alpha == pytest.approx(100.0 * actif.alpha, abs=1e-12)
        assert actif_pct.sharpe == pytest.approx(actif.sharpe, rel=1e-12)
        assert actif_pct.diagnostic is actif.diagnostic


def test_scenario_supplementaire_a_probabilite_nulle(resultat_ref: CAPMResult) -> None:
    """Un scénario de probabilité nulle ne modifie aucun résultat."""
    scenarios = scenarios_reference() + [
        Scenario(nom="Improbable", probabilite=0.0, r_marche=9.99, r_a=-5.0, r_b=8.0)
    ]
    resultat = calculer_capm(scenarios, RF_REFERENCE)
    assert resultat.marche.rendement_attendu == pytest.approx(
        resultat_ref.marche.rendement_attendu, abs=1e-15
    )
    assert resultat.marche.variance == pytest.approx(
        resultat_ref.marche.variance, rel=1e-12
    )
    for actif, reference in zip(resultat.actifs, resultat_ref.actifs):
        assert actif.beta == pytest.approx(reference.beta, rel=1e-12)
        assert actif.alpha == pytest.approx(reference.alpha, abs=1e-15)
        assert actif.diagnostic is reference.diagnostic
        assert actif.sharpe == pytest.approx(reference.sharpe, rel=1e-12)
