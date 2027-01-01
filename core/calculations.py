"""Moteur de calcul MEDAF/CAPM en mode scénarios.

Toutes les entrées et sorties monétaires sont en décimal (0.05 = 5 %).

Formules (moments pondérés par les probabilités P, sans correction n-1) :

* E(R)        = Σ P · R
* Var(R)      = Σ P · (R − E(R))²
* Cov(Ri, RM) = Σ P · (Ri − E(Ri)) · (RM − E(RM))
* βi          = Cov(Ri, RM) / Var(RM)
* Requis_i    = Rf + βi · (E(RM) − Rf)
* αi          = E(Ri) − Requis_i
* Sharpe_i    = (E(Ri) − Rf) / σi, non défini si σi = 0

Diagnostic : α > +0,10 point (0.001 en décimal) → sous-évalué ;
α < −0,10 point → surévalué ; sinon proche de l'équilibre.
"""

from __future__ import annotations

import math
from numbers import Real
from typing import Any, Sequence

from .models import (
    CAPMResult,
    Diagnostic,
    MetriquesActif,
    MetriquesMarche,
    Scenario,
)
from .validation import (
    TOLERANCE_NUMERIQUE,
    TOLERANCE_SOMME_P,
    TOLERANCE_VARIANCE_MARCHE,
    ErreurValidationCAPM,
    valider_scenarios,
)

#: Seuil de diagnostic de l'alpha : 0,10 point de pourcentage = 0.001 en décimal.
SEUIL_DIAGNOSTIC_ALPHA = 0.001

#: En deçà de cet écart-type (en décimal), le titre est considéré sans risque
#: de dispersion et son ratio de Sharpe n'est pas défini.
TOLERANCE_SIGMA_NUL = 1e-15


def _esperance(valeurs: Sequence[float], poids: Sequence[float]) -> float:
    """Moyenne pondérée E(R) = Σ P·R (sommation compensée)."""
    return math.fsum(p * r for p, r in zip(poids, valeurs))


def _variance(
    valeurs: Sequence[float],
    poids: Sequence[float],
    moyenne: float,
) -> float:
    """Variance pondérée Var(R) = Σ P·(R − E(R))² (sans correction n-1)."""
    return math.fsum(p * (r - moyenne) ** 2 for p, r in zip(poids, valeurs))


def _covariance(
    x: Sequence[float],
    y: Sequence[float],
    poids: Sequence[float],
    moyenne_x: float,
    moyenne_y: float,
) -> float:
    """Covariance pondérée Cov(X, Y) = Σ P·(X − E(X))·(Y − E(Y))."""
    return math.fsum(
        p * (vx - moyenne_x) * (vy - moyenne_y)
        for p, vx, vy in zip(poids, x, y)
    )


def classer_alpha(
    alpha: float,
    seuil_alpha: float = SEUIL_DIAGNOSTIC_ALPHA,
) -> Diagnostic:
    """Classe un alpha selon le seuil de diagnostic (en décimal).

    * ``alpha > seuil_alpha``  → ``Diagnostic.SOUS_EVALUE`` ;
    * ``alpha < -seuil_alpha`` → ``Diagnostic.SUR_EVALUE`` ;
    * sinon                    → ``Diagnostic.EQUILIBRE``.

    Une marge numérique de ``TOLERANCE_NUMERIQUE`` (1e-12 en décimal, soit
    1e-10 point) est appliquée autour des bornes pour ne pas classer un alpha
    exactement égal au seuil selon les aléas du calcul flottant. Un alpha qui
    dépasse le seuil de plus de cette marge est classé strictement.
    """
    for nom, valeur in (("alpha", alpha), ("seuil_alpha", seuil_alpha)):
        if isinstance(valeur, bool) or not isinstance(valeur, Real):
            raise TypeError(f"{nom} doit être un nombre.")
        if not math.isfinite(float(valeur)):
            raise ValueError(f"{nom} doit être un nombre fini.")
    seuil = float(seuil_alpha)
    if seuil < 0.0:
        raise ValueError("seuil_alpha doit être positif ou nul.")
    a = float(alpha)
    if a > seuil + TOLERANCE_NUMERIQUE:
        return Diagnostic.SOUS_EVALUE
    if a < -seuil - TOLERANCE_NUMERIQUE:
        return Diagnostic.SUR_EVALUE
    return Diagnostic.EQUILIBRE


def _controler_parametre(valeur: Any, nom: str) -> float:
    if isinstance(valeur, bool) or not isinstance(valeur, Real):
        raise TypeError(f"{nom} doit être un nombre.")
    flottant = float(valeur)
    if not math.isfinite(flottant):
        raise ValueError(f"{nom} doit être un nombre fini.")
    if flottant < 0.0:
        raise ValueError(f"{nom} doit être positif ou nul.")
    return flottant


def _construire_metriques_actif(
    cle: str,
    libelle: str,
    rendements: Sequence[float],
    poids: Sequence[float],
    r_marche: Sequence[float],
    *,
    rf: float,
    rendement_marche: float,
    variance_marche: float,
    seuil_alpha: float,
) -> MetriquesActif:
    """Calcule l'ensemble des métriques MEDAF d'un titre."""
    rendement_attendu = _esperance(rendements, poids)
    variance = _variance(rendements, poids, rendement_attendu)
    ecart_type = math.sqrt(variance)
    covariance = _covariance(
        rendements, r_marche, poids, rendement_attendu, rendement_marche
    )
    beta = covariance / variance_marche
    rendement_requis = rf + beta * (rendement_marche - rf)
    alpha = rendement_attendu - rendement_requis
    if ecart_type <= TOLERANCE_SIGMA_NUL:
        sharpe: float | None = None
    else:
        sharpe = (rendement_attendu - rf) / ecart_type
    return MetriquesActif(
        cle=cle,
        libelle=libelle,
        rendement_attendu=rendement_attendu,
        variance=variance,
        ecart_type=ecart_type,
        covariance_marche=covariance,
        beta=beta,
        rendement_requis=rendement_requis,
        alpha=alpha,
        sharpe=sharpe,
        diagnostic=classer_alpha(alpha, seuil_alpha),
    )


def calculer_capm(
    scenarios: Sequence[Scenario],
    rf: float,
    *,
    tolerance_somme_p: float = TOLERANCE_SOMME_P,
    seuil_alpha: float = SEUIL_DIAGNOSTIC_ALPHA,
) -> CAPMResult:
    """Calcule les métriques MEDAF du marché et des titres A et B.

    Paramètres
    ----------
    scenarios : séquence de ``Scenario``
        Scénarios communs au marché et aux deux titres, en décimal.
    rf : float
        Taux sans risque (décimal).
    tolerance_somme_p : float, optionnel
        Tolérance sur |ΣP − 1| (0,001 par défaut).
    seuil_alpha : float, optionnel
        Seuil de diagnostic de l'alpha en décimal (0,001 = 0,10 point).

    Lève
    ----
    ErreurValidationCAPM
        - valeur manquante ou non numérique ;
        - P hors de [0, 1] ou |ΣP − 1| > tolérance ;
        - variance du marché nulle ou négligeable
          (``Var(R_M) <= 1e-12`` en décimal², tolérance numérique).

    Notes
    -----
    Les probabilités sont utilisées telles quelles : elles ne sont pas
    renormalisées automatiquement. Une somme de 1,0005 est acceptée par le
    contrôle de tolérance et entre telle quelle dans les formules.
    Les calculs reposent sur des sommes compensées (``math.fsum``).
    """
    tolerance = _controler_parametre(tolerance_somme_p, "tolerance_somme_p")
    seuil = _controler_parametre(seuil_alpha, "seuil_alpha")

    liste = tuple(scenarios)
    valider_scenarios(liste, rf, tolerance_somme_p=tolerance)

    rf_float = float(rf)
    scenarios_floats = tuple(
        Scenario(
            nom="" if s.nom is None else str(s.nom),
            probabilite=float(s.probabilite),
            r_marche=float(s.r_marche),
            r_a=float(s.r_a),
            r_b=float(s.r_b),
        )
        for s in liste
    )

    poids = tuple(s.probabilite for s in scenarios_floats)
    r_marche = tuple(s.r_marche for s in scenarios_floats)

    rendement_marche = _esperance(r_marche, poids)
    variance_marche = _variance(r_marche, poids, rendement_marche)

    if variance_marche <= TOLERANCE_VARIANCE_MARCHE:
        raise ErreurValidationCAPM(
            "Variance du marché nulle ou négligeable "
            f"(Var(R_M) = {variance_marche:.3e} ≤ {TOLERANCE_VARIANCE_MARCHE:g} en décimal²) : "
            "le bêta et le MEDAF ne sont pas calculables. "
            "Vérifiez que les rendements du marché diffèrent réellement d'un scénario à l'autre."
        )

    marche = MetriquesMarche(
        rendement_attendu=rendement_marche,
        variance=variance_marche,
        ecart_type=math.sqrt(variance_marche),
        prime_marche=rendement_marche - rf_float,
    )

    parametres_communs = dict(
        rf=rf_float,
        rendement_marche=rendement_marche,
        variance_marche=variance_marche,
        seuil_alpha=seuil,
    )
    titre_a = _construire_metriques_actif(
        "A",
        "Titre A",
        tuple(s.r_a for s in scenarios_floats),
        poids,
        r_marche,
        **parametres_communs,
    )
    titre_b = _construire_metriques_actif(
        "B",
        "Titre B",
        tuple(s.r_b for s in scenarios_floats),
        poids,
        r_marche,
        **parametres_communs,
    )

    return CAPMResult(
        rf=rf_float,
        seuil_alpha=seuil,
        tolerance_somme_p=tolerance,
        scenarios=scenarios_floats,
        marche=marche,
        titre_a=titre_a,
        titre_b=titre_b,
    )
