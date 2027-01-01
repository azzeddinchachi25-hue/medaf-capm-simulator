"""Cas test de référence fictif, partagé par l'application et les exports.

Le cas de référence est un jeu de données pédagogique entièrement fictif :
Rf = 5 % et trois scénarios (Récession, Central, Expansion).
"""

from __future__ import annotations

import math
from numbers import Real
from typing import Any, Sequence

from .models import Scenario
from .validation import est_nombre_fini

RF_REFERENCE = 0.05

_SCENARIOS_REFERENCE: tuple[Scenario, ...] = (
    Scenario(nom="Récession", probabilite=0.30, r_marche=-0.05, r_a=-0.12, r_b=0.02),
    Scenario(nom="Central", probabilite=0.40, r_marche=0.10, r_a=0.12, r_b=0.09),
    Scenario(nom="Expansion", probabilite=0.30, r_marche=0.25, r_a=0.36, r_b=0.16),
)


def scenarios_reference() -> tuple[Scenario, ...]:
    """Scénarios du cas test de référence (fictif), en décimal."""
    return _SCENARIOS_REFERENCE


def est_cas_reference(scenarios: Sequence[Scenario], rf: Any) -> bool:
    """Vrai si les hypothèses correspondent exactement au cas de référence fictif."""
    if not est_nombre_fini(rf) or isinstance(rf, Real) and abs(float(rf) - RF_REFERENCE) > 1e-12:
        return False
    liste = list(scenarios)
    if len(liste) != len(_SCENARIOS_REFERENCE):
        return False
    for recu, attendu in zip(liste, _SCENARIOS_REFERENCE):
        if recu is None:
            return False
        nom = "" if getattr(recu, "nom", None) is None else str(recu.nom).strip()
        if nom != attendu.nom:
            return False
        for attribut in ("probabilite", "r_marche", "r_a", "r_b"):
            valeur = getattr(recu, attribut, None)
            if not est_nombre_fini(valeur):
                return False
            if abs(float(valeur) - float(getattr(attendu, attribut))) > 1e-12:
                return False
    return True
