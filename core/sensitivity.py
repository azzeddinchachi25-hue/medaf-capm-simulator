"""Sensibilité locale de l'alpha au taux sans risque et à la prime de marché.

La grille conserve les bêtas et les rendements attendus calculés par le moteur
à partir des scénarios. Pour chaque combinaison ``(Rf, prime)`` :

* ``Requis_i = Rf + beta_i x prime`` ;
* ``alpha_i = E(R_i) - Requis_i``.

Il s'agit d'une sensibilité locale : modifier Rf ou la prime ne recalcule pas
un nouveau bêta à partir de nouveaux scénarios. Les bornes sont incluses dans
la mesure où elles sont atteignables par pas successifs à partir du minimum.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from numbers import Real
from typing import Any

from .models import CAPMResult
from .validation import ErreurValidationCAPM

#: Nombre maximal de valeurs par axe pour une grille de sensibilité.
NOMBRE_POINTS_MAX_SENSIBILITE = 25


def _est_reel_fini(valeur: Any) -> bool:
    return (
        isinstance(valeur, Real)
        and not isinstance(valeur, bool)
        and math.isfinite(float(valeur))
    )


def _decrire(valeur: Any) -> str:
    if isinstance(valeur, str):
        return f"« {valeur} »"
    return f"« {valeur!r} »"


def _nombre_points(minimum: float, maximum: float, pas: float) -> int:
    """Nombre de valeurs minimum + k x pas ne dépassant pas maximum."""
    return int(math.floor((maximum - minimum) / pas + 1e-9)) + 1


def _controler_max_points(max_points: Any) -> int:
    if isinstance(max_points, bool) or not isinstance(max_points, int) or max_points < 1:
        raise ValueError("max_points doit être un entier strictement positif.")
    return max_points


def axe_sensibilite(
    minimum: float,
    maximum: float,
    pas: float,
    *,
    max_points: int = NOMBRE_POINTS_MAX_SENSIBILITE,
) -> tuple[float, ...]:
    """Construit un axe de valeurs allant de ``minimum`` vers ``maximum`` par ``pas``.

    Les bornes sont incluses lorsque ``maximum`` est atteignable exactement par
    pas successifs depuis ``minimum`` ; sinon la dernière valeur reste
    strictement inférieure à ``maximum``. Un pas supérieur à l'amplitude
    produit un axe réduit à ``minimum``.

    Lève ``ErreurValidationCAPM`` si les paramètres sont invalides ou si la
    grille dépasserait ``max_points`` valeurs.
    """
    maximum_points = _controler_max_points(max_points)
    problemes: list[str] = []
    valeurs: dict[str, float] = {}
    for nom, valeur in (("minimum", minimum), ("maximum", maximum), ("pas", pas)):
        if not _est_reel_fini(valeur):
            problemes.append(
                f"Axe de sensibilité : {nom} doit être un nombre fini "
                f"(valeur reçue : {_decrire(valeur)})."
            )
        else:
            valeurs[nom] = float(valeur)

    if not problemes:
        if valeurs["pas"] <= 0.0:
            problemes.append(
                "Axe de sensibilité : le pas doit être strictement positif "
                f"(valeur reçue : {valeurs['pas']!r})."
            )
        if valeurs["maximum"] < valeurs["minimum"]:
            problemes.append(
                "Axe de sensibilité : le maximum doit être supérieur ou égal au minimum "
                f"(minimum : {valeurs['minimum']!r}, maximum : {valeurs['maximum']!r})."
            )

    if not problemes:
        nombre = _nombre_points(valeurs["minimum"], valeurs["maximum"], valeurs["pas"])
        if nombre > maximum_points:
            problemes.append(
                f"Axe de sensibilité : la grille compterait {nombre} valeurs "
                f"(maximum {maximum_points}). Augmentez le pas ou réduisez l'amplitude."
            )

    if problemes:
        raise ErreurValidationCAPM(problemes)

    depart = valeurs["minimum"]
    increment = valeurs["pas"]
    nombre = _nombre_points(depart, valeurs["maximum"], increment)
    return tuple(depart + rang * increment for rang in range(nombre))


@dataclass(frozen=True, slots=True)
class ParametresSensibilite:
    """Bornes et pas de la grille Rf x prime de marché (en décimal)."""

    rf_min: float
    rf_max: float
    rf_pas: float
    prime_min: float
    prime_max: float
    prime_pas: float

    def __post_init__(self) -> None:
        problemes: list[str] = []
        noms = ("rf_min", "rf_max", "rf_pas", "prime_min", "prime_max", "prime_pas")
        valeurs: dict[str, float] = {}
        for nom in noms:
            valeur = getattr(self, nom)
            if not _est_reel_fini(valeur):
                problemes.append(
                    f"Sensibilité : {nom} doit être un nombre fini "
                    f"(valeur reçue : {_decrire(valeur)})."
                )
            else:
                valeurs[nom] = float(valeur)
                object.__setattr__(self, nom, float(valeur))

        if not problemes:
            for nom_pas, nom_min, nom_max, libelle in (
                ("rf_pas", "rf_min", "rf_max", "Rf"),
                ("prime_pas", "prime_min", "prime_max", "prime de marché"),
            ):
                if valeurs[nom_pas] <= 0.0:
                    problemes.append(
                        f"Sensibilité ({libelle}) : le pas doit être strictement positif "
                        f"(valeur reçue : {valeurs[nom_pas]!r})."
                    )
                if valeurs[nom_max] < valeurs[nom_min]:
                    problemes.append(
                        f"Sensibilité ({libelle}) : le maximum doit être supérieur ou égal "
                        f"au minimum (minimum : {valeurs[nom_min]!r}, "
                        f"maximum : {valeurs[nom_max]!r})."
                    )

        if not problemes:
            for nom_min, nom_max, nom_pas, libelle in (
                ("rf_min", "rf_max", "rf_pas", "Rf"),
                ("prime_min", "prime_max", "prime_pas", "prime de marché"),
            ):
                nombre = _nombre_points(
                    valeurs[nom_min], valeurs[nom_max], valeurs[nom_pas]
                )
                if nombre > NOMBRE_POINTS_MAX_SENSIBILITE:
                    problemes.append(
                        f"Sensibilité ({libelle}) : la grille compterait {nombre} valeurs "
                        f"(maximum {NOMBRE_POINTS_MAX_SENSIBILITE}). "
                        "Augmentez le pas ou réduisez l'amplitude."
                    )

        if problemes:
            raise ErreurValidationCAPM(problemes)

    def axes(self) -> tuple[tuple[float, ...], tuple[float, ...]]:
        """Retourne les axes (Rf, prime) sous forme de tuples de décimaux."""
        return (
            axe_sensibilite(self.rf_min, self.rf_max, self.rf_pas),
            axe_sensibilite(self.prime_min, self.prime_max, self.prime_pas),
        )


@dataclass(frozen=True, slots=True)
class MatriceSensibilite:
    """Grille d'alpha : lignes = Rf croissant, colonnes = prime croissante.

    ``alpha_a`` et ``alpha_b`` contiennent des valeurs décimales (0.01 = 1 pt).
    """

    axe_rf: tuple[float, ...]
    axe_prime: tuple[float, ...]
    alpha_a: tuple[tuple[float, ...], ...]
    alpha_b: tuple[tuple[float, ...], ...]

    @property
    def nombre_rf(self) -> int:
        return len(self.axe_rf)

    @property
    def nombre_prime(self) -> int:
        return len(self.axe_prime)

    def alpha(self, cle: str) -> tuple[tuple[float, ...], ...]:
        """Matrice d'alpha du titre ``"A"`` ou ``"B"``."""
        if cle == "A":
            return self.alpha_a
        if cle == "B":
            return self.alpha_b
        raise ValueError(f"Titre inconnu : {cle!r} (attendu : 'A' ou 'B').")


def parametres_sensibilite_par_defaut(
    resultat: CAPMResult,
    *,
    amplitude_rf: float = 0.02,
    pas_rf: float = 0.01,
    amplitude_prime: float = 0.04,
    pas_prime: float = 0.02,
) -> ParametresSensibilite:
    """Grille par défaut centrée sur Rf et la prime du résultat.

    Valeurs par défaut : Rf à ± 2 points par pas de 1 point, prime à ± 4 points
    par pas de 2 points, soit 5 x 5 valeurs pour le cas de référence.
    """
    if not isinstance(resultat, CAPMResult):
        raise TypeError("resultat doit être un CAPMResult.")
    for nom, valeur in (
        ("amplitude_rf", amplitude_rf),
        ("pas_rf", pas_rf),
        ("amplitude_prime", amplitude_prime),
        ("pas_prime", pas_prime),
    ):
        if not _est_reel_fini(valeur) or float(valeur) <= 0.0:
            raise ErreurValidationCAPM(
                f"Sensibilité : {nom} doit être un nombre fini strictement positif "
                f"(valeur reçue : {_decrire(valeur)})."
            )
    rf = resultat.rf
    prime = resultat.marche.prime_marche
    return ParametresSensibilite(
        rf_min=rf - float(amplitude_rf),
        rf_max=rf + float(amplitude_rf),
        rf_pas=float(pas_rf),
        prime_min=prime - float(amplitude_prime),
        prime_max=prime + float(amplitude_prime),
        prime_pas=float(pas_prime),
    )


def calculer_sensibilite(
    resultat: CAPMResult,
    parametres: ParametresSensibilite | None = None,
) -> MatriceSensibilite:
    """Calcule la grille d'alpha des titres A et B pour Rf x prime.

    Sans ``parametres``, la grille par défaut centrée sur le résultat est
    utilisée. La formule appliquée est ``alpha_i = E(R_i) - (Rf + beta_i x prime)``.
    """
    if not isinstance(resultat, CAPMResult):
        raise TypeError("resultat doit être un CAPMResult.")
    if parametres is None:
        parametres = parametres_sensibilite_par_defaut(resultat)
    if not isinstance(parametres, ParametresSensibilite):
        raise TypeError("parametres doit être un ParametresSensibilite.")

    axe_rf, axe_prime = parametres.axes()

    def _matrice(beta: float, rendement_attendu: float) -> tuple[tuple[float, ...], ...]:
        return tuple(
            tuple(rendement_attendu - (rf + beta * prime) for prime in axe_prime)
            for rf in axe_rf
        )

    return MatriceSensibilite(
        axe_rf=axe_rf,
        axe_prime=axe_prime,
        alpha_a=_matrice(resultat.titre_a.beta, resultat.titre_a.rendement_attendu),
        alpha_b=_matrice(resultat.titre_b.beta, resultat.titre_b.rendement_attendu),
    )
