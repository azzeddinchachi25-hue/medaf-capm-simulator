"""Tests de la sensibilité locale de l'alpha (Rf × prime de marché)."""

from __future__ import annotations

import math
from dataclasses import replace

import pytest

from core import (
    NOMBRE_POINTS_MAX_SENSIBILITE,
    RF_REFERENCE,
    ErreurValidationCAPM,
    ParametresSensibilite,
    calculer_capm,
    calculer_sensibilite,
    parametres_sensibilite_par_defaut,
    scenarios_reference,
)
from core.sensitivity import axe_sensibilite


# ---------------------------------------------------------------------------
# Axe de sensibilité
# ---------------------------------------------------------------------------


def test_axe_inclut_les_bornes_atteignables() -> None:
    axe = axe_sensibilite(0.03, 0.07, 0.01)
    assert axe == pytest.approx((0.03, 0.04, 0.05, 0.06, 0.07))
    assert len(axe) == 5


def test_axe_exclut_une_borne_non_atteignable() -> None:
    # 0,03 + k × 0,02 : 0,03, 0,05, 0,07 ; 0,075 n'est pas atteint.
    axe = axe_sensibilite(0.03, 0.075, 0.02)
    assert axe == pytest.approx((0.03, 0.05, 0.07))
    assert all(valeur <= 0.075 for valeur in axe)


def test_axe_tolerance_flottante_sur_la_borne() -> None:
    # 0,03 + 2 × 0,02 vaut 0,07 : la borne doit être incluse malgré les flottants.
    axe = axe_sensibilite(0.03, 0.07, 0.02)
    assert len(axe) == 3
    assert axe[-1] == pytest.approx(0.07)


def test_axe_pas_superieur_a_l_amplitude_reduit_a_minimum() -> None:
    axe = axe_sensibilite(0.05, 0.06, 0.02)
    assert axe == pytest.approx((0.05,))


def test_axe_minimum_egal_maximum() -> None:
    assert axe_sensibilite(0.04, 0.04, 0.01) == pytest.approx((0.04,))


@pytest.mark.parametrize(
    ("minimum", "maximum", "pas", "fragment"),
    [
        (0.03, 0.07, 0.0, "le pas doit être strictement positif"),
        (0.03, 0.07, -0.01, "le pas doit être strictement positif"),
        (0.07, 0.03, 0.01, "le maximum doit être supérieur ou égal au minimum"),
        (math.nan, 0.07, 0.01, "minimum doit être un nombre fini"),
        (0.03, math.inf, 0.01, "maximum doit être un nombre fini"),
        (0.03, 0.07, math.nan, "pas doit être un nombre fini"),
        (None, 0.07, 0.01, "minimum doit être un nombre fini"),
        (True, 0.07, 0.01, "minimum doit être un nombre fini"),
        ("0.03", 0.07, 0.01, "minimum doit être un nombre fini"),
    ],
)
def test_axe_parametres_invalides(
    minimum: object, maximum: object, pas: object, fragment: str
) -> None:
    with pytest.raises(ErreurValidationCAPM) as excinfo:
        axe_sensibilite(minimum, maximum, pas)  # type: ignore[arg-type]
    assert any(fragment in message for message in excinfo.value.messages)


def test_axe_depasse_le_nombre_maximal_de_points() -> None:
    with pytest.raises(ErreurValidationCAPM) as excinfo:
        axe_sensibilite(0.0, 0.10, 0.01, max_points=10)
    message = " ".join(excinfo.value.messages)
    assert "11 valeurs" in message
    assert "maximum 10" in message

    # 25 valeurs est la limite par défaut : accepté ; 26 refusé.
    assert len(axe_sensibilite(0.0, 0.24, 0.01)) == NOMBRE_POINTS_MAX_SENSIBILITE
    with pytest.raises(ErreurValidationCAPM) as excinfo:
        axe_sensibilite(0.0, 0.25, 0.01)
    assert "26 valeurs" in " ".join(excinfo.value.messages)
    assert "maximum 25" in " ".join(excinfo.value.messages)


@pytest.mark.parametrize("max_points", [0, -1, 1.5, True, "25", None])
def test_axe_max_points_invalide(max_points: object) -> None:
    with pytest.raises(ValueError, match="max_points"):
        axe_sensibilite(0.03, 0.07, 0.01, max_points=max_points)  # type: ignore[arg-type]


# ---------------------------------------------------------------------------
# Paramètres de sensibilité
# ---------------------------------------------------------------------------


def test_parametres_par_defaut_du_cas_de_reference(resultat_ref) -> None:
    parametres = parametres_sensibilite_par_defaut(resultat_ref)
    assert parametres.rf_min == pytest.approx(0.03)
    assert parametres.rf_max == pytest.approx(0.07)
    assert parametres.rf_pas == pytest.approx(0.01)
    assert parametres.prime_min == pytest.approx(0.01)
    assert parametres.prime_max == pytest.approx(0.09)
    assert parametres.prime_pas == pytest.approx(0.02)

    axe_rf, axe_prime = parametres.axes()
    assert len(axe_rf) == 5
    assert len(axe_prime) == 5
    assert axe_rf == pytest.approx((0.03, 0.04, 0.05, 0.06, 0.07))
    assert axe_prime == pytest.approx((0.01, 0.03, 0.05, 0.07, 0.09))


def test_parametres_par_defaut_centres_sur_le_resultat() -> None:
    resultat = calculer_capm(scenarios_reference(), 0.03)
    parametres = parametres_sensibilite_par_defaut(resultat)
    assert parametres.rf_min == pytest.approx(0.01)
    assert parametres.rf_max == pytest.approx(0.05)
    assert parametres.prime_min == pytest.approx(0.03)
    assert parametres.prime_max == pytest.approx(0.11)


def test_parametres_par_defaut_amplitudes_personnalisees(resultat_ref) -> None:
    parametres = parametres_sensibilite_par_defaut(
        resultat_ref,
        amplitude_rf=0.01,
        pas_rf=0.005,
        amplitude_prime=0.02,
        pas_prime=0.01,
    )
    axe_rf, axe_prime = parametres.axes()
    assert axe_rf == pytest.approx((0.04, 0.045, 0.05, 0.055, 0.06))
    assert axe_prime == pytest.approx((0.03, 0.04, 0.05, 0.06, 0.07))


@pytest.mark.parametrize(
    ("nom", "valeur"),
    [
        ("amplitude_rf", 0.0),
        ("amplitude_rf", -0.01),
        ("pas_rf", 0.0),
        ("pas_rf", math.nan),
        ("amplitude_prime", math.inf),
        ("pas_prime", -0.01),
        ("pas_prime", "0.01"),
    ],
)
def test_parametres_par_defaut_invalides(resultat_ref, nom: str, valeur: object) -> None:
    with pytest.raises(ErreurValidationCAPM) as excinfo:
        parametres_sensibilite_par_defaut(resultat_ref, **{nom: valeur})
    assert nom in " ".join(excinfo.value.messages)


def test_parametres_sensibilite_validation() -> None:
    with pytest.raises(ErreurValidationCAPM) as excinfo:
        ParametresSensibilite(
            rf_min=0.05,
            rf_max=0.04,
            rf_pas=0.01,
            prime_min=0.01,
            prime_max=0.09,
            prime_pas=0.0,
        )
    messages = " ".join(excinfo.value.messages)
    assert "Rf" in messages
    assert "prime de marché" in messages
    assert "le pas doit être strictement positif" in messages
    assert "le maximum doit être supérieur ou égal au minimum" in messages


def test_parametres_sensibilite_limite_25_points() -> None:
    # 25 valeurs sur chaque axe : accepté.
    parametres = ParametresSensibilite(
        rf_min=0.0,
        rf_max=0.24,
        rf_pas=0.01,
        prime_min=0.0,
        prime_max=0.24,
        prime_pas=0.01,
    )
    axes = parametres.axes()
    assert len(axes[0]) == 25 and len(axes[1]) == 25

    with pytest.raises(ErreurValidationCAPM) as excinfo:
        ParametresSensibilite(
            rf_min=0.0,
            rf_max=0.25,
            rf_pas=0.01,
            prime_min=0.0,
            prime_max=0.25,
            prime_pas=0.01,
        )
    messages = " ".join(excinfo.value.messages)
    assert "26 valeurs" in messages
    assert "maximum 25" in messages
    assert "Rf" in messages and "prime de marché" in messages


def test_parametres_sensibilite_pas_trop_grand_accepte() -> None:
    # Un pas supérieur à l'amplitude donne un axe réduit à une seule valeur.
    parametres = ParametresSensibilite(
        rf_min=0.05,
        rf_max=0.05,
        rf_pas=0.01,
        prime_min=0.05,
        prime_max=0.06,
        prime_pas=0.02,
    )
    axe_rf, axe_prime = parametres.axes()
    assert axe_rf == pytest.approx((0.05,))
    assert axe_prime == pytest.approx((0.05,))


# ---------------------------------------------------------------------------
# Matrice d'alpha
# ---------------------------------------------------------------------------


def test_matrice_reference_grille_5x5_et_alpha_au_centre(resultat_ref) -> None:
    matrice = calculer_sensibilite(resultat_ref)
    assert matrice.nombre_rf == 5
    assert matrice.nombre_prime == 5
    assert matrice.axe_rf == pytest.approx((0.03, 0.04, 0.05, 0.06, 0.07))
    assert matrice.axe_prime == pytest.approx((0.01, 0.03, 0.05, 0.07, 0.09))
    assert len(matrice.alpha_a) == 5
    assert all(len(ligne) == 5 for ligne in matrice.alpha_a)
    assert len(matrice.alpha_b) == 5
    assert all(len(ligne) == 5 for ligne in matrice.alpha_b)

    # Au centre (Rf = 5 %, prime = 5 %), on retrouve exactement les alphas du moteur.
    assert matrice.alpha_a[2][2] == pytest.approx(resultat_ref.titre_a.alpha)
    assert matrice.alpha_b[2][2] == pytest.approx(resultat_ref.titre_b.alpha)
    assert matrice.alpha_a[2][2] == pytest.approx(-0.01)
    assert matrice.alpha_b[2][2] == pytest.approx(0.05 / 3)


def test_matrice_reference_valeurs_formule_locale(resultat_ref) -> None:
    matrice = calculer_sensibilite(resultat_ref)
    beta_a = resultat_ref.titre_a.beta
    beta_b = resultat_ref.titre_b.beta
    e_a = resultat_ref.titre_a.rendement_attendu
    e_b = resultat_ref.titre_b.rendement_attendu
    assert beta_a == pytest.approx(1.6)
    assert beta_b == pytest.approx(7 / 15)

    for indice_rf, rf in enumerate(matrice.axe_rf):
        for indice_prime, prime in enumerate(matrice.axe_prime):
            assert matrice.alpha_a[indice_rf][indice_prime] == pytest.approx(
                e_a - (rf + beta_a * prime)
            )
            assert matrice.alpha_b[indice_rf][indice_prime] == pytest.approx(
                e_b - (rf + beta_b * prime)
            )

    # Coins : (Rf = 3 %, prime = 1 %) et (Rf = 7 %, prime = 9 %).
    assert matrice.alpha_a[0][0] == pytest.approx(0.12 - (0.03 + 1.6 * 0.01))
    assert matrice.alpha_b[0][0] == pytest.approx(0.09 - (0.03 + (7 / 15) * 0.01))
    assert matrice.alpha_a[4][4] == pytest.approx(0.12 - (0.07 + 1.6 * 0.09))
    assert matrice.alpha_b[4][4] == pytest.approx(0.09 - (0.07 + (7 / 15) * 0.09))
    assert matrice.alpha_a[0][0] == pytest.approx(0.074)
    assert matrice.alpha_a[4][4] == pytest.approx(-0.094)
    assert matrice.alpha_b[4][4] == pytest.approx(-0.022)


def test_matrice_accesseur_alpha_et_erreur(resultat_ref) -> None:
    matrice = calculer_sensibilite(resultat_ref)
    assert matrice.alpha("A") == matrice.alpha_a
    assert matrice.alpha("B") == matrice.alpha_b
    with pytest.raises(ValueError, match="Titre inconnu"):
        matrice.alpha("C")


def test_matrice_centre_sur_chaque_resultat() -> None:
    # Le centre de la grille par défaut redonne toujours l'alpha du résultat courant.
    for rf in (0.0, 0.03, 0.05, 0.08):
        resultat = calculer_capm(scenarios_reference(), rf)
        matrice = calculer_sensibilite(resultat)
        axe_rf, axe_prime = matrice.axe_rf, matrice.axe_prime
        indice_rf = min(range(len(axe_rf)), key=lambda i: abs(axe_rf[i] - rf))
        indice_prime = min(
            range(len(axe_prime)),
            key=lambda i: abs(axe_prime[i] - resultat.marche.prime_marche),
        )
        assert axe_rf[indice_rf] == pytest.approx(rf)
        assert axe_prime[indice_prime] == pytest.approx(resultat.marche.prime_marche)
        assert matrice.alpha_a[indice_rf][indice_prime] == pytest.approx(
            resultat.titre_a.alpha
        )
        assert matrice.alpha_b[indice_rf][indice_prime] == pytest.approx(
            resultat.titre_b.alpha
        )


def test_matrice_parametres_personnalises(resultat_ref) -> None:
    parametres = ParametresSensibilite(
        rf_min=0.04,
        rf_max=0.06,
        rf_pas=0.01,
        prime_min=0.03,
        prime_max=0.07,
        prime_pas=0.02,
    )
    matrice = calculer_sensibilite(resultat_ref, parametres)
    assert matrice.axe_rf == pytest.approx((0.04, 0.05, 0.06))
    assert matrice.axe_prime == pytest.approx((0.03, 0.05, 0.07))
    assert matrice.alpha_a[1][1] == pytest.approx(-0.01)
    # Rf = 4 %, prime = 7 % : requis A = 4 % + 1,6 × 7 % = 15,20 % ; alpha = −3,20 pt.
    assert matrice.alpha_a[0][2] == pytest.approx(0.12 - (0.04 + 1.6 * 0.07))
    assert matrice.alpha_a[0][2] == pytest.approx(-0.032)


def test_matrice_grille_1x1(resultat_ref) -> None:
    parametres = ParametresSensibilite(
        rf_min=0.05,
        rf_max=0.05,
        rf_pas=0.01,
        prime_min=0.05,
        prime_max=0.05,
        prime_pas=0.01,
    )
    matrice = calculer_sensibilite(resultat_ref, parametres)
    assert matrice.nombre_rf == 1 and matrice.nombre_prime == 1
    assert matrice.alpha_a == ((pytest.approx(-0.01),),)
    assert matrice.alpha_b == ((pytest.approx(0.05 / 3),),)


def test_matrice_grille_maximale_25x25(resultat_ref) -> None:
    parametres = ParametresSensibilite(
        rf_min=0.0,
        rf_max=0.24,
        rf_pas=0.01,
        prime_min=0.0,
        prime_max=0.24,
        prime_pas=0.01,
    )
    matrice = calculer_sensibilite(resultat_ref, parametres)
    assert matrice.nombre_rf == 25 and matrice.nombre_prime == 25
    assert len(matrice.alpha_a) == 25
    assert all(len(ligne) == 25 for ligne in matrice.alpha_a)
    assert len(matrice.alpha_b) == 25
    assert all(len(ligne) == 25 for ligne in matrice.alpha_b)


def test_sensibilite_types_invalides(resultat_ref) -> None:
    with pytest.raises(TypeError, match="CAPMResult"):
        parametres_sensibilite_par_defaut(None)  # type: ignore[arg-type]
    with pytest.raises(TypeError, match="CAPMResult"):
        calculer_sensibilite(None)  # type: ignore[arg-type]
    with pytest.raises(TypeError, match="ParametresSensibilite"):
        calculer_sensibilite(resultat_ref, "grille")  # type: ignore[arg-type]


def test_matrice_avec_scenarios_modifies() -> None:
    # Le bêta est recalculé par le moteur ; la sensibilité conserve ce bêta constant.
    scenarios = [replace(s, r_a=s.r_a + 0.03) for s in scenarios_reference()]
    resultat = calculer_capm(scenarios, RF_REFERENCE)
    matrice = calculer_sensibilite(resultat)
    assert matrice.alpha_a[2][2] == pytest.approx(resultat.titre_a.alpha)
    assert matrice.alpha_a[2][2] == pytest.approx(-0.01 + 0.03)
    # Le bêta de A ne change pas quand on ajoute une constante à tous ses rendements.
    assert resultat.titre_a.beta == pytest.approx(1.6)
