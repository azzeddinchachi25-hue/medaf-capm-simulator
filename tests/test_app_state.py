"""État, conversions et simulation de l'application (sans interface)."""

from __future__ import annotations

import math
from dataclasses import replace
from typing import Any

import pandas as pd
import pytest

from app.state import (
    COLONNES,
    RF_REFERENCE,
    UNITES,
    construire_contexte,
    convertir_vers_affichage,
    convertir_vers_decimal,
    dataframe_affichage,
    dataframe_vers_scenarios,
    executer_simulation,
    scenarios_reference,
)
from core import Scenario
from tests.conftest import RF_REFERENCE as RF_TEST
from tests.conftest import scenarios_reference as scenarios_test


def _meme_valeur(a: Any, b: Any) -> bool:
    if isinstance(a, float) and math.isnan(a):
        return isinstance(b, float) and math.isnan(b)
    return a is b or a == b


def test_reference_identique_au_cas_test() -> None:
    assert scenarios_reference() == tuple(scenarios_test())
    assert RF_REFERENCE == RF_TEST == 0.05
    assert UNITES == ("pct", "dec")


# ---------------------------------------------------------------------------
# Conversions d'unités
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("valeur", "unite", "attendu"),
    [
        (5.0, "pct", 0.05),
        (-12, "pct", -0.12),
        (0, "pct", 0.0),
        (12.3456789, "pct", 0.123456789),
        (0.05, "dec", 0.05),
        (-0.12, "dec", -0.12),
        (0, "dec", 0.0),
    ],
)
def test_convertir_vers_decimal(valeur: Any, unite: str, attendu: float) -> None:
    assert convertir_vers_decimal(valeur, unite) == pytest.approx(attendu, abs=1e-15)


@pytest.mark.parametrize(
    ("valeur", "unite", "attendu"),
    [
        (0.05, "pct", 5.0),
        (-0.12, "pct", -12.0),
        (0.0, "pct", 0.0),
        (0.1161895, "pct", 11.61895),
        (0.05, "dec", 0.05),
        (-0.12, "dec", -0.12),
    ],
)
def test_convertir_vers_affichage(valeur: Any, unite: str, attendu: float) -> None:
    assert convertir_vers_affichage(valeur, unite) == pytest.approx(attendu, abs=1e-12)


def test_affichage_pourcentage_sans_artefact_binaire() -> None:
    # 0,07 × 100 vaut 7,000000000000001 en binaire ; l'affichage doit être propre.
    assert convertir_vers_affichage(0.07, "pct") == 7.0
    assert convertir_vers_affichage(0.29, "pct") == 29.0


@pytest.mark.parametrize("unite", ["pct", "dec"])
@pytest.mark.parametrize(
    "valeur",
    [None, float("nan"), float("inf"), float("-inf"), "abc", True, False],
)
def test_valeurs_non_numeriques_non_converties(unite: str, valeur: Any) -> None:
    assert _meme_valeur(convertir_vers_decimal(valeur, unite), valeur)
    assert _meme_valeur(convertir_vers_affichage(valeur, unite), valeur)


@pytest.mark.parametrize("fonction", [convertir_vers_decimal, convertir_vers_affichage])
def test_unite_inconnue(fonction: Any) -> None:
    with pytest.raises(ValueError):
        fonction(0.05, "pourcent")


# ---------------------------------------------------------------------------
# Tableau éditable <-> scénarios
# ---------------------------------------------------------------------------


def test_dataframe_affichage_pct() -> None:
    df = dataframe_affichage(scenarios_reference(), "pct")
    assert list(df.columns) == list(COLONNES)
    assert list(df.index) == [0, 1, 2]
    assert list(df["nom"]) == ["Récession", "Central", "Expansion"]
    # P n'est jamais convertie par l'unité des taux.
    assert list(df["probabilite"]) == pytest.approx([0.30, 0.40, 0.30])
    assert list(df["r_marche"]) == pytest.approx([-5.0, 10.0, 25.0])
    assert list(df["r_a"]) == pytest.approx([-12.0, 12.0, 36.0])
    assert list(df["r_b"]) == pytest.approx([2.0, 9.0, 16.0])


def test_dataframe_affichage_decimal() -> None:
    df = dataframe_affichage(scenarios_reference(), "dec")
    assert list(df["probabilite"]) == pytest.approx([0.30, 0.40, 0.30])
    assert list(df["r_marche"]) == pytest.approx([-0.05, 0.10, 0.25])
    assert list(df["r_a"]) == pytest.approx([-0.12, 0.12, 0.36])
    assert list(df["r_b"]) == pytest.approx([0.02, 0.09, 0.16])


def test_dataframe_affichage_vide() -> None:
    df = dataframe_affichage((), "pct")
    assert df.shape == (0, 5)
    assert list(df.columns) == list(COLONNES)
    for colonne in ("probabilite", "r_marche", "r_a", "r_b"):
        assert str(df[colonne].dtype) == "float64"
    assert dataframe_vers_scenarios(df, "pct") == ()


@pytest.mark.parametrize("unite", ["pct", "dec"])
def test_aller_retour_dataframe(unite: str) -> None:
    scenarios = (
        Scenario(nom="Bas", probabilite=0.1234, r_marche=-0.123456789, r_a=0.0001234567, r_b=0.36),
        Scenario(nom="Haut", probabilite=0.8766, r_marche=0.25, r_a=0.12, r_b=-0.02),
    )
    df = dataframe_affichage(scenarios, unite)
    relus = dataframe_vers_scenarios(df, unite)
    assert len(relus) == 2
    for avant, apres in zip(scenarios, relus):
        assert apres.nom == avant.nom
        assert apres.probabilite == pytest.approx(avant.probabilite, abs=1e-15)
        assert apres.r_marche == pytest.approx(avant.r_marche, abs=1e-12)
        assert apres.r_a == pytest.approx(avant.r_a, abs=1e-12)
        assert apres.r_b == pytest.approx(avant.r_b, abs=1e-15)


def test_dataframe_vers_scenarios_valeurs_invalides_preservees() -> None:
    df = pd.DataFrame(
        {
            "nom": ["  Récession  ", None, "Central"],
            "probabilite": [0.3, None, "0.3"],
            "r_marche": [-5.0, None, "abc"],
            "r_a": [float("nan"), float("inf"), 12.0],
            "r_b": [2.0, "n/d", None],
        }
    )
    scenarios = dataframe_vers_scenarios(df, "pct")

    assert scenarios[0].nom == "Récession"
    assert scenarios[0].probabilite == 0.3
    assert scenarios[0].r_marche == -0.05
    assert math.isnan(scenarios[0].r_a)
    assert scenarios[0].r_b == 0.02

    assert scenarios[1].nom == ""
    assert scenarios[1].probabilite is None
    assert scenarios[1].r_marche is None
    assert scenarios[1].r_a == float("inf")
    assert scenarios[1].r_b == "n/d"

    assert scenarios[2].probabilite == "0.3"
    assert scenarios[2].r_marche == "abc"
    assert scenarios[2].r_a == 0.12
    assert scenarios[2].r_b is None


def test_dataframe_vers_scenarios_unite_decimale() -> None:
    df = pd.DataFrame(
        {
            "nom": ["S1"],
            "probabilite": [1.0],
            "r_marche": [0.10],
            "r_a": [-0.05],
            "r_b": [0.02],
        }
    )
    (scenario,) = dataframe_vers_scenarios(df, "dec")
    assert scenario.probabilite == 1.0
    assert scenario.r_marche == 0.10
    assert scenario.r_a == -0.05
    assert scenario.r_b == 0.02


def test_nouvelle_ligne_vide_bloque_le_calcul() -> None:
    df = pd.DataFrame([{colonne: None for colonne in COLONNES}])
    (scenario,) = dataframe_vers_scenarios(df, "pct")
    assert scenario == Scenario(nom="", probabilite=None, r_marche=None, r_a=None, r_b=None)
    resultat, erreurs = executer_simulation((scenario,), 0.05)
    assert resultat is None
    assert erreurs
    assert any("manquante" in message for message in erreurs)


# ---------------------------------------------------------------------------
# Simulation et contexte
# ---------------------------------------------------------------------------


def test_executer_simulation_reference() -> None:
    resultat, erreurs = executer_simulation(scenarios_reference(), 0.05)
    assert erreurs == ()
    assert resultat is not None
    assert resultat.rf == pytest.approx(0.05)
    assert resultat.titre_a.beta == pytest.approx(1.6, abs=1e-12)
    assert resultat.titre_b.beta == pytest.approx(7 / 15, abs=1e-12)


def test_executer_simulation_invalide() -> None:
    scenarios = tuple(
        replace(scenario, probabilite=p)
        for scenario, p in zip(scenarios_reference(), [0.2, 0.3, 0.3])
    )
    resultat, erreurs = executer_simulation(scenarios, 0.05)
    assert resultat is None
    assert len(erreurs) >= 1
    assert any("somme des probabilités" in message for message in erreurs)


def test_construire_contexte_valide() -> None:
    ctx = construire_contexte(scenarios_reference(), 0.05, "pct")
    assert ctx.calcul_valide is True
    assert ctx.resultat is not None
    assert ctx.erreurs == ()
    assert ctx.etat_probabilites.somme == pytest.approx(1.0, abs=1e-15)
    assert ctx.etat_probabilites.somme_ok is True
    assert ctx.etat_probabilites.bornes_ok is True


def test_construire_contexte_somme_hors_tolerance() -> None:
    scenarios = tuple(
        replace(scenario, probabilite=p)
        for scenario, p in zip(scenarios_reference(), [0.20, 0.30, 0.30])
    )
    ctx = construire_contexte(scenarios, 0.05, "pct")
    assert ctx.calcul_valide is False
    assert ctx.resultat is None
    assert ctx.etat_probabilites.somme == pytest.approx(0.8, abs=1e-15)
    assert ctx.etat_probabilites.ecart == pytest.approx(-0.2, abs=1e-15)
    assert ctx.etat_probabilites.somme_ok is False
    assert ctx.etat_probabilites.bornes_ok is True
    assert any("somme des probabilités" in message for message in ctx.erreurs)


def test_construire_contexte_rf_manquant() -> None:
    ctx = construire_contexte(scenarios_reference(), None, "pct")
    assert ctx.calcul_valide is False
    assert any("Rf" in message for message in ctx.erreurs)
    # Le bandeau peut tout de même afficher ΣP conforme.
    assert ctx.etat_probabilites.somme_ok is True
