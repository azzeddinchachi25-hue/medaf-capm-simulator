"""Concordance du marché (P et R_M) entre deux tableaux importés séparément."""

from __future__ import annotations

from dataclasses import replace

import pytest

from core import (
    TOLERANCE_CONCORDANCE_MARCHE,
    ErreurValidationCAPM,
    MarcheScenario,
    verifier_concordance_marche,
)


def _table_a() -> list[MarcheScenario]:
    return [
        MarcheScenario("Récession", 0.30, -0.05),
        MarcheScenario("Central", 0.40, 0.10),
        MarcheScenario("Expansion", 0.30, 0.25),
    ]


def _table_b() -> list[MarcheScenario]:
    return [
        MarcheScenario("Récession", 0.30, -0.05),
        MarcheScenario("Central", 0.40, 0.10),
        MarcheScenario("Expansion", 0.30, 0.25),
    ]


def test_tableaux_identiques_concordent() -> None:
    verifier_concordance_marche(_table_a(), _table_b())  # ne lève pas


def test_libelles_concordent_sans_tenir_compte_de_la_casse_ni_des_espaces() -> None:
    table_b = _table_b()
    table_b[0] = replace(table_b[0], nom="  RÉCESSION ")
    table_b[1] = replace(table_b[1], nom="central")
    verifier_concordance_marche(_table_a(), table_b)


def test_ecarts_dans_la_tolerance_acceptes() -> None:
    table_b = _table_b()
    epsilon = TOLERANCE_CONCORDANCE_MARCHE / 2.0
    table_b[0] = replace(table_b[0], probabilite=0.30 + epsilon, r_marche=-0.05 - epsilon)
    verifier_concordance_marche(_table_a(), table_b)


def test_ecart_sur_la_probabilite_bloque() -> None:
    table_b = _table_b()
    table_b[1] = replace(table_b[1], probabilite=0.41)
    with pytest.raises(ErreurValidationCAPM) as excinfo:
        verifier_concordance_marche(_table_a(), table_b)
    messages = list(excinfo.value.messages)
    assert len(messages) == 1
    assert "Scénario 2 (Central) : P différent entre les tableaux" in messages[0]
    assert "A : 0.4" in messages[0]
    assert "B : 0.41" in messages[0]
    assert "Le marché doit être identique pour A et B" in messages[0]


def test_ecart_sur_le_rendement_marche_bloque() -> None:
    table_b = _table_b()
    table_b[2] = replace(table_b[2], r_marche=0.20)
    with pytest.raises(ErreurValidationCAPM) as excinfo:
        verifier_concordance_marche(_table_a(), table_b)
    messages = list(excinfo.value.messages)
    assert len(messages) == 1
    assert "Scénario 3 (Expansion) : R_M différent entre les tableaux" in messages[0]
    assert "A : 0.25" in messages[0]
    assert "B : 0.2" in messages[0]


def test_plusieurs_ecarts_signales_ensemble() -> None:
    table_b = _table_b()
    table_b[0] = replace(table_b[0], probabilite=0.35, r_marche=-0.04)
    table_b[2] = replace(table_b[2], r_marche=0.30)
    with pytest.raises(ErreurValidationCAPM) as excinfo:
        verifier_concordance_marche(_table_a(), table_b)
    messages = list(excinfo.value.messages)
    assert len(messages) == 3
    assert any("Scénario 1 (Récession) : P différent" in m for m in messages)
    assert any("Scénario 1 (Récession) : R_M différent" in m for m in messages)
    assert any("Scénario 3 (Expansion) : R_M différent" in m for m in messages)


def test_nombres_de_scenarios_differents_bloque() -> None:
    table_b = _table_b()[:2]
    with pytest.raises(ErreurValidationCAPM) as excinfo:
        verifier_concordance_marche(_table_a(), table_b)
    messages = list(excinfo.value.messages)
    assert any(
        "même nombre de scénarios" in m and "tableau A : 3" in m and "tableau B : 2" in m
        for m in messages
    ), messages


def test_libelles_differents_bloquent() -> None:
    table_b = _table_b()
    table_b[1] = replace(table_b[1], nom="Milieu")
    with pytest.raises(ErreurValidationCAPM) as excinfo:
        verifier_concordance_marche(_table_a(), table_b)
    messages = list(excinfo.value.messages)
    assert len(messages) == 1
    assert "Scénario 2 : libellés différents" in messages[0]
    assert "A : « Central »" in messages[0]
    assert "B : « Milieu »" in messages[0]


def test_ordre_des_scenarios_different_bloque() -> None:
    table_b = [_table_b()[0], _table_b()[2], _table_b()[1]]
    with pytest.raises(ErreurValidationCAPM) as excinfo:
        verifier_concordance_marche(_table_a(), table_b)
    assert "libellés différents" in str(excinfo.value)


def test_valeur_manquante_dans_un_tableau() -> None:
    table_b = _table_b()
    table_b[0] = replace(table_b[0], probabilite=None)
    with pytest.raises(ErreurValidationCAPM) as excinfo:
        verifier_concordance_marche(_table_a(), table_b)
    messages = list(excinfo.value.messages)
    assert len(messages) == 1
    assert "Scénario 1 « Récession » (tableau B)" in messages[0]
    assert "P est manquante" in messages[0]


def test_valeur_non_finie_et_hors_bornes_dans_un_tableau() -> None:
    table_a = _table_a()
    table_a[1] = replace(table_a[1], probabilite=1.2, r_marche=float("nan"))
    with pytest.raises(ErreurValidationCAPM) as excinfo:
        verifier_concordance_marche(table_a, _table_b())
    messages = list(excinfo.value.messages)
    # P hors bornes, R_M manquant, et P différent entre A et B.
    assert len(messages) == 3
    assert any("(tableau A)" in m and "P doit être comprise entre 0 et 1" in m for m in messages)
    assert any("(tableau A)" in m and "R_M est manquante" in m for m in messages)
    assert any("Scénario 2 (Central) : P différent" in m for m in messages)


def test_tolerance_personnalisee() -> None:
    table_b = _table_b()
    table_b[1] = replace(table_b[1], r_marche=0.1001)
    with pytest.raises(ErreurValidationCAPM):
        verifier_concordance_marche(_table_a(), table_b)
    verifier_concordance_marche(_table_a(), table_b, tolerance=1e-4)  # ne lève pas
    with pytest.raises(ErreurValidationCAPM):
        verifier_concordance_marche(_table_a(), table_b, tolerance=1e-5)


def test_tableaux_vides_concordent() -> None:
    verifier_concordance_marche([], [])  # rien à comparer, aucune divergence


def test_tolerance_invalide() -> None:
    with pytest.raises(ValueError):
        verifier_concordance_marche(_table_a(), _table_b(), tolerance=-1e-9)
    with pytest.raises(ValueError):
        verifier_concordance_marche(_table_a(), _table_b(), tolerance=float("nan"))
    with pytest.raises(TypeError):
        verifier_concordance_marche(_table_a(), _table_b(), tolerance=True)  # type: ignore[arg-type]
