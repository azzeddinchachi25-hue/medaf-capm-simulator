"""Fixtures partagées des tests du moteur MEDAF."""

from __future__ import annotations

import pytest

from core import CAPMResult, Scenario, calculer_capm

# Cas test de référence (fictif), taux en décimal : 5 % = 0.05.
RF_REFERENCE = 0.05


def scenarios_reference() -> list[Scenario]:
    """Scénarios du cas test de référence, dans l'ordre du cahier des charges."""
    return [
        Scenario(nom="Récession", probabilite=0.30, r_marche=-0.05, r_a=-0.12, r_b=0.02),
        Scenario(nom="Central", probabilite=0.40, r_marche=0.10, r_a=0.12, r_b=0.09),
        Scenario(nom="Expansion", probabilite=0.30, r_marche=0.25, r_a=0.36, r_b=0.16),
    ]


@pytest.fixture
def scenarios_ref() -> list[Scenario]:
    return scenarios_reference()


@pytest.fixture
def resultat_ref(scenarios_ref: list[Scenario]) -> CAPMResult:
    return calculer_capm(scenarios_ref, RF_REFERENCE)
