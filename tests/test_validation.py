"""Contrôles de saisie du moteur : valeurs manquantes, bornes, somme des P."""

from __future__ import annotations

from dataclasses import replace
from typing import Any

import numpy as np
import pytest

from core import (
    CAPMResult,
    ErreurValidationCAPM,
    Scenario,
    calculer_capm,
    valider_scenarios,
)
from tests.conftest import RF_REFERENCE, scenarios_reference


def _avec_modification(index: int, **changements: Any) -> list[Scenario]:
    scenarios = scenarios_reference()
    scenarios[index] = replace(scenarios[index], **changements)
    return scenarios


def _messages(excinfo: pytest.ExceptionInfo[ErreurValidationCAPM]) -> list[str]:
    return list(excinfo.value.messages)


# ---------------------------------------------------------------------------
# Valeurs manquantes / non numériques / non finies
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("champ", "libelle"),
    [
        ("probabilite", "P"),
        ("r_marche", "R_M"),
        ("r_a", "R_A"),
        ("r_b", "R_B"),
    ],
)
@pytest.mark.parametrize("valeur", [None, float("nan"), np.nan], ids=["None", "NaN", "np.nan"])
def test_valeur_manquante_scenario(champ: str, libelle: str, valeur: Any) -> None:
    scenarios = _avec_modification(1, **{champ: valeur})
    with pytest.raises(ErreurValidationCAPM) as excinfo:
        calculer_capm(scenarios, RF_REFERENCE)
    messages = _messages(excinfo)
    assert any(
        "Scénario 2 « Central »" in m and f"{libelle} est manquante" in m for m in messages
    ), messages
    # Une probabilité manquante ne doit pas déclencher en plus une erreur de somme.
    assert not any("somme des probabilités" in m for m in messages)


@pytest.mark.parametrize("valeur", [float("inf"), float("-inf")])
@pytest.mark.parametrize("champ", ["probabilite", "r_marche", "r_a", "r_b"])
def test_valeur_non_finie(champ: str, valeur: float) -> None:
    scenarios = _avec_modification(0, **{champ: valeur})
    with pytest.raises(ErreurValidationCAPM) as excinfo:
        calculer_capm(scenarios, RF_REFERENCE)
    assert any(
        "Scénario 1 « Récession »" in m and "doit être un nombre fini" in m
        for m in _messages(excinfo)
    )


@pytest.mark.parametrize("valeur", ["abc", "0.05", True, False, [0.1], {}])
@pytest.mark.parametrize("champ", ["probabilite", "r_marche", "r_a", "r_b"])
def test_valeur_non_numerique(champ: str, valeur: Any) -> None:
    scenarios = _avec_modification(2, **{champ: valeur})
    with pytest.raises(ErreurValidationCAPM) as excinfo:
        calculer_capm(scenarios, RF_REFERENCE)
    assert any(
        "Scénario 3 « Expansion »" in m and "doit être un nombre" in m
        for m in _messages(excinfo)
    )


@pytest.mark.parametrize(
    ("valeur", "attendu"),
    [
        (None, "Rf est manquante"),
        (float("nan"), "Rf est manquante"),
        (float("inf"), "Rf doit être un nombre fini"),
        ("abc", "Rf doit être un nombre"),
        ("0.05", "Rf doit être un nombre"),
        (True, "Rf doit être un nombre"),
    ],
)
def test_taux_sans_risque_invalide(valeur: Any, attendu: str) -> None:
    with pytest.raises(ErreurValidationCAPM) as excinfo:
        calculer_capm(scenarios_reference(), valeur)
    messages = _messages(excinfo)
    assert any("Taux sans risque Rf" in m and attendu in m for m in messages), messages


def test_aucun_scenario() -> None:
    with pytest.raises(ErreurValidationCAPM) as excinfo:
        calculer_capm([], 0.05)
    assert any("Aucun scénario renseigné" in m for m in _messages(excinfo))


def test_plusieurs_problemes_signales_ensemble() -> None:
    scenarios = scenarios_reference()
    scenarios[0] = replace(scenarios[0], probabilite=None)
    scenarios[1] = replace(scenarios[1], r_a=float("nan"))
    scenarios[2] = replace(scenarios[2], r_b=float("inf"))
    with pytest.raises(ErreurValidationCAPM) as excinfo:
        calculer_capm(scenarios, None)
    messages = _messages(excinfo)
    assert len(messages) == 4
    assert any("Rf est manquante" in m for m in messages)
    assert any("Scénario 1" in m and "P est manquante" in m for m in messages)
    assert any("Scénario 2" in m and "R_A est manquante" in m for m in messages)
    assert any("Scénario 3" in m and "R_B doit être un nombre fini" in m for m in messages)


def test_message_erreur_global_contient_tous_les_messages() -> None:
    with pytest.raises(ErreurValidationCAPM) as excinfo:
        calculer_capm(_avec_modification(0, r_a=None), 0.05)
    assert "R_A est manquante" in str(excinfo.value)
    assert excinfo.value.messages == tuple(_messages(excinfo))
    assert len(excinfo.value.messages) == 1


# ---------------------------------------------------------------------------
# Probabilités : bornes et somme
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("p_invalide", [-0.01, 1.01, -5.0, 2.0])
def test_probabilite_hors_bornes(p_invalide: float) -> None:
    scenarios = _avec_modification(1, probabilite=p_invalide)
    with pytest.raises(ErreurValidationCAPM) as excinfo:
        calculer_capm(scenarios, RF_REFERENCE)
    messages = _messages(excinfo)
    assert any(
        "Scénario 2 « Central »" in m
        and "comprise entre 0 et 1" in m
        and repr(float(p_invalide)) in m
        for m in messages
    ), messages
    # Pas de message de somme redondant quand une borne est violée.
    assert not any("somme des probabilités" in m for m in messages)


def test_probabilite_nulle_acceptee() -> None:
    """P = 0 est valide : le scénario est simplement de poids nul."""
    probabilites = [0.5, 0.5, 0.0]
    scenarios = [
        replace(scenario, probabilite=p)
        for scenario, p in zip(scenarios_reference(), probabilites)
    ]
    resultat = calculer_capm(scenarios, RF_REFERENCE)
    assert resultat.somme_probabilites == pytest.approx(1.0, abs=1e-15)
    assert resultat.marche.rendement_attendu == pytest.approx(0.025, abs=1e-15)
    assert resultat.marche.variance == pytest.approx(0.005625, rel=1e-12)


def test_probabilite_un_acceptee_par_les_bornes() -> None:
    """P = 1 est valide ; avec un seul scénario actif, c'est la variance qui bloque."""
    probabilites = [0.0, 1.0, 0.0]
    scenarios = [
        replace(scenario, probabilite=p)
        for scenario, p in zip(scenarios_reference(), probabilites)
    ]
    valider_scenarios(scenarios, RF_REFERENCE)  # ne lève pas : bornes respectées
    with pytest.raises(ErreurValidationCAPM, match="Variance du marché nulle ou négligeable"):
        calculer_capm(scenarios, RF_REFERENCE)


def test_probabilite_un_seul_scenario_actif_bloque_par_variance() -> None:
    """P = 1 pour un scénario et 0 pour les autres : variance marché nulle."""
    scenarios = scenarios_reference()
    scenarios[0] = replace(scenarios[0], probabilite=1.0)
    scenarios[1] = replace(scenarios[1], probabilite=0.0)
    scenarios[2] = replace(scenarios[2], probabilite=0.0)
    # Les entrées sont valides (P dans [0, 1], somme = 1) : le blocage vient
    # bien du contrôle de variance du marché.
    valider_scenarios(scenarios, RF_REFERENCE)
    with pytest.raises(ErreurValidationCAPM, match="Variance du marché nulle ou négligeable"):
        calculer_capm(scenarios, RF_REFERENCE)


@pytest.mark.parametrize(
    "probabilites",
    [
        [0.30, 0.40, 0.30],  # exactement 1
        [0.30, 0.40, 0.3005],  # 1.0005 : dans la tolérance
        [0.30, 0.40, 0.2995],  # 0.9995 : dans la tolérance
        [0.30, 0.40, 0.301],  # 1.001 : borne incluse
        [0.30, 0.40, 0.299],  # 0.999 : borne incluse
    ],
)
def test_somme_probabilites_dans_la_tolerance(probabilites: list[float]) -> None:
    scenarios = [
        replace(scenario, probabilite=p)
        for scenario, p in zip(scenarios_reference(), probabilites)
    ]
    resultat = calculer_capm(scenarios, RF_REFERENCE)
    assert resultat.somme_probabilites == pytest.approx(sum(probabilites), abs=1e-15)


@pytest.mark.parametrize(
    "probabilites",
    [
        [0.30, 0.40, 0.3011],  # 1.0011 : hors tolérance
        [0.30, 0.40, 0.2989],  # 0.9989 : hors tolérance
        [0.25, 0.25, 0.25],  # 0.75
        [0.40, 0.40, 0.40],  # 1.20
    ],
)
def test_somme_probabilites_hors_tolerance(probabilites: list[float]) -> None:
    scenarios = [
        replace(scenario, probabilite=p)
        for scenario, p in zip(scenarios_reference(), probabilites)
    ]
    with pytest.raises(ErreurValidationCAPM) as excinfo:
        calculer_capm(scenarios, RF_REFERENCE)
    messages = _messages(excinfo)
    assert len(messages) == 1
    assert "La somme des probabilités vaut" in messages[0]
    assert "elle doit être égale à 1 à ± 0.001 près" in messages[0]


def test_probabilites_utilisees_telles_quelles_sans_renormalisation() -> None:
    """Une somme de 1,0005 acceptée entre telle quelle dans les formules."""
    probabilites = [0.30, 0.40, 0.3005]
    scenarios = [
        replace(scenario, probabilite=p)
        for scenario, p in zip(scenarios_reference(), probabilites)
    ]
    resultat = calculer_capm(scenarios, RF_REFERENCE)
    attendu = 0.30 * (-0.05) + 0.40 * 0.10 + 0.3005 * 0.25
    assert attendu == pytest.approx(0.100125, abs=1e-15)
    assert resultat.somme_probabilites == pytest.approx(1.0005, abs=1e-15)
    assert resultat.marche.rendement_attendu == pytest.approx(attendu, abs=1e-15)
    # La prime de marché reste E(R_M) - Rf, sans renormalisation.
    assert resultat.marche.prime_marche == pytest.approx(attendu - 0.05, abs=1e-15)


def test_tolerance_somme_personnalisee() -> None:
    scenarios = [
        replace(scenario, probabilite=p)
        for scenario, p in zip(scenarios_reference(), [0.30, 0.40, 0.305])
    ]  # somme 1.005
    with pytest.raises(ErreurValidationCAPM):
        calculer_capm(scenarios, RF_REFERENCE)
    resultat = calculer_capm(scenarios, RF_REFERENCE, tolerance_somme_p=0.005)
    assert resultat.somme_probabilites == pytest.approx(1.005, abs=1e-15)
    assert resultat.tolerance_somme_p == 0.005


def test_nombres_numpy_acceptes() -> None:
    scenarios = [
        Scenario(
            nom=s.nom,
            probabilite=np.float64(s.probabilite),
            r_marche=np.float64(s.r_marche),
            r_a=np.float64(s.r_a),
            r_b=np.int64(round(100 * s.r_b)) / np.float64(100.0),
        )
        for s in scenarios_reference()
    ]
    resultat = calculer_capm(scenarios, np.float64(RF_REFERENCE))
    assert resultat.marche.rendement_attendu == pytest.approx(0.10, abs=1e-15)
    assert resultat.titre_a.beta == pytest.approx(1.6, rel=1e-12)
    assert isinstance(resultat.rf, float)
    assert isinstance(resultat.titre_a.beta, float)


def test_parametres_de_calcul_invalides() -> None:
    with pytest.raises(ValueError):
        calculer_capm(scenarios_reference(), 0.05, tolerance_somme_p=-0.001)
    with pytest.raises(ValueError):
        calculer_capm(scenarios_reference(), 0.05, tolerance_somme_p=float("nan"))
    with pytest.raises(TypeError):
        calculer_capm(scenarios_reference(), 0.05, tolerance_somme_p=True)  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        calculer_capm(scenarios_reference(), 0.05, seuil_alpha=-0.001)
    with pytest.raises(ValueError):
        calculer_capm(scenarios_reference(), 0.05, seuil_alpha=float("inf"))
    with pytest.raises(TypeError):
        calculer_capm(scenarios_reference(), 0.05, seuil_alpha="0.001")  # type: ignore[arg-type]
