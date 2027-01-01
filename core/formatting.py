"""Formatage numérique français, partagé par l'écran et les exports.

Convention : les fonctions reçoivent des valeurs en décimal (0.05 = 5 %) et
produisent des chaînes prêtes à l'affichage (virgule décimale, espace fine
insécable pour les milliers, signe moins typographique, espace insécable avant
l'unité). Les exports Excel/Word/PDF réutilisent ces fonctions afin que les
chiffres affichés et exportés soient rigoureusement identiques.
"""

from __future__ import annotations

import math

ESPACE_INSECABLE = "\u00a0"
ESPACE_FINE_INSECABLE = "\u202f"
SIGNE_MOINS = "\u2212"
NON_DISPONIBLE = "n.d."


def _est_affichable(valeur: float | None) -> bool:
    if valeur is None or isinstance(valeur, bool):
        return False
    try:
        return math.isfinite(float(valeur))
    except (TypeError, ValueError):
        return False


def _controler_decimales(decimales: int) -> None:
    if isinstance(decimales, bool) or not isinstance(decimales, int) or decimales < 0:
        raise ValueError("decimales doit être un entier positif ou nul.")


def _nombre(valeur: float, decimales: int, signe: bool) -> str:
    arrondi = round(float(valeur), decimales)
    texte = (
        f"{abs(arrondi):,.{decimales}f}"
        .replace(",", ESPACE_FINE_INSECABLE)
        .replace(".", ",")
    )
    if arrondi < 0:
        return SIGNE_MOINS + texte
    if signe and arrondi > 0:
        return "+" + texte
    return texte


def formater_nombre(
    valeur: float | None,
    decimales: int = 2,
    *,
    signe: bool = False,
) -> str:
    """Formate un nombre en français ; ``n.d.`` si absent ou non fini."""
    _controler_decimales(decimales)
    if not _est_affichable(valeur):
        return NON_DISPONIBLE
    return _nombre(float(valeur), decimales, signe)  # type: ignore[arg-type]


def formater_pourcentage(
    valeur: float | None,
    decimales: int = 2,
    *,
    signe: bool = False,
) -> str:
    """Formate un taux décimal en pourcentage : 0.11619 → « 11,62 % »."""
    _controler_decimales(decimales)
    if not _est_affichable(valeur):
        return NON_DISPONIBLE
    return _nombre(float(valeur) * 100.0, decimales, signe) + ESPACE_INSECABLE + "%"  # type: ignore[arg-type]


def formater_points(
    valeur: float | None,
    decimales: int = 2,
    *,
    signe: bool = True,
) -> str:
    """Formate un écart de taux décimal en points de pourcentage.

    Exemple : alpha = -0.01 (soit -1 %) → « −1,00 pt ».
    """
    _controler_decimales(decimales)
    if not _est_affichable(valeur):
        return NON_DISPONIBLE
    return _nombre(float(valeur) * 100.0, decimales, signe) + ESPACE_INSECABLE + "pt"  # type: ignore[arg-type]


def formater_beta(
    valeur: float | None,
    decimales: int = 3,
    *,
    signe: bool = False,
) -> str:
    """Formate un bêta (ou un écart de bêta avec ``signe=True``)."""
    return formater_nombre(valeur, decimales, signe=signe)


def formater_sharpe(valeur: float | None, decimales: int = 3) -> str:
    """Formate un ratio de Sharpe ; « n.d. » s'il n'est pas défini."""
    return formater_nombre(valeur, decimales)


def formater_probabilite(valeur: float | None, decimales: int = 4) -> str:
    """Formate une probabilité (0,30 → « 0,3000 »)."""
    return formater_nombre(valeur, decimales)
