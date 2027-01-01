"""Formatage français des nombres : cohérence écran / exports."""

from __future__ import annotations

import math

import pytest

from core import (
    ESPACE_FINE_INSECABLE,
    ESPACE_INSECABLE,
    NON_DISPONIBLE,
    SIGNE_MOINS,
    formater_beta,
    formater_nombre,
    formater_points,
    formater_pourcentage,
    formater_probabilite,
    formater_sharpe,
)
from tests.conftest import RF_REFERENCE, scenarios_reference
from core import calculer_capm


def test_formatage_pourcentages_reference() -> None:
    resultat = calculer_capm(scenarios_reference(), RF_REFERENCE)
    assert formater_pourcentage(resultat.marche.rendement_attendu) == f"10,00{ESPACE_INSECABLE}%"
    assert formater_pourcentage(resultat.marche.ecart_type) == f"11,62{ESPACE_INSECABLE}%"
    assert formater_pourcentage(resultat.titre_a.rendement_attendu) == f"12,00{ESPACE_INSECABLE}%"
    assert formater_pourcentage(resultat.titre_a.ecart_type) == f"18,59{ESPACE_INSECABLE}%"
    assert formater_pourcentage(resultat.titre_a.rendement_requis) == f"13,00{ESPACE_INSECABLE}%"
    assert formater_pourcentage(resultat.titre_b.rendement_attendu) == f"9,00{ESPACE_INSECABLE}%"
    assert formater_pourcentage(resultat.titre_b.ecart_type) == f"5,42{ESPACE_INSECABLE}%"
    assert formater_pourcentage(resultat.titre_b.rendement_requis) == f"7,33{ESPACE_INSECABLE}%"


def test_formatage_betas_et_sharpes_reference() -> None:
    resultat = calculer_capm(scenarios_reference(), RF_REFERENCE)
    assert formater_beta(resultat.titre_a.beta) == "1,600"
    assert formater_beta(resultat.titre_b.beta) == "0,467"
    assert formater_beta(resultat.ecart_beta, signe=True) == f"+1,133"
    assert formater_sharpe(resultat.titre_a.sharpe) == "0,377"
    assert formater_sharpe(resultat.titre_b.sharpe) == "0,738"
    assert formater_sharpe(resultat.ecart_sharpe) == f"{SIGNE_MOINS}0,361"


def test_formatage_alphas_en_points_reference() -> None:
    resultat = calculer_capm(scenarios_reference(), RF_REFERENCE)
    assert formater_points(resultat.titre_a.alpha) == f"{SIGNE_MOINS}1,00{ESPACE_INSECABLE}pt"
    assert formater_points(resultat.titre_b.alpha) == f"+1,67{ESPACE_INSECABLE}pt"
    assert formater_points(resultat.ecart_alpha) == f"{SIGNE_MOINS}2,67{ESPACE_INSECABLE}pt"


def test_formatage_probabilites() -> None:
    assert formater_probabilite(1.0) == "1,0000"
    assert formater_probabilite(0.3005) == "0,3005"
    assert formater_probabilite(1.2) == "1,2000"
    assert formater_probabilite(0.0) == "0,0000"


def test_formatage_nombre_grand() -> None:
    assert formater_nombre(1234.5) == f"1{ESPACE_FINE_INSECABLE}234,50"
    assert formater_nombre(1234.6, 0) == f"1{ESPACE_FINE_INSECABLE}235"
    assert formater_nombre(0.5, 3) == "0,500"


@pytest.mark.parametrize(
    ("valeur", "attendu"),
    [
        (0.10, "+10,00\u00a0%"),
        (-0.01, "\u22121,00\u00a0%"),
        (0.0, "0,00\u00a0%"),
        (0.001, "+0,10\u00a0%"),
        (-0.000001, "0,00\u00a0%"),  # pas de « −0,00 »
        (-0.0001, "\u22120,01\u00a0%"),
    ],
)
def test_pourcentage_avec_signe(valeur: float, attendu: str) -> None:
    assert formater_pourcentage(valeur, signe=True) == attendu


@pytest.mark.parametrize(
    ("valeur", "attendu"),
    [
        (0.001, "+0,10\u00a0pt"),
        (-0.001, "\u22120,10\u00a0pt"),
        (0.0, "0,00\u00a0pt"),
        (-0.00001, "0,00\u00a0pt"),  # pas de « −0,00 »
        (0.010, "+1,00\u00a0pt"),
    ],
)
def test_points_avec_signe(valeur: float, attendu: str) -> None:
    assert formater_points(valeur) == attendu


def test_points_sans_signe() -> None:
    assert formater_points(0.0167, signe=False) == "1,67\u00a0pt"
    assert formater_points(-0.01, signe=False) == "\u22121,00\u00a0pt"


@pytest.mark.parametrize("valeur", [None, float("nan"), float("inf"), float("-inf")])
def test_valeurs_non_disponibles(valeur: float | None) -> None:
    assert formater_nombre(valeur) == NON_DISPONIBLE
    assert formater_pourcentage(valeur) == NON_DISPONIBLE
    assert formater_points(valeur) == NON_DISPONIBLE
    assert formater_beta(valeur) == NON_DISPONIBLE
    assert formater_sharpe(valeur) == NON_DISPONIBLE
    assert formater_probabilite(valeur) == NON_DISPONIBLE


def test_sharpe_non_defini() -> None:
    assert formater_sharpe(None) == "n.d."


def test_bool_non_affichable() -> None:
    assert formater_nombre(True) == NON_DISPONIBLE  # type: ignore[arg-type]


@pytest.mark.parametrize("decimales", [-1, 1.5, True])
def test_decimales_invalides(decimales: object) -> None:
    with pytest.raises(ValueError):
        formater_nombre(1.0, decimales)  # type: ignore[arg-type]


def test_arrondis_attendus() -> None:
    # Vérifie les arrondis d'affichage du cas de référence.
    assert round(math.sqrt(0.0135) * 100, 2) == 11.62
    assert round(math.sqrt(0.03456) * 100, 2) == 18.59
    assert round(math.sqrt(0.00294) * 100, 2) == 5.42
