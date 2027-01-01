"""Normalisation des probabilités (bouton « Normaliser »)."""

from __future__ import annotations

import math
from dataclasses import replace
from typing import Any

import pytest

from core import (
    ErreurValidationCAPM,
    Scenario,
    calculer_capm,
    normaliser_probabilites,
    normaliser_scenarios,
)
from tests.conftest import RF_REFERENCE, scenarios_reference


# ---------------------------------------------------------------------------
# normaliser_probabilites
# ---------------------------------------------------------------------------


def test_normalisation_simple() -> None:
    poids = normaliser_probabilites([0.2, 0.3, 0.3])
    assert poids == pytest.approx((0.25, 0.375, 0.375), rel=1e-15)
    assert math.fsum(poids) == pytest.approx(1.0, abs=1e-15)


def test_normalisation_deja_normalisee() -> None:
    poids = normaliser_probabilites([0.3, 0.4, 0.3])
    assert poids == pytest.approx((0.3, 0.4, 0.3), rel=1e-15)


def test_normalisation_somme_superieure_a_un() -> None:
    poids = normaliser_probabilites([0.5, 1.0, 0.5])  # [0, 1] respecté, somme 2
    assert poids == pytest.approx((0.25, 0.5, 0.25), rel=1e-15)


def test_normalisation_avec_zeros() -> None:
    poids = normaliser_probabilites([0.0, 0.25, 0.75])
    assert poids == pytest.approx((0.0, 0.25, 0.75), abs=1e-15)


def test_normalisation_d_un_seul_poids() -> None:
    assert normaliser_probabilites([0.4]) == pytest.approx((1.0,), abs=1e-15)


def test_normalisation_conserve_les_proportions() -> None:
    poids = normaliser_probabilites([0.1, 0.2, 0.3])  # somme 0,6
    assert poids == pytest.approx((1.0 / 6.0, 2.0 / 6.0, 3.0 / 6.0), rel=1e-15)


def test_normalisation_vide() -> None:
    with pytest.raises(ErreurValidationCAPM, match="Aucune probabilité à normaliser"):
        normaliser_probabilites([])


def test_normalisation_somme_nulle() -> None:
    with pytest.raises(ErreurValidationCAPM) as excinfo:
        normaliser_probabilites([0.0, 0.0, 0.0])
    assert "somme des probabilités est nulle" in str(excinfo.value)


@pytest.mark.parametrize("p_invalide", [-0.1, 1.1])
def test_normalisation_poids_hors_bornes(p_invalide: float) -> None:
    with pytest.raises(ErreurValidationCAPM) as excinfo:
        normaliser_probabilites([0.5, p_invalide, 0.5])
    messages = list(excinfo.value.messages)
    assert len(messages) == 1
    assert "Probabilité 2" in messages[0]
    assert "comprise entre 0 et 1" in messages[0]


@pytest.mark.parametrize(
    ("valeur", "attendu"),
    [
        (None, "manquante"),
        (float("nan"), "manquante"),
        ("", "manquante"),
        (float("inf"), "nombre fini"),
        ("abc", "doit être un nombre"),
    ],
)
def test_normalisation_valeurs_invalides(valeur: Any, attendu: str) -> None:
    with pytest.raises(ErreurValidationCAPM) as excinfo:
        normaliser_probabilites([0.5, valeur, 0.5])
    messages = list(excinfo.value.messages)
    assert len(messages) == 1
    assert "Probabilité 2" in messages[0]
    assert attendu in messages[0]


def test_normalisation_plusieurs_erreurs_ensemble() -> None:
    with pytest.raises(ErreurValidationCAPM) as excinfo:
        normaliser_probabilites([None, 1.5, -0.2])
    messages = list(excinfo.value.messages)
    assert len(messages) == 3
    assert "Probabilité 1" in messages[0] and "manquante" in messages[0]
    assert "Probabilité 2" in messages[1] and "comprise entre 0 et 1" in messages[1]
    assert "Probabilité 3" in messages[2] and "comprise entre 0 et 1" in messages[2]


# ---------------------------------------------------------------------------
# normaliser_scenarios
# ---------------------------------------------------------------------------


def test_normalisation_scenarios_conserve_les_autres_champs() -> None:
    scenarios = [
        replace(s, probabilite=p)
        for s, p in zip(scenarios_reference(), [0.2, 0.3, 0.3])
    ]
    normalises = normaliser_scenarios(scenarios)
    assert isinstance(normalises, tuple)
    assert len(normalises) == 3
    for avant, apres, p_attendu in zip(scenarios, normalises, [0.25, 0.375, 0.375]):
        assert apres.nom == avant.nom
        assert apres.r_marche == avant.r_marche
        assert apres.r_a == avant.r_a
        assert apres.r_b == avant.r_b
        assert apres.probabilite == pytest.approx(p_attendu, rel=1e-15)
    assert math.fsum(s.probabilite for s in normalises) == pytest.approx(1.0, abs=1e-15)
    # Les objets d'origine ne sont pas modifiés (immuables).
    assert [s.probabilite for s in scenarios] == [0.2, 0.3, 0.3]


def test_normalisation_scenarios_permet_le_calcul() -> None:
    scenarios = [
        replace(s, probabilite=p)
        for s, p in zip(scenarios_reference(), [0.2, 0.3, 0.3])
    ]
    with pytest.raises(ErreurValidationCAPM, match="La somme des probabilités vaut"):
        calculer_capm(scenarios, RF_REFERENCE)

    normalises = normaliser_scenarios(scenarios)
    resultat = calculer_capm(normalises, RF_REFERENCE)

    manuel = [
        replace(s, probabilite=p)
        for s, p in zip(scenarios_reference(), [0.25, 0.375, 0.375])
    ]
    attendu = calculer_capm(manuel, RF_REFERENCE)
    assert resultat.marche.rendement_attendu == pytest.approx(
        attendu.marche.rendement_attendu, rel=1e-15
    )
    assert resultat.titre_a.beta == pytest.approx(attendu.titre_a.beta, rel=1e-12)
    assert resultat.titre_b.alpha == pytest.approx(attendu.titre_b.alpha, abs=1e-15)
    assert resultat.somme_probabilites == pytest.approx(1.0, abs=1e-15)


def test_normalisation_scenarios_deja_valides() -> None:
    normalises = normaliser_scenarios(scenarios_reference())
    for avant, apres in zip(scenarios_reference(), normalises):
        assert apres == avant  # somme déjà égale à 1 : aucun changement


def test_normalisation_scenarios_erreur_avec_nom_du_scenario() -> None:
    scenarios = scenarios_reference()
    scenarios[1] = replace(scenarios[1], probabilite=None)
    with pytest.raises(ErreurValidationCAPM) as excinfo:
        normaliser_scenarios(scenarios)
    message = str(excinfo.value)
    assert "Scénario 2 « Central »" in message
    assert "P est manquante" in message


def test_normalisation_scenarios_somme_nulle() -> None:
    scenarios = [replace(s, probabilite=0.0) for s in scenarios_reference()]
    with pytest.raises(ErreurValidationCAPM, match="somme des probabilités est nulle"):
        normaliser_scenarios(scenarios)


def test_normalisation_scenarios_vide() -> None:
    with pytest.raises(ErreurValidationCAPM, match="Aucune probabilité à normaliser"):
        normaliser_scenarios([])


def test_normalisation_scenarios_somme_proche_de_un_sans_depassement() -> None:
    """Normaliser [0.3, 0.4, 0.3005] divise par 1.0005 : le poids devient exact."""
    scenarios = [
        replace(s, probabilite=p)
        for s, p in zip(scenarios_reference(), [0.30, 0.40, 0.3005])
    ]
    normalises = normaliser_scenarios(scenarios)
    total = 1.0005
    assert [s.probabilite for s in normalises] == pytest.approx(
        [0.30 / total, 0.40 / total, 0.3005 / total], rel=1e-15
    )
    resultat = calculer_capm(normalises, RF_REFERENCE)
    assert resultat.somme_probabilites == pytest.approx(1.0, abs=1e-15)


def test_scenario_normalise_type() -> None:
    normalises = normaliser_scenarios(scenarios_reference())
    assert all(isinstance(s, Scenario) for s in normalises)
    assert all(isinstance(s.probabilite, float) for s in normalises)
