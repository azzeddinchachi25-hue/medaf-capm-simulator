"""Onglet « Analyse & Transparence » : sensibilité, Monte Carlo et journal de traçabilité.

Toutes les analyses sont déterministes à hypothèses et graine fixées : les
chiffres affichés dérivent uniquement du ``CAPMResult`` de l'écran, sans
donnée externe ni tirage non reproductible.
"""

from __future__ import annotations

import bisect
import html
import math
import random
from dataclasses import dataclass
from datetime import datetime
from typing import Any

import streamlit as st

from app.state import ContexteSimulation
from app.ui import html_panneau_erreurs, html_section_titre
from core import (
    CAPMResult,
    ErreurValidationCAPM,
    NOMBRE_POINTS_MAX_SENSIBILITE,
    MatriceSensibilite,
    ParametresSensibilite,
    SEUIL_DIAGNOSTIC_ALPHA,
    VERSION_APPLICATION,
    calculer_sensibilite,
    formater_beta,
    formater_nombre,
    formater_points,
    formater_pourcentage,
    formater_probabilite,
    formater_sharpe,
    parametres_sensibilite_par_defaut,
)
from io_handlers.commun import (
    MetadonneesExport,
    empreinte_hypotheses,
    formater_horodatage,
    metadonnees_scenarios,
)

GRAINE_DEFAUT = 20260101
NOMBRE_TIRAGES = 10_000
CLE_REVISION_GRILLE = "revision_grille_analyse"


@dataclass(frozen=True, slots=True)
class ResultatMonteCarlo:
    """Statistiques d'une simulation historique par rééchantillonnage des P."""

    graine: int
    tirages: int
    moyenne_alpha_a: float
    moyenne_alpha_b: float
    ecart_type_alpha_a: float
    ecart_type_alpha_b: float
    q05_alpha_a: float
    q95_alpha_a: float
    q05_alpha_b: float
    q95_alpha_b: float
    part_sous_evalue_a: float
    part_sur_evalue_a: float
    part_equilibre_a: float
    part_sous_evalue_b: float
    part_sur_evalue_b: float
    part_equilibre_b: float


def parametres_vers_affichage(
    parametres: ParametresSensibilite, unite: str
) -> dict[str, float]:
    """Convertit les bornes et pas (décimal) vers l'unité d'affichage choisie."""
    facteur = 100.0 if unite == "pct" else 1.0
    return {
        "rf_min": parametres.rf_min * facteur,
        "rf_max": parametres.rf_max * facteur,
        "rf_pas": parametres.rf_pas * facteur,
        "prime_min": parametres.prime_min * facteur,
        "prime_max": parametres.prime_max * facteur,
        "prime_pas": parametres.prime_pas * facteur,
    }


def parametres_depuis_affichage(
    valeurs: dict[str, float], unite: str
) -> ParametresSensibilite:
    """Construit les paramètres décimaux à partir des champs saisis."""
    diviseur = 100.0 if unite == "pct" else 1.0
    return ParametresSensibilite(
        rf_min=float(valeurs["rf_min"]) / diviseur,
        rf_max=float(valeurs["rf_max"]) / diviseur,
        rf_pas=float(valeurs["rf_pas"]) / diviseur,
        prime_min=float(valeurs["prime_min"]) / diviseur,
        prime_max=float(valeurs["prime_max"]) / diviseur,
        prime_pas=float(valeurs["prime_pas"]) / diviseur,
    )


def simuler_monte_carlo(
    resultat: CAPMResult,
    *,
    graine: int = GRAINE_DEFAUT,
    tirages: int = NOMBRE_TIRAGES,
) -> ResultatMonteCarlo:
    """Rééchantillonne les scénarios selon P à graine fixe et mesure l'alpha.

    Pour chaque tirage, un scénario est choisi selon les probabilités P, puis
    ``alpha_i = R_i − (Rf + bêta_i × (R_M − Rf))`` est calculé. La moyenne
    empirique converge vers l'alpha déterministe ; la dispersion illustre la
    variabilité d'échantillonnage, sans constituer un intervalle de confiance.
    """
    if not isinstance(resultat, CAPMResult):
        raise TypeError("resultat doit être un CAPMResult.")
    if tirages < 2:
        raise ValueError("tirages doit être au moins égal à 2.")
    probabilites_cumulees: list[float] = []
    total = 0.0
    for scenario in resultat.scenarios:
        total += float(scenario.probabilite)
        probabilites_cumulees.append(total)
    if total <= 0.0:
        raise ErreurValidationCAPM(
            "Monte Carlo : la somme des probabilités est nulle, rééchantillonnage impossible."
        )
    probabilites_cumulees = [p / total for p in probabilites_cumulees]

    rf = resultat.rf
    beta_a = resultat.titre_a.beta
    beta_b = resultat.titre_b.beta
    rng = random.Random(int(graine))
    alphas_a: list[float] = []
    alphas_b: list[float] = []
    for _ in range(tirages):
        rang = min(
            bisect.bisect_right(probabilites_cumulees, rng.random()),
            len(resultat.scenarios) - 1,
        )
        scenario = resultat.scenarios[rang]
        requis_a = rf + beta_a * (scenario.r_marche - rf)
        requis_b = rf + beta_b * (scenario.r_marche - rf)
        alphas_a.append(float(scenario.r_a) - requis_a)
        alphas_b.append(float(scenario.r_b) - requis_b)

    def _moyenne(valeurs: list[float]) -> float:
        return math.fsum(valeurs) / len(valeurs)

    def _ecart_type(valeurs: list[float], moyenne: float) -> float:
        return math.sqrt(
            math.fsum((valeur - moyenne) ** 2 for valeur in valeurs) / (len(valeurs) - 1)
        )

    def _quantile(valeurs: list[float], q: float) -> float:
        ordonnes = sorted(valeurs)
        return ordonnes[int(round(q * (len(ordonnes) - 1)))]

    def _parts(valeurs: list[float]) -> tuple[float, float, float]:
        sous = sum(v > SEUIL_DIAGNOSTIC_ALPHA for v in valeurs) / len(valeurs)
        sur = sum(v < -SEUIL_DIAGNOSTIC_ALPHA for v in valeurs) / len(valeurs)
        return sous, sur, 1.0 - sous - sur

    moy_a, moy_b = _moyenne(alphas_a), _moyenne(alphas_b)
    sous_a, sur_a, equ_a = _parts(alphas_a)
    sous_b, sur_b, equ_b = _parts(alphas_b)
    return ResultatMonteCarlo(
        graine=int(graine),
        tirages=tirages,
        moyenne_alpha_a=moy_a,
        moyenne_alpha_b=moy_b,
        ecart_type_alpha_a=_ecart_type(alphas_a, moy_a),
        ecart_type_alpha_b=_ecart_type(alphas_b, moy_b),
        q05_alpha_a=_quantile(alphas_a, 0.05),
        q95_alpha_a=_quantile(alphas_a, 0.95),
        q05_alpha_b=_quantile(alphas_b, 0.05),
        q95_alpha_b=_quantile(alphas_b, 0.95),
        part_sous_evalue_a=sous_a,
        part_sur_evalue_a=sur_a,
        part_equilibre_a=equ_a,
        part_sous_evalue_b=sous_b,
        part_sur_evalue_b=sur_b,
        part_equilibre_b=equ_b,
    )


def _couleur_cellule(alpha: float) -> str:
    """Fond doux bleu pour alpha positif, rouge pour alpha négatif."""
    intensite = min(abs(alpha) / 0.05, 1.0)
    if alpha > 0:
        return f"background: rgba(37, 99, 235, {0.08 + 0.28 * intensite:.3f});"
    if alpha < 0:
        return f"background: rgba(180, 35, 24, {0.08 + 0.28 * intensite:.3f});"
    return "background: rgba(100, 116, 139, 0.08);"


def html_grille_sensibilite(
    matrice: MatriceSensibilite,
    libelle_titre: str,
    cle: str,
) -> str:
    """Tableau HTML de l'alpha pour une grille Rf × prime, avec échelle de couleurs."""
    valeurs = matrice.alpha(cle)
    entetes = "".join(
        f"<th>prime {formater_pourcentage(prime)}</th>" for prime in matrice.axe_prime
    )
    lignes: list[str] = []
    for rf, ligne in zip(matrice.axe_rf, valeurs):
        cellules = "".join(
            f'<td style="{_couleur_cellule(alpha)}">{html.escape(formater_points(alpha))}</td>'
            for alpha in ligne
        )
        lignes.append(f"<tr><th>Rf {formater_pourcentage(rf)}</th>{cellules}</tr>")
    return (
        '<div class="panneau-info grille-sensibilite">'
        f"<strong>{html.escape(libelle_titre)} — alpha (points)</strong>"
        '<div class="defilement-tableau"><table class="grille-table">'
        f"<thead><tr><th>Rf \\ prime</th>{entetes}</tr></thead>"
        f"<tbody>{''.join(lignes)}</tbody></table></div>"
        "</div>"
    )


def html_resultats_monte_carlo(mc: ResultatMonteCarlo, resultat: CAPMResult) -> str:
    """Tableau synthétique des résultats du rééchantillonnage déterministe."""
    lignes = (
        ("Graine / tirages", f"{mc.graine} · {mc.tirages:,} tirages".replace(",", " ")),
        (
            "Alpha moyen A (théorique " + formater_points(resultat.titre_a.alpha) + ")",
            formater_points(mc.moyenne_alpha_a),
        ),
        (
            "Alpha moyen B (théorique " + formater_points(resultat.titre_b.alpha) + ")",
            formater_points(mc.moyenne_alpha_b),
        ),
        ("Écart-type alpha A / B", f"{formater_points(mc.ecart_type_alpha_a)} / {formater_points(mc.ecart_type_alpha_b)}"),
        ("Q05 – Q95 alpha A", f"{formater_points(mc.q05_alpha_a)} … {formater_points(mc.q95_alpha_a)}"),
        ("Q05 – Q95 alpha B", f"{formater_points(mc.q05_alpha_b)} … {formater_points(mc.q95_alpha_b)}"),
        (
            "Part « sous-évalué » A / B",
            f"{formater_pourcentage(mc.part_sous_evalue_a)} / {formater_pourcentage(mc.part_sous_evalue_b)}",
        ),
        (
            "Part « surévalué » A / B",
            f"{formater_pourcentage(mc.part_sur_evalue_a)} / {formater_pourcentage(mc.part_sur_evalue_b)}",
        ),
        (
            "Part « proche de l'équilibre » A / B",
            f"{formater_pourcentage(mc.part_equilibre_a)} / {formater_pourcentage(mc.part_equilibre_b)}",
        ),
    )
    corps = "".join(
        f"<tr><th>{html.escape(libelle)}</th><td>{html.escape(valeur)}</td></tr>"
        for libelle, valeur in lignes
    )
    return (
        '<div class="panneau-info"><table class="grille-table">'
        f"<tbody>{corps}</tbody></table></div>"
    )


def html_journal_tracabilite(
    resultat: CAPMResult,
    parametres: ParametresSensibilite,
    mc: ResultatMonteCarlo,
    metadonnees: MetadonneesExport,
) -> str:
    """Journal de traçabilité complet : hypothèses, paramètres, sources et limites."""
    a, b = resultat.titre_a, resultat.titre_b
    entrees: list[tuple[str, str]] = [
        ("Horodatage de l'analyse", formater_horodatage(datetime.now().astimezone())),
        ("Version / empreinte SHA-256", f"{VERSION_APPLICATION} · {empreinte_hypotheses(resultat)}"),
        ("Source des hypothèses", metadonnees.source),
        ("Date d'extraction", metadonnees.date_extraction or "Sans objet — scénarios saisis ou fictifs"),
        ("Empreinte du fichier", metadonnees.empreinte_fichier or "Sans objet — aucun fichier importé"),
        ("Devise", metadonnees.devise or "Sans objet — rendements en pourcentage"),
        ("Retraitements", "; ".join(metadonnees.retraitements) or "Aucun"),
        ("Rf / ΣP", f"{formater_pourcentage(resultat.rf)} · {formater_probabilite(resultat.somme_probabilites)}"),
        ("Marché", f"E(R_M) = {formater_pourcentage(resultat.marche.rendement_attendu)} ; σ_M = {formater_pourcentage(resultat.marche.ecart_type)} ; prime = {formater_points(resultat.marche.prime_marche)}"),
        ("Titre A", f"β = {formater_beta(a.beta)} ; E(R) = {formater_pourcentage(a.rendement_attendu)} ; requis = {formater_pourcentage(a.rendement_requis)} ; α = {formater_points(a.alpha)} ; Sharpe = {formater_sharpe(a.sharpe)} ; {a.diagnostic.libelle}"),
        ("Titre B", f"β = {formater_beta(b.beta)} ; E(R) = {formater_pourcentage(b.rendement_attendu)} ; requis = {formater_pourcentage(b.rendement_requis)} ; α = {formater_points(b.alpha)} ; Sharpe = {formater_sharpe(b.sharpe)} ; {b.diagnostic.libelle}"),
        ("Grille de sensibilité", f"Rf [{formater_pourcentage(parametres.rf_min)} ; {formater_pourcentage(parametres.rf_max)}] pas {formater_pourcentage(parametres.rf_pas)} ; prime [{formater_pourcentage(parametres.prime_min)} ; {formater_pourcentage(parametres.prime_max)}] pas {formater_pourcentage(parametres.prime_pas)}"),
        ("Monte Carlo", f"{mc.tirages} tirages, graine {mc.graine} ; α moyen A = {formater_points(mc.moyenne_alpha_a)}, B = {formater_points(mc.moyenne_alpha_b)}"),
        ("Probabilités", "Probabilités subjectives P, non estimées statistiquement : aucune renormalisation automatique, aucun intervalle de confiance, pas de test de significativité."),
        ("Liquidité", "Non évaluée : aucune donnée de volume ni de séances sans échange n'est utilisée."),
        ("Nature de l'outil", "Outil pédagogique — pas un conseil en investissement. Aucune conformité ni approbation de l'AMMC n'est revendiquée ; pour toute information réglementaire, consultez ammc.ma."),
    ]
    corps = "".join(
        f"<tr><th>{html.escape(libelle)}</th><td>{html.escape(texte)}</td></tr>"
        for libelle, texte in entrees
    )
    return (
        '<div class="panneau-info journal-trace">'
        "<strong>Journal de traçabilité et avertissements</strong>"
        f'<div class="defilement-tableau"><table class="grille-table"><tbody>{corps}</tbody></table></div>'
        "</div>"
    )


# ---------------------------------------------------------------------------
# Rendu Streamlit
# ---------------------------------------------------------------------------


def _callback_grille_defaut() -> None:
    st.session_state[CLE_REVISION_GRILLE] = (
        int(st.session_state.get(CLE_REVISION_GRILLE, 0)) + 1
    )


def rendre_onglet_analyse(ctx: ContexteSimulation) -> None:
    """Affiche la sensibilité Rf × prime, Monte Carlo et le journal de traçabilité."""
    st.html(
        html_section_titre(
            "Étape 2bis · Analyse",
            "Analyse & Transparence",
            "Sensibilité locale de l'alpha aux hypothèses Rf et prime de marché, "
            "rééchantillonnage Monte Carlo déterministe à graine fixe et journal "
            "complet des hypothèses, sources et limites.",
        )
    )

    if ctx.resultat is None:
        st.html(
            html_panneau_erreurs(
                ctx.erreurs, titre="Analyse indisponible — le calcul est bloqué"
            )
        )
        st.html(
            '<div class="panneau-info">Corrigez les contrôles dans l\'onglet '
            "« Scénarios A vs B » : la sensibilité, la simulation et le journal "
            "seront recalculés dès que le marché et les titres sont valides.</div>"
        )
        return

    resultat = ctx.resultat
    unite = ctx.unite
    revision = int(st.session_state.get(CLE_REVISION_GRILLE, 0))
    defaut = parametres_vers_affichage(
        parametres_sensibilite_par_defaut(resultat), unite
    )
    format_nombre = "%.2f" if unite == "pct" else "%.4f"
    pas = 0.1 if unite == "pct" else 0.001
    suffixe = "(%)" if unite == "pct" else "(déc.)"

    st.markdown("#### Sensibilité locale : Rf × prime de marché")
    st.caption(
        "Bêtas et rendements attendus maintenus fixes : Requis_i = Rf + β_i × prime, "
        "α_i = E(R_i) − Requis_i. Borne maximale : "
        f"{NOMBRE_POINTS_MAX_SENSIBILITE} valeurs par axe."
    )
    g1, g2, g3 = st.columns(3)
    with g1:
        rf_min = st.number_input(
            f"Rf minimum {suffixe}", value=defaut["rf_min"], step=pas,
            format=format_nombre, key=f"ana_rf_min_{revision}_{unite}",
        )
        rf_pas = st.number_input(
            f"Pas Rf {suffixe}", value=defaut["rf_pas"], step=pas,
            format=format_nombre, min_value=pas, key=f"ana_rf_pas_{revision}_{unite}",
        )
    with g2:
        rf_max = st.number_input(
            f"Rf maximum {suffixe}", value=defaut["rf_max"], step=pas,
            format=format_nombre, key=f"ana_rf_max_{revision}_{unite}",
        )
        prime_min = st.number_input(
            f"Prime minimum {suffixe}", value=defaut["prime_min"], step=pas,
            format=format_nombre, key=f"ana_prime_min_{revision}_{unite}",
        )
    with g3:
        prime_max = st.number_input(
            f"Prime maximum {suffixe}", value=defaut["prime_max"], step=pas,
            format=format_nombre, key=f"ana_prime_max_{revision}_{unite}",
        )
        prime_pas = st.number_input(
            f"Pas prime {suffixe}", value=defaut["prime_pas"], step=pas,
            format=format_nombre, min_value=pas, key=f"ana_prime_pas_{revision}_{unite}",
        )
    st.button(
        "Grille par défaut",
        key="ana_defaut",
        width="stretch",
        on_click=_callback_grille_defaut,
        help="Recentre la grille sur Rf et la prime du résultat courant.",
    )
    try:
        parametres = parametres_depuis_affichage(
            {
                "rf_min": rf_min, "rf_max": rf_max, "rf_pas": rf_pas,
                "prime_min": prime_min, "prime_max": prime_max, "prime_pas": prime_pas,
            },
            unite,
        )
        matrice = calculer_sensibilite(resultat, parametres)
    except ErreurValidationCAPM as exc:
        st.html(html_panneau_erreurs(exc.messages, titre="Grille de sensibilité invalide"))
        parametres = parametres_sensibilite_par_defaut(resultat)
        matrice = calculer_sensibilite(resultat, parametres)

    st.html(html_grille_sensibilite(matrice, "Titre A", "A"))
    st.html(html_grille_sensibilite(matrice, "Titre B", "B"))

    st.markdown("#### Monte Carlo déterministe (10 000 tirages, graine fixe)")
    st.caption(
        "Rééchantillonnage des scénarios selon les probabilités P : la moyenne des "
        "alphas simulés retrouve l'alpha théorique, tandis que la dispersion illustre "
        "la variabilité d'échantillonnage. Ce n'est pas un intervalle de confiance "
        "ni une prévision : tout dépend des hypothèses saisies."
    )
    graine = st.number_input(
        "Graine du générateur",
        min_value=0,
        max_value=2**31 - 1,
        value=GRAINE_DEFAUT,
        step=1,
        key="ana_graine",
        help="Graine fixe : les mêmes hypothèses donnent toujours les mêmes chiffres.",
    )
    mc = simuler_monte_carlo(resultat, graine=int(graine), tirages=NOMBRE_TIRAGES)
    st.html(html_resultats_monte_carlo(mc, resultat))

    st.markdown("#### Journal de traçabilité")
    metadonnees = metadonnees_courantes(resultat)
    st.html(html_journal_tracabilite(resultat, parametres, mc, metadonnees))


def metadonnees_courantes(resultat: CAPMResult) -> MetadonneesExport:
    """Métadonnées d'import associées aux scénarios courants, sinon métadonnées par défaut."""
    from app.vues.import_marches import CLE_METADONNEES_IMPORT, CLE_SCENARIOS_IMPORT

    etat = st.session_state
    importees = etat.get(CLE_SCENARIOS_IMPORT)
    metadonnees = etat.get(CLE_METADONNEES_IMPORT)
    if (
        importees is not None
        and isinstance(metadonnees, MetadonneesExport)
        and tuple(importees) == tuple(etat.get("scenarios", ()))
    ):
        return metadonnees
    return metadonnees_scenarios(resultat)
