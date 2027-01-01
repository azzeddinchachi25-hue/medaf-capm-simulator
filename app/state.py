"""État de session, conversions et callbacks de l'application Streamlit.

L'état canonique est conservé en décimal (0.05 = 5 %) : les scénarios, Rf et
les paramètres de calcul ne dépendent jamais de l'unité d'affichage choisie.
Les conversions depuis/vers l'unité d'affichage (points de pourcentage ou
décimal) sont explicites et testables sans interface.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, replace
from typing import Any

import pandas as pd
import streamlit as st

from core import (
    CAPMResult,
    ErreurValidationCAPM,
    EtatProbabilites,
    RF_REFERENCE,
    Scenario,
    analyser_probabilites,
    calculer_capm,
    est_nombre_fini,
    formater_probabilite,
    normaliser_scenarios,
    scenarios_reference,
)

UNITES = ("pct", "dec")
LIBELLES_UNITES = {
    "pct": "Points de pourcentage (5 = 5 %)",
    "dec": "Décimal (0,05 = 5 %)",
}
COLONNES = ("nom", "probabilite", "r_marche", "r_a", "r_b")


@dataclass(frozen=True)
class ContexteSimulation:
    """Instantané cohérent entre l'état saisi, les contrôles et le résultat."""

    scenarios: tuple[Scenario, ...]
    rf: Any
    unite: str
    resultat: CAPMResult | None
    erreurs: tuple[str, ...]
    etat_probabilites: EtatProbabilites

    @property
    def calcul_valide(self) -> bool:
        return self.resultat is not None


# ---------------------------------------------------------------------------
# Conversions d'unités
# ---------------------------------------------------------------------------


def convertir_vers_decimal(valeur: Any, unite: str) -> Any:
    """Convertit une valeur saisie/affichée vers le décimal canonique.

    Les valeurs non numériques (None, NaN, chaîne, etc.) sont retournées
    telles quelles afin que le moteur les signale comme manquantes ou
    invalides, sans les deviner.
    """
    if unite not in UNITES:
        raise ValueError(f"Unité inconnue : {unite!r} (attendu : 'pct' ou 'dec').")
    if not est_nombre_fini(valeur):
        return valeur
    flottant = float(valeur)
    return flottant / 100.0 if unite == "pct" else flottant


def convertir_vers_affichage(valeur: Any, unite: str) -> Any:
    """Convertit une valeur canonique (décimale) vers l'unité d'affichage."""
    if unite not in UNITES:
        raise ValueError(f"Unité inconnue : {unite!r} (attendu : 'pct' ou 'dec').")
    if not est_nombre_fini(valeur):
        return valeur
    flottant = float(valeur)
    if unite == "pct":
        # Arrondi d'affichage très fin pour éviter les artefacts binaires
        # (0,07 × 100 = 7,000000000000001) sans perdre de précision utile.
        return round(flottant * 100.0, 10)
    return flottant


# ---------------------------------------------------------------------------
# Tableau éditable <-> scénarios
# ---------------------------------------------------------------------------


def dataframe_affichage(scenarios: tuple[Scenario, ...] | list[Scenario], unite: str) -> pd.DataFrame:
    """Construit le DataFrame affiché dans l'éditeur, dans l'unité choisie."""
    lignes = [
        {
            "nom": "" if scenario.nom is None else str(scenario.nom),
            # P est toujours une fraction entre 0 et 1 : jamais convertie par l'unité des taux.
            "probabilite": scenario.probabilite,
            "r_marche": convertir_vers_affichage(scenario.r_marche, unite),
            "r_a": convertir_vers_affichage(scenario.r_a, unite),
            "r_b": convertir_vers_affichage(scenario.r_b, unite),
        }
        for scenario in scenarios
    ]
    if not lignes:
        return pd.DataFrame(
            {
                "nom": pd.Series(dtype="object"),
                "probabilite": pd.Series(dtype="float64"),
                "r_marche": pd.Series(dtype="float64"),
                "r_a": pd.Series(dtype="float64"),
                "r_b": pd.Series(dtype="float64"),
            }
        )
    return pd.DataFrame(lignes, columns=list(COLONNES)).reset_index(drop=True)


def dataframe_vers_scenarios(df: pd.DataFrame, unite: str) -> tuple[Scenario, ...]:
    """Relit le DataFrame édité et retourne les scénarios en décimal canonique."""
    scenarios: list[Scenario] = []
    for ligne in df.to_dict(orient="records"):
        nom_brut = ligne.get("nom")
        if nom_brut is None or nom_brut is pd.NA or (
            isinstance(nom_brut, float) and math.isnan(nom_brut)
        ):
            nom = ""
        else:
            nom = str(nom_brut).strip()

        p_brut = ligne.get("probabilite")
        probabilite: Any = float(p_brut) if est_nombre_fini(p_brut) else p_brut

        scenarios.append(
            Scenario(
                nom=nom,
                probabilite=probabilite,
                r_marche=convertir_vers_decimal(ligne.get("r_marche"), unite),
                r_a=convertir_vers_decimal(ligne.get("r_a"), unite),
                r_b=convertir_vers_decimal(ligne.get("r_b"), unite),
            )
        )
    return tuple(scenarios)


# ---------------------------------------------------------------------------
# État de session et callbacks
# ---------------------------------------------------------------------------


def initialiser_etat() -> None:
    """Initialise l'état de session avec le cas de référence (fictif)."""
    defauts: dict[str, Any] = {
        "unite_taux": "pct",
        "scenarios": scenarios_reference(),
        "rf": RF_REFERENCE,
        "revision": 0,
        "flash": None,
    }
    for cle, valeur in defauts.items():
        if cle not in st.session_state:
            st.session_state[cle] = valeur


def callback_changement_unite() -> None:
    """Radio d'unité modifié : on remonte les widgets pour réafficher les conversions."""
    st.session_state["revision"] = int(st.session_state["revision"]) + 1
    st.session_state["flash"] = None


def callback_normaliser() -> None:
    """Bouton « Normaliser » : divise chaque P par ΣP (validation préalable)."""
    scenarios = tuple(st.session_state["scenarios"])
    try:
        normalises = normaliser_scenarios(scenarios)
    except ErreurValidationCAPM as exc:
        st.session_state["flash"] = (
            "error",
            "Normalisation impossible : " + " ".join(exc.messages),
            "Normalisation impossible",
        )
        return
    st.session_state["scenarios"] = normalises
    st.session_state["revision"] = int(st.session_state["revision"]) + 1
    st.session_state["flash"] = (
        "success",
        "Probabilités normalisées : chaque P a été divisée par ΣP ; "
        f"nouvelle somme = {formater_probabilite(math.fsum(s.probabilite for s in normalises))}.",
    )


def callback_reinitialiser() -> None:
    """Recharge le cas test de référence (scénarios et Rf), sans changer d'unité."""
    st.session_state["scenarios"] = scenarios_reference()
    st.session_state["rf"] = RF_REFERENCE
    st.session_state["revision"] = int(st.session_state["revision"]) + 1
    st.session_state["flash"] = (
        "success",
        "Cas de référence fictif rechargé : Rf = 5 % et trois scénarios "
        "(Récession, Central, Expansion).",
    )


# ---------------------------------------------------------------------------
# Simulation
# ---------------------------------------------------------------------------


def executer_simulation(
    scenarios: tuple[Scenario, ...] | list[Scenario],
    rf: Any,
) -> tuple[CAPMResult | None, tuple[str, ...]]:
    """Lance le moteur et retourne (résultat, messages d'erreur)."""
    try:
        resultat = calculer_capm(tuple(scenarios), rf)
    except ErreurValidationCAPM as exc:
        return None, tuple(exc.messages)
    return resultat, ()


def construire_contexte(
    scenarios: tuple[Scenario, ...],
    rf: Any,
    unite: str,
) -> ContexteSimulation:
    """Assemble l'état des contrôles et le résultat de simulation."""
    resultat, erreurs = executer_simulation(scenarios, rf)
    etat_probabilites = analyser_probabilites(scenarios)
    return ContexteSimulation(
        scenarios=scenarios,
        rf=rf,
        unite=unite,
        resultat=resultat,
        erreurs=erreurs,
        etat_probabilites=etat_probabilites,
    )
