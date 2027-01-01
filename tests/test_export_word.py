"""Tests de l'export Word (.docx) : structure, tableaux, images, mentions et limites."""

from __future__ import annotations

from datetime import datetime, timezone
from io import BytesIO
from zipfile import ZipFile

import pytest
from docx import Document
from docx.enum.shape import WD_INLINE_SHAPE_TYPE
from PIL import Image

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
    SOURCE_CAS_REFERENCE,
    SOURCE_SCENARIOS_MANNUELS,
    MetadonneesExport,
    empreinte_hypotheses,
    formules_reference,
    limites_et_avertissements,
    metadonnees_scenarios,
    paragraphes_synthese,
)
from io_handlers.graphiques import (
    HAUTEUR_IMAGE_BARRES,
    HAUTEUR_IMAGE_SML,
    LARGEUR_IMAGE,
    image_barres_png,
    image_sml_png,
)
from io_handlers.word import exporter_word

INSTANT = datetime(2026, 12, 31, 12, 0, tzinfo=timezone.utc)
SIGNATURE_PNG = b"\x89PNG\r\n\x1a\n"


@pytest.fixture(scope="module")
def resultat() -> object:
    return calculer_capm(scenarios_reference(), RF_REFERENCE)


@pytest.fixture(scope="module")
def contenu_word(resultat) -> bytes:
    return exporter_word(resultat, horodatage=INSTANT)


@pytest.fixture(scope="module")
def document(contenu_word: bytes):
    return Document(BytesIO(contenu_word))


def _texte_complet(doc) -> str:
    morceaux = [p.text for p in doc.paragraphs]
    for tableau in doc.tables:
        for ligne in tableau.rows:
            morceaux.extend(cellule.text for cellule in ligne.cells)
    for section in doc.sections:
        morceaux.extend(p.text for p in section.header.paragraphs)
        morceaux.extend(p.text for p in section.footer.paragraphs)
    return "\n".join(morceaux)


def _tableau_avec_entete(doc, entete: str):
    candidats = [
        tableau
        for tableau in doc.tables
        if tableau.rows and tableau.rows[0].cells[0].text.strip() == entete
    ]
    assert len(candidats) == 1, f"Tableau « {entete} » introuvable ou ambigu"
    return candidats[0]


def _lignes(tableau) -> list[list[str]]:
    return [[cellule.text for cellule in ligne.cells] for ligne in tableau.rows]


def _ligne_par_libelle(tableau, libelle: str) -> list[str]:
    for ligne in _lignes(tableau):
        if ligne[0] == libelle:
            return ligne
    raise AssertionError(f"Ligne « {libelle} » absente du tableau")


# ---------------------------------------------------------------------------
# Format, structure et métadonnées
# ---------------------------------------------------------------------------


def test_export_word_est_un_docx_valide(contenu_word: bytes) -> None:
    assert isinstance(contenu_word, bytes)
    assert contenu_word[:4] == b"PK\x03\x04"
    # Aucun ancien format binaire .doc (OLE) n'est produit.
    assert not contenu_word.startswith(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1")
    with ZipFile(BytesIO(contenu_word)) as archive:
        noms = set(archive.namelist())
        assert "word/document.xml" in noms
        assert "word/styles.xml" in noms
        assert "word/settings.xml" in noms
        assert "word/header1.xml" in noms
        assert "word/footer1.xml" in noms
        assert "word/media/image1.png" in noms
        assert "word/media/image2.png" in noms
        assert "[Content_Types].xml" in noms
    doc = Document(BytesIO(contenu_word))
    assert len(doc.inline_shapes) == 2
    assert len(doc.tables) == 7


def test_document_natif_non_protege_et_modifiable(contenu_word: bytes) -> None:
    with ZipFile(BytesIO(contenu_word)) as archive:
        settings = archive.read("word/settings.xml").decode("utf-8")
        document_xml = archive.read("word/document.xml").decode("utf-8")
    assert "documentProtection" not in settings
    assert "writeProtection" not in settings
    assert "documentProtection" not in document_xml
    # Le document n'est pas marqué en lecture seule ni verrouillé par mot de passe.
    assert "readOnly" not in settings
    assert "password" not in settings.lower()


def test_proprietes_du_document(document, resultat) -> None:
    proprietes = document.core_properties
    assert proprietes.author == "Application MEDAF/CAPM"
    assert proprietes.last_modified_by == "Application MEDAF/CAPM"
    assert proprietes.title == "Analyse MEDAF / CAPM — Comparaison des titres A et B"
    assert "Rapport modifiable" in proprietes.subject
    assert proprietes.category == "Rapport pédagogique"
    assert proprietes.created == INSTANT
    assert proprietes.modified == INSTANT
    assert proprietes.revision == 1
    assert "MEDAF; CAPM; alpha de Jensen" in proprietes.keywords
    assert MENTION_NON_CONSEIL in proprietes.comments
    assert MENTION_AMMC in proprietes.comments
    assert VERSION_APPLICATION in proprietes.comments


def test_mise_a_jour_des_champs_de_page_a_l_ouverture(contenu_word: bytes) -> None:
    with ZipFile(BytesIO(contenu_word)) as archive:
        settings = archive.read("word/settings.xml").decode("utf-8")
        footer = archive.read("word/footer1.xml").decode("utf-8")
        header = archive.read("word/header1.xml").decode("utf-8")
    # Word doit recalculer PAGE et NUMPAGES à l'ouverture.
    assert "<w:updateFields" in settings
    assert "w:val=\"true\"" in settings or "w:val=\"1\"" in settings
    assert "PAGE" in footer
    assert "NUMPAGES" in footer
    assert "w:fldChar" in footer or "w:fldSimple" in footer
    assert "ammc.ma" in footer
    assert "MEDAF / CAPM" in header
    assert VERSION_APPLICATION in header


def test_en_tete_pied_de_page_et_mise_en_page(document) -> None:
    assert len(document.sections) == 1
    section = document.sections[0]
    assert section.page_width.cm == pytest.approx(21.0, abs=0.1)
    assert section.page_height.cm == pytest.approx(29.7, abs=0.1)
    assert section.left_margin.cm == pytest.approx(1.9, abs=0.05)
    assert section.right_margin.cm == pytest.approx(1.9, abs=0.05)
    assert section.top_margin.cm == pytest.approx(1.8, abs=0.05)
    assert section.different_first_page_header_footer is False

    entete = "\n".join(p.text for p in section.header.paragraphs)
    pied = "\n".join(p.text for p in section.footer.paragraphs)
    assert "MEDAF / CAPM — Comparaison des titres A et B" in entete
    assert f"version {VERSION_APPLICATION}" in entete
    assert "31/12/2026" in entete
    assert MENTION_NON_CONSEIL.rstrip(".") in pied
    assert "ammc.ma" in pied
    assert "Page 1 / 1" in pied  # texte de secours avant recalcul par Word


def test_titre_et_sections_du_rapport(document) -> None:
    textes = [p.text for p in document.paragraphs]
    assert textes[0] == "Analyse MEDAF / CAPM"
    assert textes[1] == (
        "Comparaison des titres A et B — scénarios, droite SML et alpha de Jensen"
    )
    assert textes[2] == (
        f"Rapport modifiable · version {VERSION_APPLICATION} · généré le "
        "2026-12-31T12:00:00+00:00"
    )

    titres_1 = [
        p.text for p in document.paragraphs if p.style.name == "Heading 1"
    ]
    assert titres_1 == [
        "1. Synthèse exécutive",
        "2. Hypothèses et méthodologie",
        "3. Résultats comparatifs",
        "4. Graphiques",
        "5. Limites et avertissement",
    ]
    titres_2 = [
        p.text for p in document.paragraphs if p.style.name == "Heading 2"
    ]
    assert titres_2 == [
        "Paramètres du marché",
        "Scénarios retenus",
        "Formules appliquées",
        "Droite de marché (SML)",
        "Rendement attendu vs rendement requis",
        "Sources et traçabilité",
    ]


# ---------------------------------------------------------------------------
# Synthèse, encadrés et mentions
# ---------------------------------------------------------------------------


def test_synthese_deterministe_identique_au_moteur(document, resultat) -> None:
    paragraphes = [p.text for p in document.paragraphs]
    attendus = paragraphes_synthese(resultat)
    assert len(attendus) == 3
    assert paragraphes[6] == attendus[0]
    assert paragraphes[7] == attendus[1]
    assert paragraphes[8] == attendus[2]
    # Les chiffres clés du cas de référence sont bien présents dans la synthèse.
    synthese = "\n".join(attendus)
    for fragment in (
        "Rf = 5,00\xa0%",
        "E(R_M) = 10,00\xa0%",
        "σ_M = 11,62\xa0%",
        "prime de marché = +5,00\xa0pt",
        "bêta 1,600",
        "alpha de −1,00\xa0pt : surévalué",
        "bêta 0,467",
        "alpha de +1,67\xa0pt : sous-évalué",
        "Le ratio de Sharpe vaut 0,377 pour A et 0,738 pour B",
    ):
        assert fragment in synthese, fragment


def test_encadre_mention_non_conseil(document) -> None:
    tableaux = [
        t for t in document.tables if t.rows[0].cells[0].text.startswith("Outil pédagogique")
    ]
    assert len(tableaux) == 1
    tableau = tableaux[0]
    assert len(tableau.rows) == 1 and len(tableau.columns) == 1
    mention = tableau.rows[0].cells[0].text
    assert MENTION_NON_CONSEIL in mention
    assert MENTION_AMMC in mention
    assert "ammc.ma" in mention
    assert "dépendent entièrement des hypothèses retenues" in mention
    assert "ne constituent ni une recommandation ni une garantie de performance" in mention


def test_cartes_kpi_a_et_b(document, resultat) -> None:
    tableaux = [
        t
        for t in document.tables
        if t.rows[0].cells[0].text.startswith("TITRE A")
    ]
    assert len(tableaux) == 1
    tableau = tableaux[0]
    assert len(tableau.rows) == 1 and len(tableau.columns) == 3
    carte_a = tableau.rows[0].cells[0].text
    carte_b = tableau.rows[0].cells[2].text
    assert "TITRE A" in carte_a and "SURÉVALUÉ" in carte_a
    assert f"α = {formater_points(resultat.titre_a.alpha)}" in carte_a
    assert f"E(R) {formater_pourcentage(resultat.titre_a.rendement_attendu)}" in carte_a
    assert f"Requis {formater_pourcentage(resultat.titre_a.rendement_requis)}" in carte_a
    assert f"β {formater_beta(resultat.titre_a.beta)}" in carte_a
    assert f"Sharpe {formater_sharpe(resultat.titre_a.sharpe)}" in carte_a

    assert "TITRE B" in carte_b and "SOUS-ÉVALUÉ" in carte_b
    assert f"α = {formater_points(resultat.titre_b.alpha)}" in carte_b
    assert f"E(R) {formater_pourcentage(resultat.titre_b.rendement_attendu)}" in carte_b
    assert f"Requis {formater_pourcentage(resultat.titre_b.rendement_requis)}" in carte_b
    assert f"β {formater_beta(resultat.titre_b.beta)}" in carte_b
    assert f"Sharpe {formater_sharpe(resultat.titre_b.sharpe)}" in carte_b


def test_mentions_sans_revendication_ni_reference_non_fournie(contenu_word: bytes) -> None:
    doc = Document(BytesIO(contenu_word))
    texte = _texte_complet(doc).lower()
    assert "pas un conseil en investissement" in texte
    assert "ammc.ma" in texte
    assert "aucune conformité ni approbation de l'ammc" in texte
    assert "conforme" not in texte
    assert "approuv" not in texte
    for interdit in ("article", "circulaire", "visa"):
        assert interdit not in texte, interdit


# ---------------------------------------------------------------------------
# Tableaux chiffrés
# ---------------------------------------------------------------------------


def test_tableau_parametres_du_marche(document, resultat) -> None:
    tableau = _tableau_avec_entete(document, "Paramètre")
    attendus = [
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
            f"(écart {formater_nombre(resultat.somme_probabilites - 1, 4)} ; "
            f"tolérance ± {formater_nombre(resultat.tolerance_somme_p, 4)})",
        ],
        [
            "Seuil de diagnostic alpha",
            f"± {formater_nombre(resultat.seuil_alpha * 100, 2)}\xa0pt "
            "(alpha > +seuil : sous-évalué ; alpha < −seuil : surévalué)",
        ],
        [
            "Méthode des moments",
            "Pondération par les probabilités P, sans correction n−1",
        ],
    ]
    assert _lignes(tableau) == attendus


def test_tableau_scenarios_et_controle_somme(document) -> None:
    tableau = _tableau_avec_entete(document, "Scénario")
    lignes = _lignes(tableau)
    assert lignes[0] == ["Scénario", "P", "R_M", "R_A", "R_B"]
    assert lignes[1] == [
        "Récession",
        "0,3000",
        "−5,00\xa0%",
        "−12,00\xa0%",
        "2,00\xa0%",
    ]
    assert lignes[2] == [
        "Central",
        "0,4000",
        "10,00\xa0%",
        "12,00\xa0%",
        "9,00\xa0%",
    ]
    assert lignes[3] == [
        "Expansion",
        "0,3000",
        "25,00\xa0%",
        "36,00\xa0%",
        "16,00\xa0%",
    ]
    assert lignes[4] == ["ΣP (contrôle)", "1,0000", "—", "—", "—"]
    assert len(lignes) == 5


def test_tableau_formules_appliquees(document) -> None:
    tableau = _tableau_avec_entete(document, "Grandeur")
    lignes = _lignes(tableau)
    attendues = [["Grandeur", "Formule appliquée"]] + [
        [libelle, expression] for libelle, expression in formules_reference()
    ]
    assert lignes == attendues
    assert len(lignes) == 9


def test_tableau_resultats_comparatifs_identique_aux_formateurs(document, resultat) -> None:
    tableau = _tableau_avec_entete(document, "Indicateur")
    lignes = _lignes(tableau)
    assert lignes[0] == ["Indicateur", "Titre A", "Titre B", "Écart (A − B)", "Unité"]
    assert len(lignes) == 10

    a, b = resultat.titre_a, resultat.titre_b
    attendus = {
        "Rendement attendu E(R)": [
            formater_pourcentage(a.rendement_attendu),
            formater_pourcentage(b.rendement_attendu),
            formater_pourcentage(a.rendement_attendu - b.rendement_attendu, signe=True),
            "%",
        ],
        "Variance Var(R)": [
            formater_nombre(a.variance, 6),
            formater_nombre(b.variance, 6),
            formater_nombre(a.variance - b.variance, 6, signe=True),
            "décimal²",
        ],
        "Volatilité σ(R)": [
            formater_pourcentage(a.ecart_type),
            formater_pourcentage(b.ecart_type),
            formater_pourcentage(a.ecart_type - b.ecart_type, signe=True),
            "%",
        ],
        "Covariance Cov(R_i, R_M)": [
            formater_nombre(a.covariance_marche, 6),
            formater_nombre(b.covariance_marche, 6),
            formater_nombre(
                a.covariance_marche - b.covariance_marche, 6, signe=True
            ),
            "décimal²",
        ],
        "Bêta β": [
            formater_beta(a.beta),
            formater_beta(b.beta),
            formater_beta(resultat.ecart_beta, signe=True),
            "sans unité",
        ],
        "Rendement requis (MEDAF)": [
            formater_pourcentage(a.rendement_requis),
            formater_pourcentage(b.rendement_requis),
            formater_pourcentage(a.rendement_requis - b.rendement_requis, signe=True),
            "%",
        ],
        "Alpha de Jensen": [
            formater_points(a.alpha),
            formater_points(b.alpha),
            formater_points(resultat.ecart_alpha),
            "points de % (pt)",
        ],
        "Ratio de Sharpe": [
            formater_sharpe(a.sharpe),
            formater_sharpe(b.sharpe),
            formater_sharpe(resultat.ecart_sharpe),
            "sans unité",
        ],
        "Diagnostic": [
            a.diagnostic.libelle,
            b.diagnostic.libelle,
            "—",
            f"seuil ± {formater_nombre(resultat.seuil_alpha * 100, 2)}\xa0pt",
        ],
    }
    for indice, (libelle, valeurs) in enumerate(attendus.items(), start=1):
        assert lignes[indice] == [libelle, *valeurs], libelle

    # Valeurs du cas test de référence explicitement vérifiées.
    assert lignes[1][1:4] == ["12,00\xa0%", "9,00\xa0%", "+3,00\xa0%"]
    assert lignes[5][1:4] == ["1,600", "0,467", "+1,133"]
    assert lignes[6][1:4] == ["13,00\xa0%", "7,33\xa0%", "+5,67\xa0%"]
    assert lignes[7][1:4] == ["−1,00\xa0pt", "+1,67\xa0pt", "−2,67\xa0pt"]
    assert lignes[8][1:4] == ["0,377", "0,738", "−0,361"]
    assert lignes[9][1:3] == ["Surévalué", "Sous-évalué"]
    # La ligne de diagnostic n'est pas un chiffre mais un libellé conditionnel.
    assert lignes[9][0] == "Diagnostic"


def test_tableau_tracabilite_reference(document, resultat) -> None:
    tableau = _tableau_avec_entete(document, "Élément de traçabilité")
    valeurs = {ligne[0]: ligne[1] for ligne in _lignes(tableau)[1:]}
    assert valeurs["Source des données"] == SOURCE_CAS_REFERENCE
    assert valeurs["Date d'extraction des données"].startswith("Sans objet")
    assert valeurs["Empreinte du fichier importé (SHA-256)"].startswith("Sans objet")
    assert valeurs["Devise"].startswith("Sans objet")
    assert valeurs["Retraitements"].startswith("Aucun retraitement")
    assert valeurs["Date de génération (ISO 8601)"] == "2026-12-31T12:00:00+00:00"
    assert valeurs["Version de l'application"] == VERSION_APPLICATION
    assert valeurs["Empreinte SHA-256 des hypothèses"] == empreinte_hypotheses(resultat)
    assert len(valeurs["Empreinte SHA-256 des hypothèses"]) == 64
    format_doc = valeurs["Format"]
    assert ".docx" in format_doc
    assert "sans protection" in format_doc
    assert ".xls" not in format_doc


def test_images_integrees_identiques_aux_png_partages(document, resultat) -> None:
    images = document.inline_shapes
    assert len(images) == 2

    sml, barres = images
    assert sml.type == WD_INLINE_SHAPE_TYPE.PICTURE
    assert barres.type == WD_INLINE_SHAPE_TYPE.PICTURE
    assert sml.width.cm == pytest.approx(16.8, abs=0.01)
    assert sml.height.cm == pytest.approx(16.8 * HAUTEUR_IMAGE_SML / LARGEUR_IMAGE, abs=0.02)
    assert barres.width.cm == pytest.approx(16.8, abs=0.01)
    assert barres.height.cm == pytest.approx(
        16.8 * HAUTEUR_IMAGE_BARRES / LARGEUR_IMAGE, abs=0.02
    )

    # Textes alternatifs accessibles.
    description_sml = sml._inline.docPr.get("descr")
    description_barres = barres._inline.docPr.get("descr")
    assert description_sml and "Droite SML" in description_sml
    assert "Rf = 5,00\xa0%" in description_sml
    assert "titres A et B" in description_sml
    assert description_barres and "Barres groupées" in description_barres
    assert "titres A" in description_barres and "B" in description_barres

    # Les octets intégrés sont exactement les PNG produits par le module partagé.
    blobs = []
    for forme in images:
        identifiant = forme._inline.graphic.graphicData.pic.blipFill.blip.embed
        blob = document.part.related_parts[identifiant].blob
        assert blob.startswith(SIGNATURE_PNG)
        blobs.append(blob)
    assert blobs[0] == image_sml_png(resultat)
    assert blobs[1] == image_barres_png(resultat)
    assert blobs[0] != blobs[1]
    with Image.open(BytesIO(blobs[0])) as image:
        assert image.size == (LARGEUR_IMAGE, HAUTEUR_IMAGE_SML)
    with Image.open(BytesIO(blobs[1])) as image:
        assert image.size == (LARGEUR_IMAGE, HAUTEUR_IMAGE_BARRES)


def test_legendes_des_figures(document) -> None:
    textes = [p.text for p in document.paragraphs]
    assert (
        "Figure 1 — Droite de marché (SML) : Rf, marché M, titres A et B, "
        "rendements requis et alpha de Jensen."
    ) in textes
    assert (
        "Figure 2 — Rendement attendu vs rendement requis par titre ; l'écart "
        "affiché est l'alpha de Jensen en points de pourcentage."
    ) in textes
    assert "Les valeurs de ce rapport sont produites par le même moteur de calcul" in (
        "\n".join(textes)
    )


def test_limites_et_avertissements_en_puces(document, resultat) -> None:
    puces = [p.text for p in document.paragraphs if p.style.name == "List Bullet"]
    attendues = [
        f"{libelle} : {texte}"
        for libelle, texte in limites_et_avertissements(
            resultat, metadonnees_scenarios(resultat)
        )
    ]
    assert puces == attendues
    assert len(puces) == 9
    assert all(" : " in puce for puce in puces)
    assert any("pas un conseil en investissement" in puce for puce in puces)
    assert any("ammc.ma" in puce for puce in puces)
    assert any("sans correction n−1" in puce for puce in puces)
    assert any("seuil fixe de ± 0,10 pt" in puce for puce in puces)
    assert document.paragraphs[-1].text == (
        "Fin du rapport — outil pédagogique, pas un conseil en investissement · ammc.ma"
    )


# ---------------------------------------------------------------------------
# Cas particuliers et métadonnées personnalisées
# ---------------------------------------------------------------------------


def test_export_word_cas_sharpe_non_defini() -> None:
    scenarios = [
        Scenario(nom="Bas", probabilite=0.50, r_marche=-0.10, r_a=-0.05, r_b=0.05),
        Scenario(nom="Haut", probabilite=0.50, r_marche=0.30, r_a=0.55, r_b=0.05),
    ]
    resultat = calculer_capm(scenarios, RF_REFERENCE)
    assert resultat.titre_b.sharpe is None
    contenu = exporter_word(resultat, horodatage=INSTANT)
    doc = Document(BytesIO(contenu))

    tableau = _tableau_avec_entete(doc, "Indicateur")
    assert _ligne_par_libelle(tableau, "Ratio de Sharpe") == [
        "Ratio de Sharpe",
        formater_sharpe(resultat.titre_a.sharpe),
        "n.d.",
        "n.d.",
        "sans unité",
    ]
    cartes = [t for t in doc.tables if t.rows[0].cells[0].text.startswith("TITRE")]
    assert len(cartes) == 1
    assert "Sharpe n.d." in cartes[0].rows[0].cells[2].text
    textes = [p.text for p in doc.paragraphs]
    assert "Le ratio de Sharpe n'est pas défini pour au moins un titre" in textes[8]

    # Le tableau de traçabilité reste complet et les images restent présentes.
    tableau_tracabilite = _tableau_avec_entete(doc, "Élément de traçabilité")
    valeurs = {ligne[0]: ligne[1] for ligne in _lignes(tableau_tracabilite)[1:]}
    assert valeurs["Version de l'application"] == VERSION_APPLICATION
    assert len(valeurs["Empreinte SHA-256 des hypothèses"]) == 64
    assert len(doc.inline_shapes) == 2


def test_export_word_source_manuelle_et_hash(resultat_ref) -> None:
    from dataclasses import replace

    scenarios = list(resultat_ref.scenarios)
    scenarios[0] = replace(scenarios[0], probabilite=0.35)
    scenarios[1] = replace(scenarios[1], probabilite=0.35)
    resultat = calculer_capm(scenarios, RF_REFERENCE)
    doc = Document(BytesIO(exporter_word(resultat, horodatage=INSTANT)))
    textes = "\n".join(p.text for p in doc.paragraphs)
    assert SOURCE_SCENARIOS_MANNUELS in textes
    source_detail = [
        p.text for p in doc.paragraphs if p.text.startswith("Source des hypothèses :")
    ]
    assert len(source_detail) == 1
    assert SOURCE_SCENARIOS_MANNUELS in source_detail[0]
    assert "fictif" not in source_detail[0].lower()
    tableau = _tableau_avec_entete(doc, "Élément de traçabilité")
    valeurs = {ligne[0]: ligne[1] for ligne in _lignes(tableau)[1:]}
    assert valeurs["Source des données"] == SOURCE_SCENARIOS_MANNUELS
    assert valeurs["Empreinte SHA-256 des hypothèses"] == empreinte_hypotheses(resultat)
    assert valeurs["Empreinte SHA-256 des hypothèses"] != empreinte_hypotheses(resultat_ref)
    # La synthèse reprend les nouveaux chiffres du moteur, pas ceux du cas de référence.
    assert paragraphes_synthese(resultat)[0] in [p.text for p in doc.paragraphs]


def test_export_word_metadonnees_personnalisees(resultat_ref) -> None:
    metadonnees = MetadonneesExport(
        source="Fichier test.csv",
        date_extraction="2026-01-15T10:00:00+01:00",
        empreinte_fichier="b" * 64,
        devise="MAD",
        retraitements=("Prix ajustés", "Fréquence hebdomadaire"),
    )
    doc = Document(
        BytesIO(
            exporter_word(
                resultat_ref, metadonnees=metadonnees, horodatage=INSTANT
            )
        )
    )
    tableau = _tableau_avec_entete(doc, "Élément de traçabilité")
    valeurs = {ligne[0]: ligne[1] for ligne in _lignes(tableau)[1:]}
    assert valeurs["Source des données"] == "Fichier test.csv"
    assert valeurs["Date d'extraction des données"] == "2026-01-15T10:00:00+01:00"
    assert valeurs["Empreinte du fichier importé (SHA-256)"] == "b" * 64
    assert valeurs["Devise"] == "MAD"
    assert valeurs["Retraitements"] == "Prix ajustés; Fréquence hebdomadaire"
    textes = "\n".join(p.text for p in doc.paragraphs)
    assert "Fichier test.csv" in textes
    # La mention fictive est réservée au cas de référence sans source personnalisée.
    source_detail = [
        p.text for p in doc.paragraphs if p.text.startswith("Source des hypothèses :")
    ]
    assert len(source_detail) == 1
    assert "Fichier test.csv" in source_detail[0]
    assert "fictif" not in source_detail[0].lower()


def test_export_word_sans_horodatage(resultat_ref) -> None:
    from datetime import datetime as dt

    avant = dt.now(timezone.utc)
    doc = Document(BytesIO(exporter_word(resultat_ref)))
    apres = dt.now(timezone.utc)
    cree = doc.core_properties.created
    assert cree is not None
    assert avant.replace(microsecond=0) <= cree.replace(microsecond=0) <= apres
    assert doc.core_properties.modified == cree


# ---------------------------------------------------------------------------
# Validation des entrées
# ---------------------------------------------------------------------------


def test_export_word_types_invalides(resultat_ref) -> None:
    with pytest.raises(TypeError, match="CAPMResult"):
        exporter_word(None)  # type: ignore[arg-type]
    with pytest.raises(TypeError, match="CAPMResult"):
        exporter_word("resultat")  # type: ignore[arg-type]
    with pytest.raises(TypeError, match="MetadonneesExport"):
        exporter_word(resultat_ref, metadonnees="test")  # type: ignore[arg-type]
    with pytest.raises(TypeError, match="datetime"):
        exporter_word(resultat_ref, horodatage="2026-12-31")  # type: ignore[arg-type]


def test_export_word_sans_effet_de_bord_disque(resultat_ref, tmp_path) -> None:
    contenu = exporter_word(resultat_ref, horodatage=INSTANT)
    assert len(contenu) > 50_000
    assert list(tmp_path.iterdir()) == []
