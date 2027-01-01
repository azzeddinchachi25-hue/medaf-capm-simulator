"""Moteur MEDAF/CAPM — logique métier indépendante de l'interface.

Point d'entrée principal : :func:`core.calculations.calculer_capm`.
Convention : taux et rendements en décimal (0.05 = 5 %).
"""

from .calculations import (
    SEUIL_DIAGNOSTIC_ALPHA,
    TOLERANCE_SIGMA_NUL,
    calculer_capm,
    classer_alpha,
)
from .formatting import (
    ESPACE_FINE_INSECABLE,
    ESPACE_INSECABLE,
    NON_DISPONIBLE,
    SIGNE_MOINS,
    formater_beta,
    formater_nombre,
    formater_points,
    formater_pourcentage,
    formater_probabilite,
    formater_sharpe,
)
from .models import (
    CAPMResult,
    Diagnostic,
    EtatProbabilites,
    MarcheScenario,
    MetriquesActif,
    MetriquesMarche,
    Scenario,
)
from .reference import RF_REFERENCE, est_cas_reference, scenarios_reference
from .sensitivity import (
    NOMBRE_POINTS_MAX_SENSIBILITE,
    MatriceSensibilite,
    ParametresSensibilite,
    axe_sensibilite,
    calculer_sensibilite,
    parametres_sensibilite_par_defaut,
)
from .validation import (
    TOLERANCE_CONCORDANCE_MARCHE,
    TOLERANCE_NUMERIQUE,
    TOLERANCE_SOMME_P,
    TOLERANCE_VARIANCE_MARCHE,
    ErreurValidationCAPM,
    analyser_probabilites,
    est_nombre_fini,
    normaliser_probabilites,
    normaliser_scenarios,
    valider_scenarios,
    verifier_concordance_marche,
)
from .version import VERSION_APPLICATION

__all__ = [
    "CAPMResult",
    "Diagnostic",
    "ESPACE_FINE_INSECABLE",
    "ESPACE_INSECABLE",
    "ErreurValidationCAPM",
    "EtatProbabilites",
    "MarcheScenario",
    "MatriceSensibilite",
    "MetriquesActif",
    "MetriquesMarche",
    "NOMBRE_POINTS_MAX_SENSIBILITE",
    "NON_DISPONIBLE",
    "ParametresSensibilite",
    "RF_REFERENCE",
    "SEUIL_DIAGNOSTIC_ALPHA",
    "SIGNE_MOINS",
    "Scenario",
    "TOLERANCE_CONCORDANCE_MARCHE",
    "TOLERANCE_NUMERIQUE",
    "TOLERANCE_SIGMA_NUL",
    "TOLERANCE_SOMME_P",
    "TOLERANCE_VARIANCE_MARCHE",
    "VERSION_APPLICATION",
    "analyser_probabilites",
    "axe_sensibilite",
    "calculer_capm",
    "calculer_sensibilite",
    "classer_alpha",
    "est_cas_reference",
    "est_nombre_fini",
    "formater_beta",
    "formater_nombre",
    "formater_points",
    "formater_pourcentage",
    "formater_probabilite",
    "formater_sharpe",
    "normaliser_probabilites",
    "normaliser_scenarios",
    "parametres_sensibilite_par_defaut",
    "scenarios_reference",
    "valider_scenarios",
    "verifier_concordance_marche",
]
