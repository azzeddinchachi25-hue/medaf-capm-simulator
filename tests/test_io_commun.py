"""Tests des éléments partagés par les exports (traçabilité, synthèse, limites)."""

from __future__ import annotations

import re
from dataclasses import replace
from datetime import datetime, timedelta, timezone

import pytest

from core import (
    RF_REFERENCE,
    VERSION_APPLICATION,
    Scenario,
    calculer_capm,
    formater_beta,
    formater_nombre,
    formater_points,
    formater_pourcentage,
    formater_probabilite,
    formater_sharpe,
    scenarios_reference,
)
from io_handlers.commun import (
    MENTION_AMMC,
    MENTION_NON_CONSEIL,
    MENTION_REGLEMENTAIRE,
    SOURCE_CAS_REFERENCE,
    SOURCE_SCENARIOS_MANNUELS,
    MetadonneesExport,
    empreinte_hypotheses,
    formater_horodatage,
    formules_reference,
    horodatage_maintenant,
    horodatage_naif_utc,
    lignes_source,
    limites_et_avertissements,
    metadonnees_scenarios,
    nom_fichier_export,
    normaliser_horodatage,
    paragraphes_synthese,
    phrase_actif,
    phrase_comparaison,
    phrase_marche,
    resume_marche_court,
)


# ---------------------------------------------------------------------------
# Métadonnées et empreinte
# ---------------------------------------------------------------------------


def test_metadonnees_scenarios_reference(resultat_ref) -> None:
    metadonnees = metadonnees_scenarios(resultat_ref)
    assert metadonnees.source == SOURCE_CAS_REFERENCE
    assert metadonnees.date_extraction is None
    assert metadonnees.empreinte_fichier is None
    assert metadonnees.devise is None
    assert metadonnees.retraitements == ()


def test_metadonnees_scenarios_manuels(resultat_ref) -> None:
    scenarios = list(resultat_ref.scenarios)
    scenarios[0] = replace(scenarios[0], probabilite=0.35)
    scenarios[1] = replace(scenarios[1], probabilite=0.35)
    resultat = calculer_capm(scenarios, RF_REFERENCE)
    metadonnees = metadonnees_scenarios(resultat)
    assert metadonnees.source == SOURCE_SCENARIOS_MANNUELS
    assert "fictif" not in metadonnees.source.lower()


def test_metadonnees_scenarios_source_forcee(resultat_ref) -> None:
    metadonnees = metadonnees_scenarios(resultat_ref, source="  Hypothèses de comité  ")
    assert metadonnees.source == "Hypothèses de comité"


def test_metadonnees_scenarios_type_invalide() -> None:
    with pytest.raises(TypeError, match="CAPMResult"):
        metadonnees_scenarios(None)  # type: ignore[arg-type]


def test_metadonnees_export_personnalisees() -> None:
    metadonnees = MetadonneesExport(
        source="  Fichier test.csv  ",
        date_extraction="2026-01-15T10:00:00+01:00",
        empreinte_fichier="a" * 64,
        devise="MAD",
        retraitements=("Prix ajustés", "  Fréquence hebdomadaire  ", ""),
    )
    assert metadonnees.source == "Fichier test.csv"
    assert metadonnees.date_extraction == "2026-01-15T10:00:00+01:00"
    assert metadonnees.empreinte_fichier == "a" * 64
    assert metadonnees.devise == "MAD"
    assert metadonnees.retraitements == ("Prix ajustés", "Fréquence hebdomadaire")

    lignes = dict(lignes_source(metadonnees))
    assert lignes["Source des données"] == "Fichier test.csv"
    assert lignes["Date d'extraction des données"] == "2026-01-15T10:00:00+01:00"
    assert lignes["Empreinte du fichier importé (SHA-256)"] == "a" * 64
    assert lignes["Devise"] == "MAD"
    assert lignes["Retraitements"] == "Prix ajustés; Fréquence hebdomadaire"


def test_lignes_source_sans_objet(resultat_ref) -> None:
    lignes = dict(lignes_source(metadonnees_scenarios(resultat_ref)))
    assert lignes["Date d'extraction des données"] == "Sans objet — aucune donnée de marché extraite"
    assert lignes["Empreinte du fichier importé (SHA-256)"] == "Sans objet — aucun fichier importé"
    assert lignes["Devise"] == "Sans objet — rendements exprimés en pourcentage"
    assert lignes["Retraitements"] == "Aucun retraitement de données de marché"


@pytest.mark.parametrize("source", ["", "   ", None, 123])
def test_metadonnees_source_invalide(source: object) -> None:
    with pytest.raises(ValueError, match="source"):
        MetadonneesExport(source=source)  # type: ignore[arg-type]


@pytest.mark.parametrize("champ", ["date_extraction", "empreinte_fichier", "devise"])
def test_metadonnees_champs_optionnels_invalides(champ: str) -> None:
    with pytest.raises(ValueError, match=champ):
        MetadonneesExport(source="Test", **{champ: "   "})


def test_empreinte_hypotheses_stable_et_sensible(resultat_ref) -> None:
    empreinte = empreinte_hypotheses(resultat_ref)
    assert re.fullmatch(r"[0-9a-f]{64}", empreinte)
    # Même hypothèses reconstruites : même empreinte.
    resultat_bis = calculer_capm(scenarios_reference(), RF_REFERENCE)
    assert empreinte_hypotheses(resultat_bis) == empreinte

    # Rf modifié : empreinte différente.
    assert empreinte_hypotheses(calculer_capm(scenarios_reference(), 0.04)) != empreinte

    # Probabilité modifiée : empreinte différente.
    scenarios = list(scenarios_reference())
    scenarios[0] = replace(scenarios[0], probabilite=0.31)
    scenarios[1] = replace(scenarios[1], probabilite=0.39)
    assert empreinte_hypotheses(calculer_capm(scenarios, RF_REFERENCE)) != empreinte

    # Nom de scénario modifié : empreinte différente.
    scenarios = list(scenarios_reference())
    scenarios[0] = replace(scenarios[0], nom="Crise")
    assert empreinte_hypotheses(calculer_capm(scenarios, RF_REFERENCE)) != empreinte

    # Rendement modifié : empreinte différente.
    scenarios = list(scenarios_reference())
    scenarios[2] = replace(scenarios[2], r_b=0.17)
    assert empreinte_hypotheses(calculer_capm(scenarios, RF_REFERENCE)) != empreinte


def test_empreinte_hypotheses_type_invalide() -> None:
    with pytest.raises(TypeError, match="CAPMResult"):
        empreinte_hypotheses(None)  # type: ignore[arg-type]


# ---------------------------------------------------------------------------
# Horodatage et noms de fichiers
# ---------------------------------------------------------------------------


def test_horodatage_et_nom_fichier() -> None:
    instant = datetime(2026, 12, 31, 12, 0, 5, tzinfo=timezone.utc)
    assert normaliser_horodatage(instant) is instant
    assert formater_horodatage(instant) == "2026-12-31T12:00:05+00:00"
    assert nom_fichier_export(".xlsx", instant) == "MEDAF_CAPM_2026-12-31_1200.xlsx"
    assert nom_fichier_export("docx", instant) == "MEDAF_CAPM_2026-12-31_1200.docx"
    assert nom_fichier_export("PDF", instant) == "MEDAF_CAPM_2026-12-31_1200.pdf"

    # Un décalage horaire est conservé dans l'horodatage ISO et le nom de fichier.
    paris = instant.astimezone(timezone(timedelta(hours=2)))
    assert formater_horodatage(paris) == "2026-12-31T14:00:05+02:00"
    assert nom_fichier_export("xlsx", paris) == "MEDAF_CAPM_2026-12-31_1400.xlsx"


def test_horodatage_naif_converti_en_utc() -> None:
    paris = datetime(2026, 12, 31, 14, 0, tzinfo=timezone(timedelta(hours=2)))
    naif = horodatage_naif_utc(paris)
    assert naif == datetime(2026, 12, 31, 12, 0)
    assert naif.tzinfo is None


def test_normaliser_horodatage_naif_et_courant() -> None:
    naif = datetime(2026, 12, 31, 12, 0)
    normalise = normaliser_horodatage(naif)
    assert normalise.tzinfo is not None
    assert normalise.replace(tzinfo=None) == naif

    courant = horodatage_maintenant()
    assert courant.tzinfo is not None
    assert abs((datetime.now(timezone.utc) - courant).total_seconds()) < 5

    with pytest.raises(TypeError, match="datetime"):
        normaliser_horodatage("2026-12-31")  # type: ignore[arg-type]


def test_nom_fichier_extension_invalide() -> None:
    with pytest.raises(ValueError, match="extension"):
        nom_fichier_export("   ")
    assert nom_fichier_export(" XLSX ") == nom_fichier_export("xlsx")


# ---------------------------------------------------------------------------
# Formules, limites et mentions
# ---------------------------------------------------------------------------


def test_formules_reference_completes() -> None:
    formules = formules_reference()
    assert len(formules) == 8
    libelles = [libelle for libelle, _ in formules]
    expressions = " | ".join(expression for _, expression in formules)
    assert libelles == [
        "Rendement attendu",
        "Variance",
        "Covariance",
        "Bêta",
        "Rendement requis",
        "Alpha de Jensen",
        "Ratio de Sharpe",
        "Diagnostic",
    ]
    for fragment in (
        "E(R) = Σ P · R",
        "(R − E(R))²",
        "sans correction n−1",
        "Cov(R_i, R_M) = Σ P · (R_i − E(R_i)) · (R_M − E(R_M))",
        "β_i = Cov(R_i, R_M) / Var(R_M)",
        "Requis_i = Rf + β_i · (E(R_M) − Rf)",
        "α_i = E(R_i) − Requis_i",
        "non défini si σ_i = 0",
        "α > +0,10 pt",
        "α < −0,10 pt",
        "proche de l'équilibre",
    ):
        assert fragment in expressions


def test_mentions_non_conseil_et_ammc() -> None:
    assert MENTION_NON_CONSEIL == "Outil pédagogique — pas un conseil en investissement."
    assert "Aucune conformité ni approbation de l'AMMC" in MENTION_AMMC
    assert "ammc.ma" in MENTION_AMMC
    assert MENTION_REGLEMENTAIRE == f"{MENTION_NON_CONSEIL} {MENTION_AMMC}"
    # La mention ne revendique jamais une conformité ou une approbation.
    assert "conforme" not in MENTION_REGLEMENTAIRE.lower()
    assert "approuv" not in MENTION_REGLEMENTAIRE.lower()
    for interdit in ("article", "circulaire", "visa"):
        assert interdit not in MENTION_REGLEMENTAIRE.lower()


def test_limites_et_avertissements_reference(resultat_ref) -> None:
    metadonnees = metadonnees_scenarios(resultat_ref)
    limites = limites_et_avertissements(resultat_ref, metadonnees)
    libelles = [libelle for libelle, _ in limites]
    assert libelles == [
        "Nature de l'outil",
        "Portée réglementaire",
        "Source des hypothèses",
        "Données de marché",
        "Méthode de calcul",
        "Sensibilité des résultats",
        "Limites statistiques",
        "Liquidité",
        "Ratio de Sharpe",
    ]
    texte = " ".join(texte for _, texte in limites)
    assert "pas un conseil en investissement" in texte
    assert "Aucune conformité ni approbation de l'AMMC" in texte
    assert "ammc.ma" in texte
    assert "sans correction n−1" in texte
    assert "ne sont pas renormalisées automatiquement" in texte
    assert "seuil fixe de ± 0,10 pt" in texte
    assert "Non évaluable en mode Scénarios" in texte
    assert "affiché « n.d. »" in texte
    assert "sans lien avec un titre ou un marché réel" in texte
    # La source du cas de référence est rappelée avec son caractère fictif.
    source = dict(limites)["Source des hypothèses"]
    assert SOURCE_CAS_REFERENCE in source
    assert "fictif" in source
    assert "conforme" not in texte.lower()
    assert "approuv" not in texte.lower()
    for interdit in ("article", "circulaire", "visa"):
        assert interdit not in texte.lower()


def test_limites_et_avertissements_scenarios_manuels(resultat_ref) -> None:
    scenarios = list(resultat_ref.scenarios)
    scenarios[0] = replace(scenarios[0], probabilite=0.35)
    scenarios[1] = replace(scenarios[1], probabilite=0.35)
    resultat = calculer_capm(scenarios, RF_REFERENCE)
    limites = limites_et_avertissements(resultat, metadonnees_scenarios(resultat))
    source = dict(limites)["Source des hypothèses"]
    assert SOURCE_SCENARIOS_MANNUELS in source
    assert "fictif" not in source.lower()


def test_limites_types_invalides(resultat_ref) -> None:
    with pytest.raises(TypeError, match="CAPMResult"):
        limites_et_avertissements(None, metadonnees_scenarios(resultat_ref))  # type: ignore[arg-type]
    with pytest.raises(TypeError, match="MetadonneesExport"):
        limites_et_avertissements(resultat_ref, None)  # type: ignore[arg-type]


# ---------------------------------------------------------------------------
# Synthèse déterministe partagée Word / PDF
# ---------------------------------------------------------------------------


def test_phrases_et_paragraphes_de_synthese_reference(resultat_ref) -> None:
    a, b = resultat_ref.titre_a, resultat_ref.titre_b
    marche = phrase_marche(resultat_ref)
    for attendu in (
        f"Rf = {formater_pourcentage(resultat_ref.rf)}",
        f"ΣP = {formater_probabilite(resultat_ref.somme_probabilites)}",
        f"E(R_M) = {formater_pourcentage(resultat_ref.marche.rendement_attendu)}",
        f"σ_M = {formater_pourcentage(resultat_ref.marche.ecart_type)}",
        f"prime de marché = {formater_points(resultat_ref.marche.prime_marche)}",
    ):
        assert attendu in marche

    actif_a = phrase_actif(a)
    for attendu in (
        "Titre A",
        f"bêta {formater_beta(a.beta)}",
        f"rendement attendu {formater_pourcentage(a.rendement_attendu)}",
        f"rendement requis de {formater_pourcentage(a.rendement_requis)}",
        f"alpha de {formater_points(a.alpha)}",
        "surévalué (sous la droite SML)",
    ):
        assert attendu in actif_a

    actif_b = phrase_actif(b)
    for attendu in (
        "Titre B",
        f"bêta {formater_beta(b.beta)}",
        f"alpha de {formater_points(b.alpha)}",
        "sous-évalué (au-dessus de la droite SML)",
    ):
        assert attendu in actif_b

    comparaison = phrase_comparaison(resultat_ref)
    for attendu in (
        "Le titre A est plus sensible au marché que le titre B",
        f"écart de bêta A − B = {formater_beta(resultat_ref.ecart_beta, signe=True)}",
        f"L'écart d'alpha A − B ressort à {formater_points(resultat_ref.ecart_alpha)}",
        "en faveur du titre B",
        f"Le ratio de Sharpe vaut {formater_sharpe(a.sharpe)} pour A",
        f"et {formater_sharpe(b.sharpe)} pour B",
        "le titre A apparaît surévalué et le titre B sous-évalué",
    ):
        assert attendu in comparaison

    paragraphes = paragraphes_synthese(resultat_ref)
    assert len(paragraphes) == 3
    assert paragraphes[0] == marche
    assert paragraphes[1] == f"{actif_a} {actif_b}"
    assert paragraphes[2] == comparaison
    # Synthèse déterministe : deux appels donnent exactement les mêmes textes.
    assert paragraphes_synthese(calculer_capm(scenarios_reference(), RF_REFERENCE)) == paragraphes
    for interdit in ("article", "circulaire", "visa"):
        assert interdit not in " ".join(paragraphes).lower()


def test_resume_marche_court(resultat_ref) -> None:
    resume = resume_marche_court(resultat_ref)
    assert f"Rf {formater_pourcentage(resultat_ref.rf)}" in resume
    assert f"prime {formater_points(resultat_ref.marche.prime_marche)}" in resume
    assert f"σ_M {formater_pourcentage(resultat_ref.marche.ecart_type)}" in resume


def test_synthese_cas_sharpe_non_defini() -> None:
    # Titre B à rendement constant : σ_B = 0, donc ratio de Sharpe non défini (None).
    scenarios = [
        Scenario(
            nom="Unique",
            probabilite=0.30,
            r_marche=-0.05,
            r_a=-0.12,
            r_b=0.05,
        ),
        Scenario(
            nom="Central",
            probabilite=0.40,
            r_marche=0.10,
            r_a=0.12,
            r_b=0.05,
        ),
        Scenario(
            nom="Expansion",
            probabilite=0.30,
            r_marche=0.25,
            r_a=0.36,
            r_b=0.05,
        ),
    ]
    resultat = calculer_capm(scenarios, RF_REFERENCE)
    assert resultat.titre_b.ecart_type == pytest.approx(0.0)
    assert resultat.titre_b.sharpe is None
    assert resultat.ecart_sharpe is None

    paragraphes = paragraphes_synthese(resultat)
    assert "Titre B" in paragraphes[1]
    assert formater_points(resultat.titre_b.alpha) in paragraphes[1]
    assert "Le ratio de Sharpe n'est pas défini" in paragraphes[2]
    assert "écart de Sharpe n'est donc pas calculable" in paragraphes[2]
    assert "Le ratio de Sharpe vaut" not in paragraphes[2]


def test_synthese_cas_diagnostics_identiques() -> None:
    # Deux titres sous-évalués : la conclusion ne désigne pas un titre « en faveur ».
    scenarios = [
        Scenario(nom="Bas", probabilite=0.50, r_marche=-0.10, r_a=-0.05, r_b=0.00),
        Scenario(nom="Haut", probabilite=0.50, r_marche=0.30, r_a=0.55, r_b=0.20),
    ]
    resultat = calculer_capm(scenarios, 0.05)
    assert resultat.titre_a.beta == pytest.approx(1.5)
    assert resultat.titre_b.beta == pytest.approx(0.5)
    assert resultat.titre_a.diagnostic.value == "sous_evalue"
    assert resultat.titre_b.diagnostic.value == "sous_evalue"
    paragraphes = paragraphes_synthese(resultat)
    assert len(paragraphes) == 3
    assert "Les deux titres apparaissent sous-évalués" in paragraphes[2]


def test_paragraphes_synthese_type_invalide() -> None:
    with pytest.raises(TypeError, match="CAPMResult"):
        paragraphes_synthese(None)  # type: ignore[arg-type]
