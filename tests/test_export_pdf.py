"""Tests de l'export PDF exécutif : pagination, contenus, images, métadonnées."""

from __future__ import annotations

import re
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from io import BytesIO

import pytest
from pypdf import PdfReader

from core import (
    RF_REFERENCE,
    VERSION_APPLICATION,
    Scenario,
    formater_beta,
    formater_nombre,
    formater_points,
    formater_pourcentage,
    formater_probabilite,
    formater_sharpe,
    scenarios_reference,
)
from io_handlers.commun import (
    MENTION_NON_CONSEIL,
    SOURCE_CAS_REFERENCE,
    SOURCE_SCENARIOS_MANNUELS,
    MetadonneesExport,
    empreinte_hypotheses,
    formules_reference,
    lignes_source,
    limites_et_avertissements,
    metadonnees_scenarios,
    paragraphes_synthese,
)
from io_handlers.graphiques import HAUTEUR_IMAGE_BARRES, HAUTEUR_IMAGE_SML, LARGEUR_IMAGE
from io_handlers.pdf import exporter_pdf

INSTANT = datetime(2026, 12, 31, 12, 0, tzinfo=timezone.utc)
DATE_PDF_UTC = "D:20261231120000+00'00'"


def _normaliser(texte: str) -> str:
    return re.sub(r"\s+", " ", texte.replace("\xa0", " ").replace("\u202f", " ")).strip()


@pytest.fixture(scope="module")
def resultat():
    from core import calculer_capm

    return calculer_capm(scenarios_reference(), RF_REFERENCE)


@pytest.fixture(scope="module")
def contenu_pdf(resultat) -> bytes:
    return exporter_pdf(resultat, horodatage=INSTANT)


@pytest.fixture(scope="module")
def lecteur(contenu_pdf: bytes) -> PdfReader:
    return PdfReader(BytesIO(contenu_pdf))


@pytest.fixture(scope="module")
def pages_texte(lecteur: PdfReader) -> list[str]:
    return [page.extract_text() or "" for page in lecteur.pages]


@pytest.fixture(scope="module")
def texte_complet(pages_texte: list[str]) -> str:
    return _normaliser("\n".join(pages_texte))


def _bloc_tableau(lignes: list[list[str]]) -> list[str]:
    return [_normaliser(" ".join(ligne)) for ligne in lignes]


# ---------------------------------------------------------------------------
# Format, intégrité et métadonnées
# ---------------------------------------------------------------------------


def test_export_pdf_est_un_pdf_valide(contenu_pdf: bytes, lecteur: PdfReader) -> None:
    assert isinstance(contenu_pdf, bytes)
    assert contenu_pdf.startswith(b"%PDF-1.")
    assert contenu_pdf.rstrip().endswith(b"%%EOF")
    assert 100_000 < len(contenu_pdf) < 2_000_000
    assert lecteur.is_encrypted is False
    assert 3 <= len(lecteur.pages) <= 6
    # Document statique sans formulaire interactif, pièce jointe ni action à l'ouverture.
    racine = lecteur.trailer["/Root"]
    assert "/AcroForm" not in racine
    assert "/Names" not in racine
    assert "/OpenAction" not in racine
    assert list(lecteur.attachments.keys()) == []


def test_metadonnees_pdf_aligne_sur_l_horodatage(lecteur: PdfReader, resultat) -> None:
    metadonnees = lecteur.metadata
    assert metadonnees["/Author"] == "Application MEDAF/CAPM"
    assert metadonnees["/Title"] == "Analyse MEDAF / CAPM — Comparaison des titres A et B"
    assert "Rapport exécutif" in metadonnees["/Subject"]
    assert "limites et traçabilité" in metadonnees["/Subject"]
    assert metadonnees["/Creator"] == f"Application MEDAF/CAPM {VERSION_APPLICATION}"
    assert "MEDAF; CAPM; alpha de Jensen" in metadonnees["/Keywords"]
    assert "ReportLab" in metadonnees["/Producer"]
    assert metadonnees["/CreationDate"] == DATE_PDF_UTC
    assert metadonnees["/ModDate"] == DATE_PDF_UTC
    assert lecteur.is_encrypted is False


def test_metadonnees_pdf_respectent_le_fuseau_horaire(resultat) -> None:
    paris = datetime(2026, 12, 31, 14, 30, 15, tzinfo=timezone(timedelta(hours=2)))
    lecteur = PdfReader(BytesIO(exporter_pdf(resultat, horodatage=paris)))
    assert lecteur.metadata["/CreationDate"] == "D:20261231143015+02'00'"
    assert lecteur.metadata["/ModDate"] == "D:20261231143015+02'00'"
    texte = _normaliser("\n".join(page.extract_text() or "" for page in lecteur.pages))
    assert "généré le 2026-12-31T14:30:15+02:00" in texte
    assert "31/12/2026" in texte


def test_export_pdf_sans_horodatage_utilise_l_heure_courante(resultat) -> None:
    lecteur = PdfReader(BytesIO(exporter_pdf(resultat)))
    creation = lecteur.metadata["/CreationDate"]
    modification = lecteur.metadata["/ModDate"]
    assert re.fullmatch(r"D:\d{14}[+-]\d{2}'\d{2}'", creation)
    assert modification == creation
    texte = _normaliser("\n".join(page.extract_text() or "" for page in lecteur.pages))
    assert f"version {VERSION_APPLICATION}" in texte


def test_mise_en_page_a4_et_pages_non_vides(
    lecteur: PdfReader, pages_texte: list[str]
) -> None:
    for page, texte in zip(lecteur.pages, pages_texte):
        largeur = float(page.mediabox.width)
        hauteur = float(page.mediabox.height)
        assert largeur == pytest.approx(595.28, abs=0.5)
        assert hauteur == pytest.approx(841.89, abs=0.5)
        assert float(page.cropbox.width) == pytest.approx(largeur, abs=0.5)
        assert float(page.cropbox.height) == pytest.approx(hauteur, abs=0.5)
        assert page.get("/Rotate", 0) in (0, None)
        assert len(texte.strip()) > 250
    # Contenu réparti sur au moins trois pages distinctes.
    assert sum(1 for texte in pages_texte if len(texte.strip()) > 250) == len(lecteur.pages)


def test_en_tete_et_pied_de_page_sur_chaque_page(pages_texte: list[str]) -> None:
    total = len(pages_texte)
    for indice, texte in enumerate(pages_texte, start=1):
        normalise = _normaliser(texte)
        assert "MEDAF / CAPM — Comparaison des titres A et B" in normalise
        assert (
            f"Rapport exécutif · version {VERSION_APPLICATION} · 31/12/2026" in normalise
        )
        assert (
            "Outil pédagogique — pas un conseil en investissement · ammc.ma" in normalise
        )
        assert f"Page {indice} / {total}" in normalise
        # La mention non-conseil figure sur chaque page.
        assert "pas un conseil en investissement" in normalise
        assert "ammc.ma" in normalise


# ---------------------------------------------------------------------------
# Contenu de la page 1 : titre, mention, KPIs et synthèse
# ---------------------------------------------------------------------------


def test_titre_mention_et_avertissement(texte_complet: str, pages_texte: list[str]) -> None:
    page_1 = _normaliser(pages_texte[0])
    for element in (
        "Analyse MEDAF / CAPM",
        "Comparaison des titres A et B — scénarios, droite SML et alpha de Jensen",
        f"Rapport exécutif · version {VERSION_APPLICATION} · généré le "
        "2026-12-31T12:00:00+00:00",
    ):
        assert element in page_1
    assert MENTION_NON_CONSEIL.rstrip(".") in page_1
    assert "Aucune conformité ni approbation de l'AMMC n'est revendiquée" in page_1
    assert "consultez ammc.ma" in page_1
    assert "dépendent entièrement des hypothèses retenues" in page_1
    assert "ne constituent ni une recommandation ni une garantie de performance" in page_1
    assert MENTION_NON_CONSEIL.rstrip(".") in texte_complet


def test_cartes_kpi_titres_a_et_b(texte_complet: str, resultat) -> None:
    a, b = resultat.titre_a, resultat.titre_b
    attendus = (
        "TITRE A SURÉVALUÉ",
        f"α = {formater_points(a.alpha)}",
        f"E(R) {formater_pourcentage(a.rendement_attendu)} · "
        f"Requis {formater_pourcentage(a.rendement_requis)} · "
        f"β {formater_beta(a.beta)} · Sharpe {formater_sharpe(a.sharpe)}",
        "TITRE B SOUS-ÉVALUÉ",
        f"α = {formater_points(b.alpha)}",
        f"E(R) {formater_pourcentage(b.rendement_attendu)} · "
        f"Requis {formater_pourcentage(b.rendement_requis)} · "
        f"β {formater_beta(b.beta)} · Sharpe {formater_sharpe(b.sharpe)}",
    )
    for element in attendus:
        assert _normaliser(element) in texte_complet, element
    # Valeurs du cas test de référence explicitement vérifiées.
    assert "α = −1,00 pt" in texte_complet
    assert "E(R) 12,00 % · Requis 13,00 % · β 1,600 · Sharpe 0,377" in texte_complet
    assert "α = +1,67 pt" in texte_complet
    assert "E(R) 9,00 % · Requis 7,33 % · β 0,467 · Sharpe 0,738" in texte_complet


def test_sections_et_synthese_deterministe(texte_complet: str, resultat) -> None:
    for titre in (
        "1. Synthèse exécutive",
        "2. Hypothèses et méthode",
        "3. Résultats comparatifs",
        "4. Graphiques",
        "5. Limites et avertissement",
        "Sources et traçabilité",
    ):
        assert titre in texte_complet, titre
    paragraphes = paragraphes_synthese(resultat)
    for paragraphe in paragraphes:
        assert _normaliser(paragraphe) in texte_complet
    # Chiffres clés présents dans la synthèse.
    for fragment in (
        "Rf = 5,00 %",
        "E(R_M) = 10,00 %",
        "σ_M = 11,62 %",
        "prime de marché = +5,00 pt",
        "bêta 1,600",
        "alpha de −1,00 pt : surévalué",
        "alpha de +1,67 pt : sous-évalué",
        "Le ratio de Sharpe vaut 0,377 pour A et 0,738 pour B",
    ):
        assert fragment in texte_complet, fragment
    # La phrase de synthèse apparaît une seule fois (pas de duplication entre blocs).
    assert texte_complet.count(_normaliser(paragraphes[0])) == 1


# ---------------------------------------------------------------------------
# Tableaux chiffrés
# ---------------------------------------------------------------------------


def test_tableau_parametres(texte_complet: str, resultat) -> None:
    lignes = [
        ["Paramètre", "Valeur"],
        ["Taux sans risque Rf", formater_pourcentage(resultat.rf)],
        [
            "Rendement attendu du marché E(R_M)",
            formater_pourcentage(resultat.marche.rendement_attendu),
        ],
        [
            "Prime de marché E(R_M) − Rf",
            formater_points(resultat.marche.prime_marche),
        ],
        [
            "Volatilité du marché σ_M",
            formater_pourcentage(resultat.marche.ecart_type),
        ],
        [
            "Variance du marché Var(R_M)",
            f"{formater_nombre(resultat.marche.variance, 6)} (décimal²)",
        ],
        [
            "Somme des probabilités ΣP",
            f"{formater_probabilite(resultat.somme_probabilites)} "
            f"(écart {formater_nombre(resultat.somme_probabilites - 1, 4, signe=True)} ; "
            f"tolérance ± {formater_nombre(resultat.tolerance_somme_p, 4)})",
        ],
        [
            "Seuil de diagnostic alpha",
            f"± {formater_points(abs(resultat.seuil_alpha), signe=False)} "
            "(alpha > +seuil : sous-évalué ; alpha < −seuil : surévalué)",
        ],
        [
            "Méthode des moments",
            "Pondération par les probabilités P, sans correction n−1",
        ],
    ]
    for ligne in _bloc_tableau(lignes):
        assert ligne in texte_complet, ligne
    assert "Paramètres du marché" in texte_complet


def test_tableau_scenarios_et_note(texte_complet: str) -> None:
    lignes = [
        ["Scénario", "P", "R_M", "R_A", "R_B"],
        ["Récession", "0,3000", "−5,00 %", "−12,00 %", "2,00 %"],
        ["Central", "0,4000", "10,00 %", "12,00 %", "9,00 %"],
        ["Expansion", "0,3000", "25,00 %", "36,00 %", "16,00 %"],
        ["ΣP (contrôle)", "1,0000", "—", "—", "—"],
    ]
    for ligne in _bloc_tableau(lignes):
        assert ligne in texte_complet, ligne
    assert "Scénarios retenus" in texte_complet
    note = _normaliser(
        "P est une probabilité en fraction (0,30 = 30 %). Les probabilités acceptées sont "
        "utilisées telles quelles, sans renormalisation automatique ; la somme est "
        "contrôlée dans la tolérance ± 0,0010."
    )
    assert note in texte_complet


def test_tableau_formules_appliquees(texte_complet: str) -> None:
    formules = formules_reference()
    assert len(formules) == 8
    for libelle, expression in formules:
        assert f"{libelle} {_normaliser(expression)}" in texte_complet, libelle
    assert "Formules appliquées" in texte_complet
    assert "Grandeur Formule appliquée" in texte_complet


def test_tableau_resultats_comparatifs(texte_complet: str, resultat) -> None:
    a, b = resultat.titre_a, resultat.titre_b
    lignes = [
        ["Indicateur", "Titre A", "Titre B", "Écart (A − B)", "Unité"],
        [
            "Rendement attendu E(R)",
            formater_pourcentage(a.rendement_attendu),
            formater_pourcentage(b.rendement_attendu),
            formater_pourcentage(a.rendement_attendu - b.rendement_attendu, signe=True),
            "%",
        ],
        [
            "Variance Var(R)",
            formater_nombre(a.variance, 6),
            formater_nombre(b.variance, 6),
            formater_nombre(a.variance - b.variance, 6, signe=True),
            "décimal²",
        ],
        [
            "Volatilité σ(R)",
            formater_pourcentage(a.ecart_type),
            formater_pourcentage(b.ecart_type),
            formater_pourcentage(a.ecart_type - b.ecart_type, signe=True),
            "%",
        ],
        [
            "Covariance Cov(R_i, R_M)",
            formater_nombre(a.covariance_marche, 6),
            formater_nombre(b.covariance_marche, 6),
            formater_nombre(a.covariance_marche - b.covariance_marche, 6, signe=True),
            "décimal²",
        ],
        [
            "Bêta β",
            formater_beta(a.beta),
            formater_beta(b.beta),
            formater_beta(resultat.ecart_beta, signe=True),
            "sans unité",
        ],
        [
            "Rendement requis (MEDAF)",
            formater_pourcentage(a.rendement_requis),
            formater_pourcentage(b.rendement_requis),
            formater_pourcentage(a.rendement_requis - b.rendement_requis, signe=True),
            "%",
        ],
        [
            "Alpha de Jensen",
            formater_points(a.alpha),
            formater_points(b.alpha),
            formater_points(resultat.ecart_alpha),
            "points de % (pt)",
        ],
        [
            "Ratio de Sharpe",
            formater_sharpe(a.sharpe),
            formater_sharpe(b.sharpe),
            formater_sharpe(resultat.ecart_sharpe),
            "sans unité",
        ],
        [
            "Diagnostic",
            a.diagnostic.libelle,
            b.diagnostic.libelle,
            "—",
            f"seuil ± {formater_points(abs(resultat.seuil_alpha), signe=False)}",
        ],
    ]
    for ligne in _bloc_tableau(lignes):
        assert ligne in texte_complet, ligne
    # Vérification directe des lignes du cas test de référence.
    assert "Bêta β 1,600 0,467 +1,133 sans unité" in texte_complet
    assert "Alpha de Jensen −1,00 pt +1,67 pt −2,67 pt points de % (pt)" in texte_complet
    assert "Ratio de Sharpe 0,377 0,738 −0,361 sans unité" in texte_complet
    assert "Diagnostic Surévalué Sous-évalué — seuil ± 0,10 pt" in texte_complet
    assert (
        "Les valeurs de ce rapport sont produites par le même moteur de calcul que "
        "l'écran et le classeur Excel ; le formatage français est partagé."
    ) in texte_complet


# ---------------------------------------------------------------------------
# Graphiques
# ---------------------------------------------------------------------------


def test_graphiques_integres_en_png(
    lecteur: PdfReader, pages_texte: list[str], texte_complet: str
) -> None:
    images: list[tuple[int, object]] = []
    for indice, page in enumerate(lecteur.pages, start=1):
        for image in page.images:
            images.append((indice, image))
    assert len(images) == 2

    signatures = {image.name.rsplit(".", 1)[-1].lower() for _, image in images}
    assert signatures == {"png"}
    tailles = []
    for indice, image in images:
        assert image.data.startswith(b"\x89PNG\r\n\x1a\n")
        assert len(image.data) > 40_000
        assert image.image.mode == "RGB"
        tailles.append(image.image.size)
        # Chaque figure est accompagnée de sa légende sur la même page.
        page = _normaliser(pages_texte[indice - 1])
        assert "Figure 1" in page or "Figure 2" in page
        assert "4. Graphiques" in page
    assert sorted(tailles) == sorted(
        [(LARGEUR_IMAGE, HAUTEUR_IMAGE_SML), (LARGEUR_IMAGE, HAUTEUR_IMAGE_BARRES)]
    )

    assert "4. Graphiques" in texte_complet
    assert "Droite de marché (SML)" in texte_complet
    assert (
        "Figure 1 — Droite de marché (SML) : Rf, marché M, titres A et B, "
        "rendements requis et alpha de Jensen."
    ) in texte_complet
    assert "Rendement attendu vs rendement requis" in texte_complet
    assert (
        "Figure 2 — Rendement attendu vs rendement requis par titre ; l'écart "
        "affiché est l'alpha de Jensen en points de pourcentage."
    ) in texte_complet


# ---------------------------------------------------------------------------
# Limites, traçabilité et mentions
# ---------------------------------------------------------------------------


def test_limites_et_avertissements(texte_complet: str, resultat) -> None:
    limites = limites_et_avertissements(resultat, metadonnees_scenarios(resultat))
    assert len(limites) == 9
    for libelle, contenu in limites:
        attendu = _normaliser(f"• {libelle} : {contenu}")
        assert attendu in texte_complet, libelle
    assert "5. Limites et avertissement" in texte_complet
    assert "seuil fixe de ± 0,10 pt d'alpha" in texte_complet
    assert "affiché « n.d. » le cas échéant" in texte_complet
    fin = "Fin du rapport — outil pédagogique, pas un conseil en investissement · ammc.ma"
    assert fin in texte_complet
    assert texte_complet.index("Sources et traçabilité") < texte_complet.index(fin)


def test_sources_et_tracabilite(texte_complet: str, resultat) -> None:
    metadonnees = metadonnees_scenarios(resultat)
    for libelle, valeur in lignes_source(metadonnees):
        assert _normaliser(libelle) in texte_complet, libelle
        assert _normaliser(valeur) in texte_complet, valeur
    lignes_supplementaires = (
        ("Date de génération (ISO 8601)", "2026-12-31T12:00:00+00:00"),
        ("Version de l'application", VERSION_APPLICATION),
        ("Empreinte SHA-256 des hypothèses", empreinte_hypotheses(resultat)),
        ("Format", "PDF exécutif A4 ; graphiques intégrés en images PNG."),
    )
    for libelle, valeur in lignes_supplementaires:
        assert _normaliser(libelle) in texte_complet, libelle
        assert _normaliser(valeur) in texte_complet, valeur
    assert "Sources et traçabilité" in texte_complet
    assert len(empreinte_hypotheses(resultat)) == 64
    assert SOURCE_CAS_REFERENCE in texte_complet


def test_aucune_revendication_de_conformite_ni_reference_non_fournie(
    texte_complet: str,
) -> None:
    texte = texte_complet.lower()
    assert "pas un conseil en investissement" in texte
    assert "ammc.ma" in texte
    assert "aucune conformité ni approbation de l'ammc" in texte
    assert "conforme" not in texte
    assert "approuv" not in texte
    for interdit in ("article", "circulaire", "visa"):
        assert interdit not in texte, interdit


# ---------------------------------------------------------------------------
# Cas particuliers et métadonnées personnalisées
# ---------------------------------------------------------------------------


def test_export_pdf_cas_sharpe_non_defini() -> None:
    resultat = calculer_capm_zero()
    assert resultat.titre_b.sharpe is None
    assert resultat.titre_b.ecart_type == pytest.approx(0.0)
    contenu = exporter_pdf(resultat, horodatage=INSTANT)
    lecteur = PdfReader(BytesIO(contenu))
    texte = _normaliser(
        "\n".join(page.extract_text() or "" for page in lecteur.pages)
    )
    assert "TITRE B PROCHE DE L'ÉQUILIBRE" in texte
    assert "Sharpe n.d." in texte
    assert "Ratio de Sharpe 0,667 n.d. n.d. sans unité" in texte
    assert "Le ratio de Sharpe n'est pas défini pour au moins un titre" in texte
    assert "l'écart de Sharpe n'est donc pas calculable" in texte
    assert sum(len(page.images) for page in lecteur.pages) == 2
    assert len(lecteur.pages) >= 3
    assert "Version de l'application" in texte


def calculer_capm_zero():
    from core import calculer_capm

    scenarios = [
        Scenario(nom="Bas", probabilite=0.50, r_marche=-0.10, r_a=-0.05, r_b=0.05),
        Scenario(nom="Haut", probabilite=0.50, r_marche=0.30, r_a=0.55, r_b=0.05),
    ]
    return calculer_capm(scenarios, RF_REFERENCE)


def test_export_pdf_source_manuelle(resultat) -> None:
    scenarios = list(resultat.scenarios)
    scenarios[0] = replace(scenarios[0], probabilite=0.35)
    scenarios[1] = replace(scenarios[1], probabilite=0.35)
    from core import calculer_capm

    resultat_manuel = calculer_capm(scenarios, RF_REFERENCE)
    lecteur = PdfReader(BytesIO(exporter_pdf(resultat_manuel, horodatage=INSTANT)))
    texte = _normaliser(
        "\n".join(page.extract_text() or "" for page in lecteur.pages)
    )
    assert SOURCE_SCENARIOS_MANNUELS in texte
    extrait_source = texte.split("Source des hypothèses :")[1]
    extrait_source = extrait_source.split("•")[0]
    assert "jeu de données pédagogique fictif" not in extrait_source
    assert empreinte_hypotheses(resultat_manuel) in texte
    assert empreinte_hypotheses(resultat_manuel) != empreinte_hypotheses(resultat)
    assert _normaliser(paragraphes_synthese(resultat_manuel)[0]) in texte


def test_export_pdf_metadonnees_personnalisees(resultat) -> None:
    metadonnees = MetadonneesExport(
        source="Fichier test.csv",
        date_extraction="2026-01-15T10:00:00+01:00",
        empreinte_fichier="b" * 64,
        devise="MAD",
        retraitements=("Prix ajustés", "Fréquence hebdomadaire"),
    )
    lecteur = PdfReader(
        BytesIO(
            exporter_pdf(resultat, metadonnees=metadonnees, horodatage=INSTANT)
        )
    )
    texte = _normaliser(
        "\n".join(page.extract_text() or "" for page in lecteur.pages)
    )
    for libelle, valeur in lignes_source(metadonnees):
        assert _normaliser(libelle) in texte, libelle
        assert _normaliser(valeur) in texte, valeur
    assert "Fichier test.csv" in texte
    assert "2026-01-15T10:00:00+01:00" in texte
    assert "b" * 64 in texte
    assert "MAD" in texte
    assert "Prix ajustés; Fréquence hebdomadaire" in texte
    # La mention fictive est réservée au cas de référence sans source personnalisée.
    assert "Source des hypothèses : Fichier test.csv — jeu de données pédagogique fictif" not in texte
    assert "Source des hypothèses : Fichier test.csv" in texte


def test_export_pdf_meme_contenu_a_deux_generations(resultat) -> None:
    premier = PdfReader(BytesIO(exporter_pdf(resultat, horodatage=INSTANT)))
    second = PdfReader(BytesIO(exporter_pdf(resultat, horodatage=INSTANT)))
    assert len(premier.pages) == len(second.pages)
    for page_a, page_b in zip(premier.pages, second.pages):
        assert page_a.extract_text() == page_b.extract_text()
    assert premier.metadata["/CreationDate"] == second.metadata["/CreationDate"]


# ---------------------------------------------------------------------------
# Validation des entrées
# ---------------------------------------------------------------------------


def test_export_pdf_types_invalides(resultat) -> None:
    with pytest.raises(TypeError, match="CAPMResult"):
        exporter_pdf(None)  # type: ignore[arg-type]
    with pytest.raises(TypeError, match="CAPMResult"):
        exporter_pdf("resultat")  # type: ignore[arg-type]
    with pytest.raises(TypeError, match="MetadonneesExport"):
        exporter_pdf(resultat, metadonnees="test")  # type: ignore[arg-type]
    with pytest.raises(TypeError, match="datetime"):
        exporter_pdf(resultat, horodatage="2026-12-31")  # type: ignore[arg-type]


def test_export_pdf_sans_effet_de_bord_disque(resultat, tmp_path) -> None:
    contenu = exporter_pdf(resultat, horodatage=INSTANT)
    assert len(contenu) > 100_000
    assert list(tmp_path.iterdir()) == []
