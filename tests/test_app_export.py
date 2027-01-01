"""Tests d'intégration de l'onglet « Import/Export » (AppTest, sans navigateur)."""

from __future__ import annotations

import html
import re
from dataclasses import replace
from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path

import pytest
from docx import Document
from openpyxl import load_workbook
from pypdf import PdfReader
from streamlit.testing.v1 import AppTest

from app.vues.export import CLE_CACHE_EXPORTS
from app.state import scenarios_reference
from core import (
    RF_REFERENCE,
    VERSION_APPLICATION,
    Scenario,
    calculer_capm,
    formater_beta,
    formater_points,
    formater_pourcentage,
    formater_sharpe,
    normaliser_scenarios,
)
from io_handlers.commun import (
    SOURCE_CAS_REFERENCE,
    SOURCE_SCENARIOS_MANNUELS,
    empreinte_hypotheses,
    formater_horodatage,
)

CHEMIN_APP = Path(__file__).resolve().parents[1] / "app" / "streamlit_app.py"
DELAI_MAX = 60


# ---------------------------------------------------------------------------
# Aides
# ---------------------------------------------------------------------------


def _lancer() -> AppTest:
    at = AppTest.from_file(str(CHEMIN_APP), default_timeout=DELAI_MAX)
    at.run()
    assert at.exception == []
    return at


def _rf(at: AppTest):
    """Champ « Taux sans risque Rf » de la barre latérale."""
    return next(champ for champ in at.number_input if champ.label == "Taux sans risque Rf")


def _html(at: AppTest) -> list[str]:
    return [
        html.unescape(getattr(h, "body", ""))
        for h in at.get("html")
        if "<style>" not in getattr(h, "body", "")
    ]


def _html_contenant(at: AppTest, marqueur: str) -> list[str]:
    return [corps for corps in _html(at) if marqueur in corps]


def _boutons_telechargement(at: AppTest):
    return at.get("download_button")


def _lot_exports(at: AppTest):
    try:
        return at.session_state[CLE_CACHE_EXPORTS]
    except (KeyError, AttributeError):
        return None


def _decaler_revision(at: AppTest) -> None:
    at.session_state["revision"] = int(at.session_state["revision"]) + 1


def _injecter_scenarios(at: AppTest, scenarios: tuple[Scenario, ...]) -> None:
    at.session_state["scenarios"] = scenarios
    _decaler_revision(at)


def _avec_p(probabilites: list[float]) -> tuple[Scenario, ...]:
    return tuple(
        replace(scenario, probabilite=p)
        for scenario, p in zip(scenarios_reference(), probabilites)
    )


def _normaliser(texte: str) -> str:
    return re.sub(
        r"\s+", " ", texte.replace("\xa0", " ").replace("\u202f", " ")
    ).strip()


def _texte_complet_word(doc) -> str:
    morceaux = [p.text for p in doc.paragraphs]
    for tableau in doc.tables:
        for ligne in tableau.rows:
            morceaux.extend(cellule.text for cellule in ligne.cells)
    for section in doc.sections:
        morceaux.extend(p.text for p in section.header.paragraphs)
        morceaux.extend(p.text for p in section.footer.paragraphs)
    return _normaliser("\n".join(morceaux))


def _texte_complet_pdf(data: bytes) -> str:
    lecteur = PdfReader(BytesIO(data))
    return _normaliser("\n".join(page.extract_text() or "" for page in lecteur.pages))


def _texte_complet_excel(data: bytes) -> str:
    wb = load_workbook(BytesIO(data), data_only=False)
    morceaux: list[str] = []
    for ws in wb.worksheets:
        for ligne in ws.iter_rows():
            for cellule in ligne:
                if cellule.value is not None:
                    morceaux.append(str(cellule.value))
    return _normaliser("\n".join(morceaux))


def _signature_zip_valide(data: bytes) -> bool:
    return isinstance(data, bytes) and data[:4] == b"PK\x03\x04"


def _signature_pdf_valide(data: bytes) -> bool:
    return isinstance(data, bytes) and data.startswith(b"%PDF-1.")


# ---------------------------------------------------------------------------
# Rendu de l'onglet
# ---------------------------------------------------------------------------


def test_onglet_export_presente_trois_formats_et_tracabilite() -> None:
    at = _lancer()

    assert [onglet.label for onglet in at.tabs] == [
        "Scénarios A vs B",
        "Import marchés",
        "Graphiques & SML",
        "Analyse & Transparence",
        "Import/Export",
    ]
    boutons = _boutons_telechargement(at)
    assert len(boutons) == 3
    assert [bouton.label for bouton in boutons] == [
        "Télécharger Excel (.xlsx)",
        "Télécharger Word (.docx)",
        "Télécharger PDF (.pdf)",
    ]
    # Les boutons sont actifs, de type téléchargement, avec une aide et une extension cohérente.
    for bouton in boutons:
        assert bouton.proto.disabled is False
        assert bouton.proto.url.startswith("/mock/media/")
        assert len(bouton.proto.help) > 20
    assert boutons[0].proto.type == "primary"
    assert [bouton.proto.type for bouton in boutons[1:]] == ["secondary", "secondary"]
    assert [bouton.proto.url.rsplit(".", 1)[-1] for bouton in boutons] == [
        "xlsx",
        "docx",
        "pdf",
    ]
    assert boutons[0].proto.id.endswith("telecharger_excel")
    assert boutons[1].proto.id.endswith("telecharger_word")
    assert boutons[2].proto.id.endswith("telecharger_pdf")

    # Titre de section et bandeau de traçabilité.
    assert len(_html_contenant(at, "Étape 3 · Diffusion")) == 1
    assert len(_html_contenant(at, ">Import / Export<")) == 1
    lot = _lot_exports(at)
    assert lot is not None
    bandeaux = _html_contenant(at, "bandeau-export")
    assert len(bandeaux) == 1
    bandeau = bandeaux[0]
    assert f"Version {VERSION_APPLICATION}" in bandeau
    assert SOURCE_CAS_REFERENCE in bandeau
    assert "Exports générés le " + formater_horodatage(lot["horodatage"]) in bandeau
    assert "Empreinte SHA-256 des hypothèses" in bandeau
    assert lot["empreinte"][:16] in bandeau
    assert lot["empreinte"][-8:] in bandeau
    assert f'title="{lot["empreinte"]}"' in bandeau

    # Trois cartes de format, chacune avec son badge et ses engagements.
    cartes = _html_contenant(at, "contenu-export")
    assert len(cartes) == 3
    carte_xlsx = _html_contenant(at, "export-badge-xlsx")[0]
    carte_docx = _html_contenant(at, "export-badge-docx")[0]
    carte_pdf = _html_contenant(at, "export-badge-pdf")[0]
    for fragment in (
        "Excel — classeur à formules actives",
        "Hypotheses_A_B, Resultats_CAPM, Sensibilite, Audit",
        "Formules SUMPRODUCT, SQRT et IF opérationnelles",
        "Grille de sensibilité Rf × prime et échelle de couleurs",
        "Empreinte SHA-256, paramètres et limites dans l'audit",
    ):
        assert fragment in carte_xlsx, fragment
    for fragment in (
        "Word — rapport modifiable",
        "sans aucune protection",
        "Aucune protection : texte, tableaux et images modifiables",
        "SML et barres attendu vs requis intégrées en images",
        "Limites, mentions réglementaires et traçabilité",
    ):
        assert fragment in carte_docx, fragment
    for fragment in (
        "PDF — rapport exécutif",
        "Rapport A4 prêt à diffuser",
        "KPIs A et B, synthèse déterministe et tableaux chiffrés",
        "Graphiques SML et attendu vs requis intégrés",
        "Limites, mention non-conseil et ammc.ma sur chaque page",
        "Sources, version et empreinte SHA-256 en fin de rapport",
    ):
        assert fragment in carte_pdf, fragment
    assert len(cartes) == 3
    assert len(_html_contenant(at, "export-rappel")) == 1

    # Rappel des chiffres et des mentions, sans revendication de conformité.
    rappel = _html_contenant(at, "export-rappel")[0]
    for fragment in (
        "Mêmes chiffres à l'écran et dans les fichiers.",
        formater_points(-0.01),
        "(surévalué)",
        formater_points(0.05 / 3),
        "(sous-évalué)",
        "Rf, E(R_M), prime, σ_M",
        "outil pédagogique — pas un conseil en investissement",
        "Aucune conformité ni approbation de l'AMMC n'est revendiquée",
        "ammc.ma",
    ):
        assert fragment in rappel, fragment
    assert "conforme" not in rappel.lower()
    assert "approuv" not in rappel.lower()
    for interdit in ("article", "circulaire", "visa"):
        assert interdit not in rappel.lower()

    # Les autres onglets et fonctionnalités restent intacts.
    assert len(at.get("plotly_chart")) == 2
    assert [bouton.label for bouton in at.button][:2] == [
        "Normaliser les probabilités",
        "Recharger le cas de référence",
    ]
    assert at.exception == []


# ---------------------------------------------------------------------------
# Cache par résultat, horodatage et indépendance de l'unité d'affichage
# ---------------------------------------------------------------------------


def test_cache_par_resultat_horodatage_et_independance_unite() -> None:
    at = _lancer()
    lot_initial = _lot_exports(at)
    assert lot_initial is not None
    for cle in (
        "version",
        "empreinte",
        "horodatage",
        "metadonnees",
        "excel",
        "word",
        "pdf",
    ):
        assert cle in lot_initial, cle
    assert lot_initial["version"] == VERSION_APPLICATION
    assert lot_initial["metadonnees"].source == SOURCE_CAS_REFERENCE
    resultat_reference = calculer_capm(scenarios_reference(), RF_REFERENCE)
    assert lot_initial["empreinte"] == empreinte_hypotheses(resultat_reference)
    assert isinstance(lot_initial["horodatage"], datetime)
    assert lot_initial["horodatage"].tzinfo is not None
    assert abs(
        (datetime.now(timezone.utc) - lot_initial["horodatage"]).total_seconds()
    ) < 30
    assert _signature_zip_valide(lot_initial["excel"])
    assert _signature_zip_valide(lot_initial["word"])
    assert _signature_pdf_valide(lot_initial["pdf"])
    assert len(lot_initial["excel"]) > 10_000
    assert len(lot_initial["word"]) > 50_000
    assert len(lot_initial["pdf"]) > 100_000

    horodatage_initial = lot_initial["horodatage"]
    octets_initiaux = {
        cle: lot_initial[cle] for cle in ("excel", "word", "pdf")
    }

    # Un simple rerun réutilise le lot en cache : même horodatage, mêmes octets.
    at.run()
    assert at.exception == []
    lot_apres_rerun = _lot_exports(at)
    assert lot_apres_rerun is not None
    assert lot_apres_rerun["horodatage"] == horodatage_initial
    for cle, valeur in octets_initiaux.items():
        assert lot_apres_rerun[cle] == valeur
    assert len(_boutons_telechargement(at)) == 3

    # Changer l'unité d'affichage ne change pas les hypothèses : le cache reste valable.
    at.radio[0].set_value("dec").run()
    assert at.exception == []
    assert _rf(at).value == pytest.approx(0.05)
    lot_apres_unite = _lot_exports(at)
    assert lot_apres_unite["horodatage"] == horodatage_initial
    assert lot_apres_unite["empreinte"] == lot_initial["empreinte"]
    for cle, valeur in octets_initiaux.items():
        assert lot_apres_unite[cle] == valeur
    assert len(_boutons_telechargement(at)) == 3

    # Modifier Rf change le résultat : nouveau lot, nouvel horodatage, nouveaux fichiers.
    _rf(at).set_value(0.04).run()
    assert at.exception == []
    lot_apres_rf = _lot_exports(at)
    assert lot_apres_rf is not None
    resultat_rf_4 = calculer_capm(scenarios_reference(), 0.04)
    assert lot_apres_rf["empreinte"] == empreinte_hypotheses(resultat_rf_4)
    assert lot_apres_rf["empreinte"] != lot_initial["empreinte"]
    assert lot_apres_rf["horodatage"] != horodatage_initial
    assert lot_apres_rf["metadonnees"].source == SOURCE_SCENARIOS_MANNUELS
    for cle, valeur in octets_initiaux.items():
        assert lot_apres_rf[cle] != valeur, cle
    assert _signature_zip_valide(lot_apres_rf["excel"])
    assert _signature_zip_valide(lot_apres_rf["word"])
    assert _signature_pdf_valide(lot_apres_rf["pdf"])
    assert len(_boutons_telechargement(at)) == 3

    # Le bandeau de traçabilité reflète la nouvelle source et le nouvel horodatage.
    bandeau = _html_contenant(at, "bandeau-export")[0]
    assert SOURCE_SCENARIOS_MANNUELS in bandeau
    assert SOURCE_CAS_REFERENCE not in bandeau
    assert formater_horodatage(lot_apres_rf["horodatage"]) in bandeau

    # Les nouveaux exports portent bien les chiffres de Rf = 4 % (Requis A = 13,60 %).
    texte_pdf = _texte_complet_pdf(lot_apres_rf["pdf"])
    for fragment in (
        "4,00 %",
        "13,60 %",
        "6,80 %",
        "−1,60 pt",
        "+2,20 pt",
        "0,430",
        "0,922",
    ):
        assert fragment in texte_pdf, fragment
    texte_word = _texte_complet_word(Document(BytesIO(lot_apres_rf["word"])))
    for fragment in ("4,00 %", "13,60 %", "6,80 %", "−1,60 pt", "+2,20 pt"):
        assert fragment in texte_word, fragment
    texte_excel = _texte_complet_excel(lot_apres_rf["excel"])
    for fragment in ("4,00 %", "13,60 %", "6,80 %", "−1,60 pt", "+2,20 pt"):
        assert fragment in texte_excel, fragment


# ---------------------------------------------------------------------------
# Calcul bloqué : boutons masqués, cache invalidé, régénération après correction
# ---------------------------------------------------------------------------


def test_calcul_bloque_masque_et_invalide_le_cache_puis_normalisation() -> None:
    at = _lancer()
    lot_initial = _lot_exports(at)
    assert lot_initial is not None
    assert len(_boutons_telechargement(at)) == 3

    _injecter_scenarios(at, _avec_p([0.20, 0.30, 0.30]))
    at.run()
    assert at.exception == []

    # Exports indisponibles : aucun bouton, aucune carte, cache supprimé.
    assert len(_boutons_telechargement(at)) == 0
    assert _lot_exports(at) is None
    assert _html_contenant(at, "contenu-export") == []
    assert _html_contenant(at, "export-rappel") == []
    assert _html_contenant(at, "bandeau-export") == []
    panneaux = _html_contenant(
        at, "Exports indisponibles — le calcul est bloqué"
    )
    assert len(panneaux) == 1
    assert "panneau-erreur" in panneaux[0]
    assert "La somme des probabilités vaut 0.800000" in panneaux[0]
    assert "Corrigez les contrôles dans l'onglet" in " ".join(_html(at))
    # Le titre de l'onglet et le reste de l'application restent en place.
    assert [onglet.label for onglet in at.tabs][-1] == "Import/Export"
    assert len(at.get("plotly_chart")) == 0
    assert all("Télécharger Excel" not in corps for corps in _html(at))
    assert all("Télécharger Word" not in corps for corps in _html(at))
    assert all("Télécharger PDF" not in corps for corps in _html(at))

    # Normalisation : le calcul redevient valide et les exports sont régénérés.
    at.button[0].click().run()
    assert at.exception == []
    lot_apres = _lot_exports(at)
    assert lot_apres is not None
    assert len(_boutons_telechargement(at)) == 3
    assert _html_contenant(at, "Exports indisponibles") == []
    assert _html_contenant(at, "panneau-erreur") == []
    assert len(_html_contenant(at, "contenu-export")) == 3
    assert len(at.get("plotly_chart")) == 2

    # Les scénarios normalisés ne sont plus le cas de référence : source manuelle.
    resultat_normalise = calculer_capm(
        normaliser_scenarios(_avec_p([0.20, 0.30, 0.30])), RF_REFERENCE
    )
    assert lot_apres["empreinte"] == empreinte_hypotheses(resultat_normalise)
    assert lot_apres["empreinte"] != lot_initial["empreinte"]
    assert lot_apres["metadonnees"].source == SOURCE_SCENARIOS_MANNUELS
    assert _signature_zip_valide(lot_apres["excel"])
    assert _signature_zip_valide(lot_apres["word"])
    assert _signature_pdf_valide(lot_apres["pdf"])
    bandeau = _html_contenant(at, "bandeau-export")[0]
    assert SOURCE_SCENARIOS_MANNUELS in bandeau
    assert SOURCE_CAS_REFERENCE not in bandeau


def test_exports_indisponibles_si_variance_marche_nulle() -> None:
    at = _lancer()
    assert _lot_exports(at) is not None
    scenarios = tuple(replace(s, r_marche=0.10) for s in scenarios_reference())
    _injecter_scenarios(at, scenarios)
    at.run()
    assert at.exception == []

    assert len(_boutons_telechargement(at)) == 0
    assert _lot_exports(at) is None
    assert _html_contenant(at, "contenu-export") == []
    assert _html_contenant(at, "bandeau-export") == []
    panneaux = _html_contenant(
        at, "Exports indisponibles — le calcul est bloqué"
    )
    assert len(panneaux) == 1
    assert "Variance du marché nulle ou négligeable" in panneaux[0]
    assert "panneau-erreur" in panneaux[0]
    # L'onglet reste présent avec son titre, mais sans aucun export.
    assert [onglet.label for onglet in at.tabs] == [
        "Scénarios A vs B",
        "Import marchés",
        "Graphiques & SML",
        "Analyse & Transparence",
        "Import/Export",
    ]
    assert len(_html_contenant(at, "Étape 3 · Diffusion")) == 1


def test_exports_indisponibles_si_rf_manquant() -> None:
    at = _lancer()
    at.session_state["rf"] = None
    _decaler_revision(at)
    at.run()
    assert at.exception == []
    assert len(_boutons_telechargement(at)) == 0
    assert _lot_exports(at) is None
    panneaux = _html_contenant(
        at, "Exports indisponibles — le calcul est bloqué"
    )
    assert len(panneaux) == 1
    assert "Rf" in panneaux[0] and "manquante" in panneaux[0]


# ---------------------------------------------------------------------------
# Cohérence écran ↔ exports et métadonnées partagées
# ---------------------------------------------------------------------------


def test_exports_memes_chiffres_et_meme_horodatage_que_l_ecran() -> None:
    at = _lancer()
    lot = _lot_exports(at)
    assert lot is not None

    # Chiffres affichés dans les cartes de l'onglet Scénarios.
    cartes = [
        corps for corps in _html(at) if 'class="carte carte-a"' in corps or 'class="carte carte-b"' in corps
    ]
    assert len(cartes) == 2
    carte_a = next(c for c in cartes if 'class="carte carte-a"' in c)
    carte_b = next(c for c in cartes if 'class="carte carte-b"' in c)
    jetons_a = (
        formater_pourcentage(0.12),
        formater_pourcentage(0.1859032),
        formater_beta(1.6),
        formater_pourcentage(0.13),
        formater_points(-0.01),
        formater_sharpe(0.3765400475479433),
    )
    jetons_b = (
        formater_pourcentage(0.09),
        formater_pourcentage(0.0542218),
        formater_beta(7 / 15),
        formater_pourcentage(7.333333333333333 / 100),
        formater_points(0.05 / 3),
        formater_sharpe(0.7377111135633174),
    )
    for jeton in jetons_a:
        assert jeton in carte_a, jeton
    for jeton in jetons_b:
        assert jeton in carte_b, jeton

    horodatage_iso = formater_horodatage(lot["horodatage"])
    empreinte = lot["empreinte"]
    jetons_normalises = [_normaliser(j) for j in (*jetons_a, *jetons_b)]

    # --- Excel : formules actives et audit identique à l'écran. ---
    wb = load_workbook(BytesIO(lot["excel"]), data_only=False)
    assert wb.sheetnames == [
        "Hypotheses_A_B",
        "Resultats_CAPM",
        "Sensibilite",
        "Audit",
    ]
    assert wb.calculation.fullCalcOnLoad is True
    assert wb["Hypotheses_A_B"]["B5"].value == pytest.approx(0.05)
    assert wb["Resultats_CAPM"]["B20"].value == "=B19/$B$8"
    assert wb["Audit"]["B6"].value == horodatage_iso
    assert wb["Audit"]["B9"].value == empreinte
    texte_excel = _texte_complet_excel(lot["excel"])
    for jeton in jetons_normalises:
        assert jeton in texte_excel, jeton
    assert horodatage_iso in texte_excel
    assert empreinte in texte_excel
    assert VERSION_APPLICATION in texte_excel

    # --- Word : rapport modifiable, tableaux et images. ---
    doc = Document(BytesIO(lot["word"]))
    assert len(doc.tables) == 7
    assert len(doc.inline_shapes) == 2
    assert horodatage_iso in doc.paragraphs[2].text
    texte_word = _texte_complet_word(doc)
    for jeton in jetons_normalises:
        assert jeton in texte_word, jeton
    assert horodatage_iso in texte_word
    assert empreinte in texte_word
    assert VERSION_APPLICATION in texte_word
    tableaux_tracabilite = [
        t
        for t in doc.tables
        if t.rows and t.rows[0].cells[0].text == "Élément de traçabilité"
    ]
    assert len(tableaux_tracabilite) == 1
    valeurs = {
        ligne.cells[0].text: ligne.cells[1].text
        for ligne in tableaux_tracabilite[0].rows[1:]
    }
    assert valeurs["Date de génération (ISO 8601)"] == horodatage_iso
    assert valeurs["Empreinte SHA-256 des hypothèses"] == empreinte
    assert valeurs["Version de l'application"] == VERSION_APPLICATION
    assert valeurs["Source des données"] == SOURCE_CAS_REFERENCE

    # --- PDF : rapport exécutif, texte et graphiques. ---
    lecteur = PdfReader(BytesIO(lot["pdf"]))
    assert lecteur.metadata["/Author"] == "Application MEDAF/CAPM"
    assert lecteur.metadata["/Creator"] == f"Application MEDAF/CAPM {VERSION_APPLICATION}"
    assert 3 <= len(lecteur.pages) <= 6
    assert sum(len(page.images) for page in lecteur.pages) == 2
    texte_pdf = _texte_complet_pdf(lot["pdf"])
    for jeton in jetons_normalises:
        assert jeton in texte_pdf, jeton
    assert horodatage_iso in texte_pdf
    assert empreinte in texte_pdf
    assert VERSION_APPLICATION in texte_pdf
    assert SOURCE_CAS_REFERENCE in texte_pdf
    assert "pas un conseil en investissement" in texte_pdf
    assert "ammc.ma" in texte_pdf

    # Les trois exports partagent le même horodatage et la même empreinte.
    for data in (lot["excel"], lot["word"], lot["pdf"]):
        assert isinstance(data, bytes) and len(data) > 10_000
    assert horodatage_iso == formater_horodatage(lot["horodatage"])
    assert lot["metadonnees"].source == SOURCE_CAS_REFERENCE
