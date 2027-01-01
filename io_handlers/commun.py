"""Traçabilité, métadonnées et textes partagés par les exports.

Ce module ne dépend ni de Streamlit ni des formats de sortie : il fournit les
éléments communs (horodatage, empreinte SHA-256 des hypothèses, source,
formules de référence, phrases de synthèse et limites) utilisés par le
classeur Excel, le document Word et le rapport PDF.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from core import (
    CAPMResult,
    Diagnostic,
    MetriquesActif,
    VERSION_APPLICATION,
    est_cas_reference,
    formater_beta,
    formater_nombre,
    formater_points,
    formater_pourcentage,
    formater_probabilite,
    formater_sharpe,
)

MENTION_NON_CONSEIL = "Outil pédagogique — pas un conseil en investissement."
MENTION_AMMC = (
    "Aucune conformité ni approbation de l'AMMC n'est revendiquée ; pour toute "
    "information réglementaire, consultez ammc.ma."
)
MENTION_REGLEMENTAIRE = f"{MENTION_NON_CONSEIL} {MENTION_AMMC}"

SOURCE_CAS_REFERENCE = "Cas test de référence fictif (scénarios prédéfinis)"
SOURCE_SCENARIOS_MANNUELS = "Scénarios saisis manuellement dans l'application"


@dataclass(frozen=True)
class MetadonneesExport:
    """Contexte de traçabilité associé à un export.

    En mode Scénarios, ``date_extraction`` et ``empreinte_fichier`` restent
    vides (sans objet). En mode historique, l'appelant les renseigne avec la
    date d'extraction, l'empreinte SHA-256 du fichier importé, la devise et les
    retraitements appliqués.
    """

    source: str
    date_extraction: str | None = None
    empreinte_fichier: str | None = None
    devise: str | None = None
    retraitements: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if not isinstance(self.source, str) or not self.source.strip():
            raise ValueError("MetadonneesExport : la source doit être une chaîne non vide.")
        object.__setattr__(self, "source", self.source.strip())
        retraitements = tuple(
            str(element).strip() for element in self.retraitements if str(element).strip()
        )
        object.__setattr__(self, "retraitements", retraitements)
        for nom in ("date_extraction", "empreinte_fichier", "devise"):
            valeur = getattr(self, nom)
            if valeur is not None:
                if not isinstance(valeur, str) or not valeur.strip():
                    raise ValueError(
                        f"MetadonneesExport : {nom} doit être une chaîne non vide ou None."
                    )
                object.__setattr__(self, nom, valeur.strip())


def metadonnees_scenarios(
    resultat: CAPMResult,
    *,
    source: str | None = None,
) -> MetadonneesExport:
    """Métadonnées par défaut du mode Scénarios (aucun fichier importé)."""
    if not isinstance(resultat, CAPMResult):
        raise TypeError("resultat doit être un CAPMResult.")
    if source is None:
        source = (
            SOURCE_CAS_REFERENCE
            if est_cas_reference(resultat.scenarios, resultat.rf)
            else SOURCE_SCENARIOS_MANNUELS
        )
    return MetadonneesExport(source=source)


# ---------------------------------------------------------------------------
# Horodatage, noms de fichiers et empreinte
# ---------------------------------------------------------------------------


def horodatage_maintenant() -> datetime:
    """Horodatage courant, conscient du fuseau horaire local."""
    return datetime.now().astimezone()


def normaliser_horodatage(horodatage: datetime | None) -> datetime:
    """Retourne un datetime conscient du fuseau (les valeurs naïves sont locales)."""
    if horodatage is None:
        return horodatage_maintenant()
    if not isinstance(horodatage, datetime):
        raise TypeError("horodatage doit être un datetime ou None.")
    if horodatage.tzinfo is None:
        return horodatage.astimezone()
    return horodatage


def formater_horodatage(horodatage: datetime) -> str:
    """Horodatage ISO 8601 à la seconde, avec décalage horaire."""
    return normaliser_horodatage(horodatage).isoformat(timespec="seconds")


def horodatage_naif_utc(horodatage: datetime) -> datetime:
    """Datetime naïf en UTC, pour les propriétés de documents (openpyxl, docx)."""
    return normaliser_horodatage(horodatage).astimezone(timezone.utc).replace(tzinfo=None)


def nom_fichier_export(extension: str, horodatage: datetime | None = None) -> str:
    """Nom de fichier horodaté, par exemple ``MEDAF_CAPM_2026-12-31_1200.xlsx``."""
    if not isinstance(extension, str):
        raise ValueError("extension doit être une chaîne non vide.")
    extension_propre = extension.strip().lstrip(".").lower()
    if not extension_propre or any(caractere.isspace() for caractere in extension_propre):
        raise ValueError("extension doit être non vide et sans espace.")
    date = normaliser_horodatage(horodatage)
    return f"MEDAF_CAPM_{date:%Y-%m-%d_%H%M}.{extension_propre}"


def empreinte_hypotheses(resultat: CAPMResult) -> str:
    """Empreinte SHA-256 canonique des hypothèses (Rf, scénarios, paramètres).

    Deux résultats issus des mêmes hypothèses produisent la même empreinte,
    indépendamment de l'ordre des clés ou de la mise en forme.
    """
    if not isinstance(resultat, CAPMResult):
        raise TypeError("resultat doit être un CAPMResult.")
    charge: dict[str, Any] = {
        "rf": float(resultat.rf),
        "tolerance_somme_p": float(resultat.tolerance_somme_p),
        "seuil_alpha": float(resultat.seuil_alpha),
        "scenarios": [
            {
                "nom": scenario.nom,
                "probabilite": float(scenario.probabilite),
                "r_marche": float(scenario.r_marche),
                "r_a": float(scenario.r_a),
                "r_b": float(scenario.r_b),
            }
            for scenario in resultat.scenarios
        ],
    }
    serialise = json.dumps(
        charge,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return hashlib.sha256(serialise).hexdigest()


# ---------------------------------------------------------------------------
# Formules, sources et limites
# ---------------------------------------------------------------------------


def formules_reference() -> tuple[tuple[str, str], ...]:
    """Formules du moteur, présentées en couples (intitulé, expression)."""
    return (
        ("Rendement attendu", "E(R) = Σ P · R"),
        ("Variance", "Var(R) = Σ P · (R − E(R))² (sans correction n−1)"),
        ("Covariance", "Cov(R_i, R_M) = Σ P · (R_i − E(R_i)) · (R_M − E(R_M))"),
        ("Bêta", "β_i = Cov(R_i, R_M) / Var(R_M)"),
        ("Rendement requis", "Requis_i = Rf + β_i · (E(R_M) − Rf)"),
        ("Alpha de Jensen", "α_i = E(R_i) − Requis_i"),
        (
            "Ratio de Sharpe",
            "Sharpe_i = (E(R_i) − Rf) / σ_i ; non défini si σ_i = 0",
        ),
        (
            "Diagnostic",
            "α > +0,10 pt → sous-évalué ; α < −0,10 pt → surévalué ; "
            "sinon proche de l'équilibre",
        ),
    )


def lignes_source(metadonnees: MetadonneesExport) -> tuple[tuple[str, str], ...]:
    """Lignes de traçabilité de la source, communes à l'audit et aux rapports."""
    return (
        ("Source des données", metadonnees.source),
        (
            "Date d'extraction des données",
            metadonnees.date_extraction
            or "Sans objet — aucune donnée de marché extraite",
        ),
        (
            "Empreinte du fichier importé (SHA-256)",
            metadonnees.empreinte_fichier or "Sans objet — aucun fichier importé",
        ),
        (
            "Devise",
            metadonnees.devise or "Sans objet — rendements exprimés en pourcentage",
        ),
        (
            "Retraitements",
            "; ".join(metadonnees.retraitements)
            if metadonnees.retraitements
            else "Aucun retraitement de données de marché",
        ),
    )


def limites_et_avertissements(
    resultat: CAPMResult,
    metadonnees: MetadonneesExport,
) -> tuple[tuple[str, str], ...]:
    """Limites et mentions obligatoires, présentées en couples (intitulé, texte)."""
    if not isinstance(resultat, CAPMResult):
        raise TypeError("resultat doit être un CAPMResult.")
    if not isinstance(metadonnees, MetadonneesExport):
        raise TypeError("metadonnees doit être un MetadonneesExport.")

    source_detail = metadonnees.source
    if (
        metadonnees.source == SOURCE_CAS_REFERENCE
        and est_cas_reference(resultat.scenarios, resultat.rf)
    ):
        source_detail += (
            " — jeu de données pédagogique fictif, sans lien avec un titre ou un "
            "marché réel."
        )

    return (
        (
            "Nature de l'outil",
            "Outil pédagogique d'analyse MEDAF/CAPM : les résultats ne constituent "
            "pas un conseil en investissement ni une recommandation d'achat, de "
            "vente ou de conservation.",
        ),
        (
            "Portée réglementaire",
            "Aucune conformité ni approbation de l'AMMC n'est revendiquée. Pour "
            "toute information réglementaire, consultez ammc.ma.",
        ),
        ("Source des hypothèses", source_detail),
        (
            "Données de marché",
            "En mode Scénarios, aucune donnée de marché réelle n'est utilisée : les "
            "hypothèses sont fictives (cas de référence) ou saisies par l'utilisateur.",
        ),
        (
            "Méthode de calcul",
            "Moments pondérés par les probabilités subjectives P, sans correction "
            "n−1 : ils ne constituent pas des estimations statistiques. Les "
            "probabilités acceptées ne sont pas renormalisées automatiquement.",
        ),
        (
            "Sensibilité des résultats",
            "Les résultats dépendent entièrement des hypothèses : toute variation de "
            "Rf, de la prime de marché, des rendements ou des probabilités modifie le "
            "bêta, le rendement requis et l'alpha.",
        ),
        (
            "Limites statistiques",
            "En mode Scénarios, pas d'intervalle de confiance, pas de R² ni de test "
            "de significativité ; le diagnostic repose sur un seuil fixe de ± 0,10 pt "
            "d'alpha.",
        ),
        (
            "Liquidité",
            "Non évaluable en mode Scénarios : aucune donnée de volume ni de séances "
            "sans échange n'est disponible.",
        ),
        (
            "Ratio de Sharpe",
            "Non défini lorsque l'écart-type du titre est nul ; affiché « n.d. » le "
            "cas échéant.",
        ),
    )


# ---------------------------------------------------------------------------
# Phrases de synthèse déterministes (partagées par Word et PDF)
# ---------------------------------------------------------------------------


def _position_sml(actif: MetriquesActif) -> str:
    if actif.diagnostic is Diagnostic.SOUS_EVALUE:
        return "au-dessus de la droite SML"
    if actif.diagnostic is Diagnostic.SUR_EVALUE:
        return "sous la droite SML"
    return "à proximité de la droite SML"


def phrase_marche(resultat: CAPMResult) -> str:
    """Description chiffrée du marché et de la droite SML."""
    return (
        f"Marché : avec Rf = {formater_pourcentage(resultat.rf)} et "
        f"ΣP = {formater_probabilite(resultat.somme_probabilites)}, "
        f"E(R_M) = {formater_pourcentage(resultat.marche.rendement_attendu)}, "
        f"σ_M = {formater_pourcentage(resultat.marche.ecart_type)} et prime de marché = "
        f"{formater_points(resultat.marche.prime_marche)} (pente de la droite SML)."
    )


def phrase_actif(actif: MetriquesActif) -> str:
    """Description chiffrée et diagnostic d'un titre."""
    return (
        f"{actif.libelle} — bêta {formater_beta(actif.beta)} ; rendement attendu "
        f"{formater_pourcentage(actif.rendement_attendu)} contre un rendement requis de "
        f"{formater_pourcentage(actif.rendement_requis)}, soit un alpha de "
        f"{formater_points(actif.alpha)} : {actif.diagnostic.libelle.lower()} "
        f"({_position_sml(actif)})."
    )


def _conclusion(resultat: CAPMResult) -> str:
    a, b = resultat.titre_a.diagnostic, resultat.titre_b.diagnostic
    etats = {
        Diagnostic.SOUS_EVALUE: "sous-évalué",
        Diagnostic.SUR_EVALUE: "surévalué",
        Diagnostic.EQUILIBRE: "proche de l'équilibre",
    }
    if a is b:
        if a is Diagnostic.SOUS_EVALUE:
            return (
                "Les deux titres apparaissent sous-évalués au regard du MEDAF et des "
                "seules hypothèses retenues."
            )
        if a is Diagnostic.SUR_EVALUE:
            return (
                "Les deux titres apparaissent surévalués au regard du MEDAF et des "
                "seules hypothèses retenues."
            )
        return (
            "Les deux titres apparaissent proches de l'équilibre au regard du MEDAF "
            "et des seules hypothèses retenues."
        )
    return (
        f"Au regard du MEDAF et des seules hypothèses retenues, le titre A apparaît "
        f"{etats[a]} et le titre B {etats[b]}."
    )


def phrase_comparaison(resultat: CAPMResult) -> str:
    """Comparaison A vs B : bêta, alpha, Sharpe et conclusion diagnostique."""
    ecart_beta = resultat.ecart_beta
    if abs(ecart_beta) <= 1e-12:
        beta_phrase = "Les deux titres présentent la même sensibilité au marché (bêta identique)."
    elif ecart_beta > 0:
        beta_phrase = (
            "Le titre A est plus sensible au marché que le titre B "
            f"(écart de bêta A − B = {formater_beta(ecart_beta, signe=True)})."
        )
    else:
        beta_phrase = (
            "Le titre B est plus sensible au marché que le titre A "
            f"(écart de bêta A − B = {formater_beta(ecart_beta, signe=True)})."
        )

    ecart_alpha = resultat.ecart_alpha
    if abs(ecart_alpha) <= 1e-12:
        alpha_phrase = "Les alphas de Jensen des deux titres sont identiques."
    elif ecart_alpha > 0:
        alpha_phrase = (
            "L'écart d'alpha A − B ressort à "
            f"{formater_points(ecart_alpha)}, en faveur du titre A."
        )
    else:
        alpha_phrase = (
            "L'écart d'alpha A − B ressort à "
            f"{formater_points(ecart_alpha)}, en faveur du titre B."
        )

    if resultat.ecart_sharpe is None:
        sharpe_phrase = (
            "Le ratio de Sharpe n'est pas défini pour au moins un titre "
            "(écart-type nul) ; l'écart de Sharpe n'est donc pas calculable."
        )
    else:
        sharpe_phrase = (
            f"Le ratio de Sharpe vaut {formater_sharpe(resultat.titre_a.sharpe)} pour A "
            f"et {formater_sharpe(resultat.titre_b.sharpe)} pour B "
            f"(écart A − B = {formater_nombre(resultat.ecart_sharpe, 3, signe=True)})."
        )

    return f"{beta_phrase} {alpha_phrase} {sharpe_phrase} {_conclusion(resultat)}"


def paragraphes_synthese(resultat: CAPMResult) -> tuple[str, ...]:
    """Synthèse déterministe en trois paragraphes (marché, titres, comparaison)."""
    if not isinstance(resultat, CAPMResult):
        raise TypeError("resultat doit être un CAPMResult.")
    return (
        phrase_marche(resultat),
        f"{phrase_actif(resultat.titre_a)} {phrase_actif(resultat.titre_b)}",
        phrase_comparaison(resultat),
    )


def resume_marche_court(resultat: CAPMResult) -> str:
    """Résumé compact du marché pour les cartes KPI."""
    return (
        f"Rf {formater_pourcentage(resultat.rf)} · prime "
        f"{formater_points(resultat.marche.prime_marche)} · σ_M "
        f"{formater_pourcentage(resultat.marche.ecart_type)}"
    )
