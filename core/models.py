"""Modèles de données du moteur MEDAF/CAPM.

Convention d'unités (valable pour tout le paquet ``core``) :

* les taux et rendements sont exprimés en **décimal** : ``0.05`` = 5 % ;
* les probabilités sont exprimées en **fraction** : ``0.30`` = 30 % ;
* les écarts-types, covariances et variances découlent de ces unités
  (une variance de ``0.0135`` correspond à 135 %%²) ;
* les écarts d'alpha (``alpha``, ``seuil_alpha``) sont eux aussi en décimal :
  ``0.001`` = 0,10 point de pourcentage.

La conversion depuis/vers les points de pourcentage (affichage, saisie) est
faite par les couches d'interface et d'import/export, jamais silencieusement
par le moteur.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from enum import Enum


class Diagnostic(str, Enum):
    """Appréciation du titre au regard du MEDAF."""

    SOUS_EVALUE = "sous_evalue"
    SUR_EVALUE = "sur_evalue"
    EQUILIBRE = "equilibre"

    @property
    def libelle(self) -> str:
        """Libellé français prêt à afficher."""
        return _LIBELLES_DIAGNOSTIC[self]


_LIBELLES_DIAGNOSTIC = {
    Diagnostic.SOUS_EVALUE: "Sous-évalué",
    Diagnostic.SUR_EVALUE: "Surévalué",
    Diagnostic.EQUILIBRE: "Proche de l'équilibre",
}


@dataclass(frozen=True, slots=True)
class Scenario:
    """Un scénario commun au marché et aux deux titres.

    Attributs
    ---------
    nom : str
        Libellé du scénario (ex. « Récession »).
    probabilite : float
        Probabilité P du scénario, dans [0, 1].
    r_marche : float
        Rendement du marché R_M sur le scénario (décimal).
    r_a, r_b : float
        Rendements des titres A et B sur le scénario (décimal).
    """

    nom: str
    probabilite: float
    r_marche: float
    r_a: float
    r_b: float


@dataclass(frozen=True, slots=True)
class MarcheScenario:
    """Ligne « marché » d'un tableau de scénarios propre à un titre.

    Utilisé pour contrôler la concordance de deux tableaux importés
    séparément (un pour A, un pour B) avant de les fusionner.
    """

    nom: str
    probabilite: float
    r_marche: float


@dataclass(frozen=True, slots=True)
class MetriquesMarche:
    """Moments du marché, pondérés par les probabilités (sans correction n-1)."""

    rendement_attendu: float
    variance: float
    ecart_type: float
    prime_marche: float


@dataclass(frozen=True, slots=True)
class MetriquesActif:
    """Résultats MEDAF d'un titre."""

    cle: str
    libelle: str
    rendement_attendu: float
    variance: float
    ecart_type: float
    covariance_marche: float
    beta: float
    rendement_requis: float
    alpha: float
    sharpe: float | None
    diagnostic: Diagnostic


@dataclass(frozen=True, slots=True)
class EtatProbabilites:
    """Résumé du contrôle des probabilités, destiné au bandeau de contrôle.

    * ``somme`` : somme des P numériques, ou ``None`` si une P est manquante
      ou non numérique (impossible à sommer) ;
    * ``ecart`` : ``somme - 1`` ou ``None`` ;
    * ``bornes_ok`` : ``True`` si toutes les P numériques sont dans [0, 1],
      ``False`` sinon, ``None`` si aucune P numérique ;
    * ``somme_ok`` : ``True`` si |ΣP − 1| <= tolérance, ``None`` si la somme
      n'est pas calculable.
    """

    somme: float | None
    ecart: float | None
    bornes_ok: bool | None
    somme_ok: bool | None


@dataclass(frozen=True, slots=True)
class CAPMResult:
    """Résultat complet et immuable d'une simulation MEDAF en mode scénarios."""

    rf: float
    seuil_alpha: float
    tolerance_somme_p: float
    scenarios: tuple[Scenario, ...]
    marche: MetriquesMarche
    titre_a: MetriquesActif
    titre_b: MetriquesActif

    @property
    def somme_probabilites(self) -> float:
        """Somme des probabilités effectivement utilisée dans les calculs."""
        return math.fsum(s.probabilite for s in self.scenarios)

    @property
    def ecart_beta(self) -> float:
        """Écart de bêta entre les deux titres, défini comme bêta(A) - bêta(B)."""
        return self.titre_a.beta - self.titre_b.beta

    @property
    def ecart_alpha(self) -> float:
        """Écart d'alpha entre les deux titres, défini comme alpha(A) - alpha(B)."""
        return self.titre_a.alpha - self.titre_b.alpha

    @property
    def ecart_sharpe(self) -> float | None:
        """Écart de Sharpe A - B, ou ``None`` si l'un des deux Sharpe n'est pas défini."""
        if self.titre_a.sharpe is None or self.titre_b.sharpe is None:
            return None
        return self.titre_a.sharpe - self.titre_b.sharpe

    @property
    def actifs(self) -> tuple[MetriquesActif, MetriquesActif]:
        """Les deux titres, dans l'ordre (A, B)."""
        return (self.titre_a, self.titre_b)

    def actif(self, cle: str) -> MetriquesActif:
        """Retourne les métriques du titre ``"A"`` ou ``"B"``."""
        if cle == "A":
            return self.titre_a
        if cle == "B":
            return self.titre_b
        raise ValueError(f"Titre inconnu : {cle!r} (attendu : 'A' ou 'B').")
