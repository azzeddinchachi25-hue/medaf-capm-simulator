"""Résumé du contrôle des probabilités (bandeau de contrôle)."""

from __future__ import annotations

from dataclasses import replace
from typing import Any

import pytest

from core import EtatProbabilites, Scenario, analyser_probabilites
from tests.conftest import scenarios_reference


def _avec_p(probabilites: list[Any]) -> list[Scenario]:
    return [
        replace(scenario, probabilite=p)
        for scenario, p in zip(scenarios_reference(), probabilites)
    ]


def test_reference() -> None:
    etat = analyser_probabilites(scenarios_reference())
    assert isinstance(etat, EtatProbabilites)
    assert etat.somme == pytest.approx(1.0, abs=1e-15)
    assert etat.ecart == pytest.approx(0.0, abs=1e-15)
    assert etat.bornes_ok is True
    assert etat.somme_ok is True


@pytest.mark.parametrize(
    ("probabilites", "somme_attendue", "ok"),
    [
        ([0.30, 0.40, 0.3005], 1.0005, True),
        ([0.30, 0.40, 0.301], 1.001, True),
        ([0.30, 0.40, 0.299], 0.999, True),
        ([0.30, 0.40, 0.3011], 1.0011, False),
        ([0.25, 0.25, 0.25], 0.75, False),
        ([0.40, 0.40, 0.40], 1.20, False),
    ],
)
def test_somme_et_tolerance(
    probabilites: list[float], somme_attendue: float, ok: bool
) -> None:
    etat = analyser_probabilites(_avec_p(probabilites))
    assert etat.somme == pytest.approx(somme_attendue, abs=1e-15)
    assert etat.ecart == pytest.approx(somme_attendue - 1.0, abs=1e-15)
    assert etat.bornes_ok is True
    assert etat.somme_ok is ok


def test_hors_bornes_avec_somme_egale_a_un() -> None:
    """P = -0,1 et P = 1,1 : la somme vaut 1 mais les bornes ne sont pas respectées."""
    etat = analyser_probabilites(_avec_p([-0.1, 0.6, 0.5]))
    assert etat.somme == pytest.approx(1.0, abs=1e-15)
    assert etat.somme_ok is True
    assert etat.bornes_ok is False


def test_hors_bornes_et_hors_tolerance() -> None:
    etat = analyser_probabilites(_avec_p([-0.2, 0.6, 0.5]))
    assert etat.somme == pytest.approx(0.9, abs=1e-15)
    assert etat.somme_ok is False
    assert etat.bornes_ok is False


@pytest.mark.parametrize("valeur", [None, float("nan"), "abc", float("inf")])
def test_probabilite_non_sommable(valeur: Any) -> None:
    etat = analyser_probabilites(_avec_p([0.3, valeur, 0.3]))
    assert etat.somme is None
    assert etat.ecart is None
    assert etat.somme_ok is None
    assert etat.bornes_ok is None


def test_probabilite_non_sommable_et_autre_hors_bornes() -> None:
    etat = analyser_probabilites(_avec_p([1.3, None, 0.3]))
    assert etat.somme is None
    assert etat.ecart is None
    assert etat.somme_ok is None
    assert etat.bornes_ok is False


def test_aucun_scenario() -> None:
    etat = analyser_probabilites([])
    assert etat == EtatProbabilites(somme=None, ecart=None, bornes_ok=None, somme_ok=None)


def test_tolerance_personnalisee() -> None:
    scenarios = _avec_p([0.30, 0.40, 0.305])  # somme 1,005
    assert analyser_probabilites(scenarios).somme_ok is False
    assert analyser_probabilites(scenarios, tolerance_somme_p=0.005).somme_ok is True


@pytest.mark.parametrize("tolerance", [-0.001, float("nan"), float("inf")])
def test_tolerance_invalide(tolerance: float) -> None:
    with pytest.raises(ValueError):
        analyser_probabilites(scenarios_reference(), tolerance_somme_p=tolerance)
