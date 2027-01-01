"""Export Word ``.docx`` modifiable (sans protection)."""

from __future__ import annotations

from datetime import datetime
from io import BytesIO
from typing import Any, Sequence

from docx import Document
from docx.enum.table import WD_ALIGN_VERTICAL, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_TAB_ALIGNMENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

from core import (
    CAPMResult,
    Diagnostic,
    VERSION_APPLICATION,
    formater_beta,
    formater_nombre,
    formater_points,
    formater_pourcentage,
    formater_probabilite,
    formater_sharpe,
)
from .commun import (
    MENTION_AMMC,
    MENTION_NON_CONSEIL,
    MetadonneesExport,
    empreinte_hypotheses,
    formater_horodatage,
    formules_reference,
    horodatage_naif_utc,
    lignes_source,
    limites_et_avertissements,
    metadonnees_scenarios,
    normaliser_horodatage,
    paragraphes_synthese,
)
from .graphiques import image_barres_png, image_sml_png

POLICE = "Calibri"
COULEUR_TEXTE = "0F172A"
COULEUR_MUTED = "475569"
COULEUR_BLEU = "2563EB"
COULEUR_BLEU_FONCE = "1E3A8A"
COULEUR_ORANGE = "D97706"
COULEUR_VERT = "0B7A53"
COULEUR_ROUGE = "B42318"
COULEUR_GRIS = "64748B"
COULEUR_AMBRE_FONCE = "92400E"

COULEUR_DIAGNOSTIC = {
    Diagnostic.SOUS_EVALUE: COULEUR_VERT,
    Diagnostic.SUR_EVALUE: COULEUR_ROUGE,
    Diagnostic.EQUILIBRE: COULEUR_GRIS,
}

LARGEUR_CONTENU_CM = 17.2
LARGEUR_IMAGES_CM = 16.8

_ORDRE_TBLPR = (
    "tblStyle",
    "tblpPr",
    "tblOverlap",
    "bidiVisual",
    "tblStyleRowBandSize",
    "tblStyleColBandSize",
    "tblW",
    "jc",
    "tblCellSpacing",
    "tblInd",
    "tblBorders",
    "shd",
    "tblLayout",
    "tblCellMar",
    "tblLook",
    "tblCaption",
    "tblDescription",
)
_ORDRE_TCPR = (
    "cnfStyle",
    "tcW",
    "gridSpan",
    "hMerge",
    "vMerge",
    "tcBorders",
    "shd",
    "noWrap",
    "tcMar",
    "textDirection",
    "tcFitText",
    "vAlign",
    "hideMark",
)
_ORDRE_PPR = (
    "pStyle",
    "keepNext",
    "keepLines",
    "pageBreakBefore",
    "framePr",
    "widowControl",
    "numPr",
    "suppressLineNumbers",
    "pBdr",
    "shd",
    "tabs",
    "suppressAutoHyphens",
    "kinsoku",
    "wordWrap",
    "overflowPunct",
    "topLinePunct",
    "autoSpaceDE",
    "autoSpaceDN",
    "bidi",
    "adjustRightInd",
    "snapToGrid",
    "spacing",
    "ind",
    "contextualSpacing",
    "mirrorIndents",
    "suppressOverlap",
    "jc",
    "textDirection",
    "textAlignment",
    "textboxTightWrap",
    "outlineLvl",
    "divId",
    "cnfStyle",
    "rPr",
    "sectPr",
    "pPrChange",
)


# ---------------------------------------------------------------------------
# Aides XML bas niveau (respect de l'ordre des enfants WordprocessingML)
# ---------------------------------------------------------------------------


def _inserer_ordonne(parent: Any, element: Any, ordre: Sequence[str]) -> None:
    nom_local = element.tag.split("}")[-1]
    try:
        index_cible = ordre.index(nom_local)
    except ValueError:
        parent.append(element)
        return
    for enfant in list(parent):
        nom_enfant = enfant.tag.split("}")[-1]
        if nom_enfant in ordre and ordre.index(nom_enfant) > index_cible:
            enfant.addprevious(element)
            return
    parent.append(element)


def _bordures_tableau(table: Any, couleur: str = "CBD5E1", taille: int = 4) -> None:
    tbl_pr = table._tbl.tblPr
    for ancien in tbl_pr.findall(qn("w:tblBorders")):
        tbl_pr.remove(ancien)
    bordures = OxmlElement("w:tblBorders")
    for cote in ("top", "left", "bottom", "right", "insideH", "insideV"):
        element = OxmlElement(f"w:{cote}")
        element.set(qn("w:val"), "single")
        element.set(qn("w:sz"), str(taille))
        element.set(qn("w:space"), "0")
        element.set(qn("w:color"), couleur)
        bordures.append(element)
    _inserer_ordonne(tbl_pr, bordures, _ORDRE_TBLPR)


def _marges_cellule_table(
    table: Any,
    *,
    haut: int = 60,
    bas: int = 60,
    gauche: int = 100,
    droite: int = 100,
) -> None:
    tbl_pr = table._tbl.tblPr
    for ancien in tbl_pr.findall(qn("w:tblCellMar")):
        tbl_pr.remove(ancien)
    marges = OxmlElement("w:tblCellMar")
    for cote, valeur in (("top", haut), ("left", gauche), ("bottom", bas), ("right", droite)):
        element = OxmlElement(f"w:{cote}")
        element.set(qn("w:w"), str(valeur))
        element.set(qn("w:type"), "dxa")
        marges.append(element)
    _inserer_ordonne(tbl_pr, marges, _ORDRE_TBLPR)


def _fond_cellule(cellule: Any, couleur: str) -> None:
    tc_pr = cellule._tc.get_or_add_tcPr()
    for ancien in tc_pr.findall(qn("w:shd")):
        tc_pr.remove(ancien)
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), couleur)
    _inserer_ordonne(tc_pr, shd, _ORDRE_TCPR)


def _bordures_cellule(
    cellule: Any,
    *,
    gauche: dict[str, Any] | None = None,
    droite: dict[str, Any] | None = None,
    haut: dict[str, Any] | None = None,
    bas: dict[str, Any] | None = None,
) -> None:
    tc_pr = cellule._tc.get_or_add_tcPr()
    for ancien in tc_pr.findall(qn("w:tcBorders")):
        tc_pr.remove(ancien)
    bordures = OxmlElement("w:tcBorders")
    for cote, specification in (
        ("top", haut),
        ("left", gauche),
        ("bottom", bas),
        ("right", droite),
    ):
        element = OxmlElement(f"w:{cote}")
        if specification is None:
            element.set(qn("w:val"), "nil")
        else:
            element.set(qn("w:val"), "single")
            element.set(qn("w:sz"), str(specification.get("sz", 4)))
            element.set(qn("w:space"), "0")
            element.set(qn("w:color"), specification.get("color", "CBD5E1"))
        bordures.append(element)
    _inserer_ordonne(tc_pr, bordures, _ORDRE_TCPR)


def _bordures_paragraphe(paragraphe: Any, *, bas: tuple[int, str] | None = None, haut: tuple[int, str] | None = None) -> None:
    p_pr = paragraphe._p.get_or_add_pPr()
    for ancien in p_pr.findall(qn("w:pBdr")):
        p_pr.remove(ancien)
    bordures = OxmlElement("w:pBdr")
    if haut is not None:
        element = OxmlElement("w:top")
        element.set(qn("w:val"), "single")
        element.set(qn("w:sz"), str(haut[0]))
        element.set(qn("w:space"), "3")
        element.set(qn("w:color"), haut[1])
        bordures.append(element)
    if bas is not None:
        element = OxmlElement("w:bottom")
        element.set(qn("w:val"), "single")
        element.set(qn("w:sz"), str(bas[0]))
        element.set(qn("w:space"), "3")
        element.set(qn("w:color"), bas[1])
        bordures.append(element)
    _inserer_ordonne(p_pr, bordures, _ORDRE_PPR)


def _empecher_coupure_ligne(ligne: Any, *, repeter_entete: bool = False) -> None:
    tr_pr = ligne._tr.get_or_add_trPr()
    coupure = OxmlElement("w:cantSplit")
    tr_pr.append(coupure)
    if repeter_entete:
        entete = OxmlElement("w:tblHeader")
        tr_pr.append(entete)


# ---------------------------------------------------------------------------
# Aides de contenu
# ---------------------------------------------------------------------------


def _styliser_run(
    run: Any,
    *,
    gras: bool = False,
    taille: float = 10.0,
    couleur: str = COULEUR_TEXTE,
    italique: bool = False,
    police: str = POLICE,
) -> Any:
    run.font.name = police
    run.font.size = Pt(taille)
    run.font.bold = gras
    run.font.italic = italique
    run.font.color.rgb = RGBColor.from_string(couleur)
    return run


def _para_cellule(
    cellule: Any,
    *,
    alignement: Any = None,
    espace_avant: float = 0.0,
    espace_apres: float = 0.0,
    interligne: float = 1.05,
) -> Any:
    paragraphes = cellule.paragraphs
    if len(paragraphes) == 1 and not paragraphes[0].text and not paragraphes[0].runs:
        paragraphe = paragraphes[0]
    else:
        paragraphe = cellule.add_paragraph()
    pf = paragraphe.paragraph_format
    pf.space_before = Pt(espace_avant)
    pf.space_after = Pt(espace_apres)
    pf.line_spacing = interligne
    if alignement is not None:
        paragraphe.alignment = alignement
    return paragraphe


def _texte_cellule(
    cellule: Any,
    texte: str,
    *,
    gras: bool = False,
    taille: float = 9.0,
    couleur: str = COULEUR_TEXTE,
    alignement: Any = None,
    italique: bool = False,
) -> Any:
    paragraphe = _para_cellule(cellule, alignement=alignement)
    _styliser_run(paragraphe.add_run(texte), gras=gras, taille=taille, couleur=couleur, italique=italique)
    return paragraphe


def _espace(doc: Any, points: float = 5.0) -> None:
    paragraphe = doc.add_paragraph()
    pf = paragraphe.paragraph_format
    pf.space_before = Pt(0)
    pf.space_after = Pt(0)
    pf.line_spacing = Pt(max(points, 1.0))
    _styliser_run(paragraphe.add_run(""), taille=2.0)


def _ajouter_champ(paragraphe: Any, instruction: str, texte_defaut: str, *, taille: float, couleur: str) -> None:
    run_begin = paragraphe.add_run()
    _styliser_run(run_begin, taille=taille, couleur=couleur)
    debut = OxmlElement("w:fldChar")
    debut.set(qn("w:fldCharType"), "begin")
    run_begin._r.append(debut)

    run_instr = paragraphe.add_run()
    instruction_el = OxmlElement("w:instrText")
    instruction_el.set(qn("xml:space"), "preserve")
    instruction_el.text = f" {instruction} "
    run_instr._r.append(instruction_el)

    run_sep = paragraphe.add_run()
    _styliser_run(run_sep, taille=taille, couleur=couleur)
    separateur = OxmlElement("w:fldChar")
    separateur.set(qn("w:fldCharType"), "separate")
    run_sep._r.append(separateur)
    texte_el = OxmlElement("w:t")
    texte_el.text = texte_defaut
    run_sep._r.append(texte_el)

    run_end = paragraphe.add_run()
    _styliser_run(run_end, taille=taille, couleur=couleur)
    fin = OxmlElement("w:fldChar")
    fin.set(qn("w:fldCharType"), "end")
    run_end._r.append(fin)


# ---------------------------------------------------------------------------
# Mise en page et styles
# ---------------------------------------------------------------------------


def _configurer_page_et_styles(doc: Any) -> None:
    section = doc.sections[0]
    section.page_width = Cm(21.0)
    section.page_height = Cm(29.7)
    section.left_margin = Cm(1.9)
    section.right_margin = Cm(1.9)
    section.top_margin = Cm(1.8)
    section.bottom_margin = Cm(1.7)
    section.header_distance = Cm(0.8)
    section.footer_distance = Cm(0.8)

    normal = doc.styles["Normal"]
    normal.font.name = POLICE
    normal.font.size = Pt(10.5)
    normal.font.color.rgb = RGBColor.from_string(COULEUR_TEXTE)
    normal.paragraph_format.space_after = Pt(4)
    normal.paragraph_format.line_spacing = 1.12

    for nom, taille, couleur, avant, apres in (
        ("Heading 1", 15.0, COULEUR_TEXTE, 14.0, 6.0),
        ("Heading 2", 12.0, COULEUR_BLEU_FONCE, 10.0, 4.0),
        ("Heading 3", 10.5, COULEUR_BLEU_FONCE, 8.0, 3.0),
    ):
        style = doc.styles[nom]
        style.font.name = POLICE
        style.font.size = Pt(taille)
        style.font.bold = True
        style.font.color.rgb = RGBColor.from_string(couleur)
        style.font.italic = False
        style.paragraph_format.space_before = Pt(avant)
        style.paragraph_format.space_after = Pt(apres)
        style.paragraph_format.keep_with_next = True


def _activer_mise_a_jour_champs(doc: Any) -> None:
    """Demande à Word de mettre à jour les champs PAGE / NUMPAGES à l'ouverture."""
    settings = doc.settings.element
    for ancien in settings.findall(qn("w:updateFields")):
        settings.remove(ancien)
    mise_a_jour = OxmlElement("w:updateFields")
    mise_a_jour.set(qn("w:val"), "true")
    settings.append(mise_a_jour)


def _configurer_entete_pied(doc: Any, horodatage: datetime) -> None:
    section = doc.sections[0]
    largeur = Cm(LARGEUR_CONTENU_CM)

    entete = section.header
    paragraphe = entete.paragraphs[0]
    paragraphe.paragraph_format.tab_stops.add_tab_stop(largeur, WD_TAB_ALIGNMENT.RIGHT)
    paragraphe.paragraph_format.space_after = Pt(2)
    _styliser_run(
        paragraphe.add_run("MEDAF / CAPM — Comparaison des titres A et B"),
        gras=True,
        taille=8.5,
        couleur=COULEUR_TEXTE,
    )
    paragraphe.add_run("\t")
    _styliser_run(
        paragraphe.add_run(
            f"Rapport modifiable · version {VERSION_APPLICATION} · {horodatage:%d/%m/%Y}"
        ),
        taille=8.0,
        couleur=COULEUR_MUTED,
    )
    _bordures_paragraphe(paragraphe, bas=(4, "CBD5E1"))

    pied = section.footer
    paragraphe_pied = pied.paragraphs[0]
    paragraphe_pied.paragraph_format.tab_stops.add_tab_stop(largeur, WD_TAB_ALIGNMENT.RIGHT)
    paragraphe_pied.paragraph_format.space_before = Pt(2)
    _styliser_run(
        paragraphe_pied.add_run(
            "Outil pédagogique — pas un conseil en investissement · ammc.ma"
        ),
        taille=8.0,
        couleur=COULEUR_MUTED,
    )
    paragraphe_pied.add_run("\t")
    _styliser_run(paragraphe_pied.add_run("Page "), taille=8.0, couleur=COULEUR_MUTED)
    _ajouter_champ(paragraphe_pied, "PAGE", "1", taille=8.0, couleur=COULEUR_MUTED)
    _styliser_run(paragraphe_pied.add_run(" / "), taille=8.0, couleur=COULEUR_MUTED)
    _ajouter_champ(paragraphe_pied, "NUMPAGES", "1", taille=8.0, couleur=COULEUR_MUTED)
    _bordures_paragraphe(paragraphe_pied, haut=(4, "CBD5E1"))


def _titre_section(doc: Any, texte: str, *, page_break_before: bool = False) -> Any:
    paragraphe = doc.add_heading(texte, level=1)
    if page_break_before:
        paragraphe.paragraph_format.page_break_before = True
    _bordures_paragraphe(paragraphe, bas=(6, "CBD5E1"))
    return paragraphe


def _sous_titre_section(doc: Any, texte: str) -> Any:
    return doc.add_heading(texte, level=2)


# ---------------------------------------------------------------------------
# Encadrés, cartes et tableaux
# ---------------------------------------------------------------------------


def _encadre(
    doc: Any,
    titre: str,
    corps: str,
    *,
    fond: str = "FEF3C7",
    bordure: str = "D97706",
    couleur_titre: str = COULEUR_AMBRE_FONCE,
    couleur_corps: str = COULEUR_TEXTE,
    taille: float = 9.5,
) -> None:
    table = doc.add_table(rows=1, cols=1)
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.autofit = False
    table.columns[0].width = Cm(LARGEUR_CONTENU_CM)
    cellule = table.cell(0, 0)
    cellule.width = Cm(LARGEUR_CONTENU_CM)
    _bordures_cellule(
        cellule,
        gauche={"sz": 24, "color": bordure},
        droite={"sz": 4, "color": "E2E8F0"},
        haut={"sz": 4, "color": "E2E8F0"},
        bas={"sz": 4, "color": "E2E8F0"},
    )
    _fond_cellule(cellule, fond)
    paragraphe = _para_cellule(cellule, interligne=1.12)
    _styliser_run(paragraphe.add_run(titre), gras=True, taille=taille, couleur=couleur_titre)
    if corps:
        _styliser_run(paragraphe.add_run(" " + corps), taille=taille, couleur=couleur_corps)
    _espace(doc, 5.0)


def _initialiser_tableau(
    doc: Any,
    entetes: Sequence[str],
    nb_lignes: int,
    largeurs_cm: Sequence[float],
    *,
    taille_entete: float = 9.0,
) -> Any:
    table = doc.add_table(rows=1 + nb_lignes, cols=len(entetes))
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.autofit = False
    _bordures_tableau(table, couleur="CBD5E1", taille=4)
    _marges_cellule_table(table, haut=55, bas=55, gauche=95, droite=95)
    for index, largeur in enumerate(largeurs_cm):
        table.columns[index].width = Cm(largeur)
    for ligne in table.rows:
        for index, largeur in enumerate(largeurs_cm):
            ligne.cells[index].width = Cm(largeur)
    for index, texte in enumerate(entetes):
        cellule = table.cell(0, index)
        _fond_cellule(cellule, COULEUR_BLEU_FONCE)
        cellule.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
        _texte_cellule(
            cellule,
            texte,
            gras=True,
            taille=taille_entete,
            couleur="FFFFFF",
            alignement=WD_ALIGN_PARAGRAPH.CENTER,
        )
    _empecher_coupure_ligne(table.rows[0], repeter_entete=True)
    return table


def _espacer_tableau(doc: Any, points: float = 5.0) -> None:
    _espace(doc, points)


def _tableau_cartes_actifs(doc: Any, resultat: CAPMResult) -> None:
    table = doc.add_table(rows=1, cols=3)
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.autofit = False
    _marges_cellule_table(table, haut=110, bas=110, gauche=150, droite=130)
    largeurs = (8.1, 1.0, 8.1)
    for index, largeur in enumerate(largeurs):
        table.columns[index].width = Cm(largeur)
    for index, largeur in enumerate(largeurs):
        table.cell(0, index).width = Cm(largeur)

    configurations = (
        (0, resultat.titre_a, "EFF6FF", COULEUR_BLEU, "1D4ED8"),
        (2, resultat.titre_b, "FFF7ED", COULEUR_ORANGE, "B45309"),
    )
    for index, actif, fond, accent, couleur_nom in configurations:
        cellule = table.cell(0, index)
        _bordures_cellule(
            cellule,
            gauche={"sz": 24, "color": accent},
            droite={"sz": 4, "color": "E2E8F0"},
            haut={"sz": 4, "color": "E2E8F0"},
            bas={"sz": 4, "color": "E2E8F0"},
        )
        _fond_cellule(cellule, fond)
        couleur_diag = COULEUR_DIAGNOSTIC[actif.diagnostic]

        p1 = _para_cellule(cellule, espace_apres=2)
        _styliser_run(p1.add_run(actif.libelle.upper()), gras=True, taille=10.0, couleur=couleur_nom)
        _styliser_run(
            p1.add_run("   " + actif.diagnostic.libelle.upper()),
            gras=True,
            taille=8.5,
            couleur=couleur_diag,
        )

        p2 = _para_cellule(cellule, espace_apres=3)
        _styliser_run(
            p2.add_run(f"α = {formater_points(actif.alpha)}"),
            gras=True,
            taille=18.0,
            couleur=couleur_diag,
        )

        p3 = _para_cellule(cellule, espace_apres=0, interligne=1.1)
        _styliser_run(
            p3.add_run(
                f"E(R) {formater_pourcentage(actif.rendement_attendu)}  ·  "
                f"Requis {formater_pourcentage(actif.rendement_requis)}  ·  "
                f"β {formater_beta(actif.beta)}  ·  Sharpe {formater_sharpe(actif.sharpe)}"
            ),
            taille=9.0,
            couleur="334155",
        )
    _espacer_tableau(doc, 6.0)


def _tableau_parametres(doc: Any, resultat: CAPMResult) -> None:
    lignes = (
        ("Taux sans risque Rf", formater_pourcentage(resultat.rf)),
        ("Rendement attendu du marché E(R_M)", formater_pourcentage(resultat.marche.rendement_attendu)),
        ("Prime de marché E(R_M) − Rf", formater_points(resultat.marche.prime_marche)),
        ("Volatilité du marché σ_M", formater_pourcentage(resultat.marche.ecart_type)),
        (
            "Variance du marché Var(R_M)",
            f"{formater_nombre(resultat.marche.variance, 6)} (décimal²)",
        ),
        (
            "Somme des probabilités ΣP",
            f"{formater_probabilite(resultat.somme_probabilites)} "
            f"(écart {formater_nombre(resultat.somme_probabilites - 1.0, 4, signe=True)} ; "
            f"tolérance ± {formater_nombre(resultat.tolerance_somme_p, 4)})",
        ),
        (
            "Seuil de diagnostic alpha",
            f"± {formater_points(abs(resultat.seuil_alpha), signe=False)} "
            "(alpha > +seuil : sous-évalué ; alpha < −seuil : surévalué)",
        ),
        ("Méthode des moments", "Pondération par les probabilités P, sans correction n−1"),
    )
    table = _initialiser_tableau(doc, ("Paramètre", "Valeur"), len(lignes), (6.3, 10.9))
    for indice, (libelle, valeur) in enumerate(lignes, start=1):
        ligne = table.rows[indice]
        _empecher_coupure_ligne(ligne)
        fond = "F8FAFC" if indice % 2 == 0 else "FFFFFF"
        for cellule in ligne.cells:
            _fond_cellule(cellule, fond)
            cellule.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
        _texte_cellule(ligne.cells[0], libelle, gras=True, taille=9.0)
        _texte_cellule(ligne.cells[1], valeur, taille=9.0)
    _espacer_tableau(doc, 5.0)


def _tableau_scenarios(doc: Any, resultat: CAPMResult) -> None:
    nombre = len(resultat.scenarios)
    table = _initialiser_tableau(
        doc,
        ("Scénario", "P", "R_M", "R_A", "R_B"),
        nombre + 1,
        (4.4, 2.6, 3.4, 3.4, 3.4),
    )
    alignements = (
        WD_ALIGN_PARAGRAPH.LEFT,
        WD_ALIGN_PARAGRAPH.CENTER,
        WD_ALIGN_PARAGRAPH.RIGHT,
        WD_ALIGN_PARAGRAPH.RIGHT,
        WD_ALIGN_PARAGRAPH.RIGHT,
    )
    for indice, scenario in enumerate(resultat.scenarios, start=1):
        ligne = table.rows[indice]
        _empecher_coupure_ligne(ligne)
        fond = "F8FAFC" if indice % 2 == 0 else "FFFFFF"
        valeurs = (
            scenario.nom,
            formater_probabilite(scenario.probabilite),
            formater_pourcentage(scenario.r_marche),
            formater_pourcentage(scenario.r_a),
            formater_pourcentage(scenario.r_b),
        )
        for colonne, (valeur, alignement) in enumerate(zip(valeurs, alignements)):
            cellule = ligne.cells[colonne]
            cellule.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
            _fond_cellule(cellule, fond)
            _texte_cellule(
                cellule,
                valeur,
                gras=(colonne == 0),
                taille=9.0,
                alignement=alignement,
            )

    ligne_total = table.rows[nombre + 1]
    _empecher_coupure_ligne(ligne_total)
    total = (
        "ΣP (contrôle)",
        formater_probabilite(resultat.somme_probabilites),
        "—",
        "—",
        "—",
    )
    for colonne, (valeur, alignement) in enumerate(zip(total, alignements)):
        cellule = ligne_total.cells[colonne]
        _fond_cellule(cellule, "F1F5F9")
        cellule.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
        _texte_cellule(cellule, valeur, gras=True, taille=9.0, alignement=alignement)
    _espacer_tableau(doc, 5.0)


def _tableau_formules(doc: Any) -> None:
    formules = formules_reference()
    table = _initialiser_tableau(doc, ("Grandeur", "Formule appliquée"), len(formules), (4.2, 13.0))
    for indice, (libelle, expression) in enumerate(formules, start=1):
        ligne = table.rows[indice]
        _empecher_coupure_ligne(ligne)
        fond = "F8FAFC" if indice % 2 == 0 else "FFFFFF"
        for cellule in ligne.cells:
            _fond_cellule(cellule, fond)
            cellule.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
        _texte_cellule(ligne.cells[0], libelle, gras=True, taille=9.0)
        _texte_cellule(ligne.cells[1], expression, taille=9.0)
    _espacer_tableau(doc, 5.0)


def _tableau_resultats(doc: Any, resultat: CAPMResult) -> None:
    a, b = resultat.titre_a, resultat.titre_b
    lignes: list[tuple[str, str, str, str, str, str | None, str | None]] = [
        (
            "Rendement attendu E(R)",
            formater_pourcentage(a.rendement_attendu),
            formater_pourcentage(b.rendement_attendu),
            formater_pourcentage(a.rendement_attendu - b.rendement_attendu, signe=True),
            "%",
            None,
            None,
        ),
        (
            "Variance Var(R)",
            formater_nombre(a.variance, 6),
            formater_nombre(b.variance, 6),
            formater_nombre(a.variance - b.variance, 6, signe=True),
            "décimal²",
            None,
            None,
        ),
        (
            "Volatilité σ(R)",
            formater_pourcentage(a.ecart_type),
            formater_pourcentage(b.ecart_type),
            formater_pourcentage(a.ecart_type - b.ecart_type, signe=True),
            "%",
            None,
            None,
        ),
        (
            "Covariance Cov(R_i, R_M)",
            formater_nombre(a.covariance_marche, 6),
            formater_nombre(b.covariance_marche, 6),
            formater_nombre(a.covariance_marche - b.covariance_marche, 6, signe=True),
            "décimal²",
            None,
            None,
        ),
        (
            "Bêta β",
            formater_beta(a.beta),
            formater_beta(b.beta),
            formater_beta(resultat.ecart_beta, signe=True),
            "sans unité",
            None,
            None,
        ),
        (
            "Rendement requis (MEDAF)",
            formater_pourcentage(a.rendement_requis),
            formater_pourcentage(b.rendement_requis),
            formater_pourcentage(a.rendement_requis - b.rendement_requis, signe=True),
            "%",
            None,
            None,
        ),
        (
            "Alpha de Jensen",
            formater_points(a.alpha),
            formater_points(b.alpha),
            formater_points(resultat.ecart_alpha),
            "points de % (pt)",
            COULEUR_DIAGNOSTIC[a.diagnostic],
            COULEUR_DIAGNOSTIC[b.diagnostic],
        ),
        (
            "Ratio de Sharpe",
            formater_sharpe(a.sharpe),
            formater_sharpe(b.sharpe),
            formater_nombre(resultat.ecart_sharpe, 3, signe=True)
            if resultat.ecart_sharpe is not None
            else "n.d.",
            "sans unité",
            None,
            None,
        ),
        (
            "Diagnostic",
            a.diagnostic.libelle,
            b.diagnostic.libelle,
            "—",
            f"seuil ± {formater_points(abs(resultat.seuil_alpha), signe=False)}",
            COULEUR_DIAGNOSTIC[a.diagnostic],
            COULEUR_DIAGNOSTIC[b.diagnostic],
        ),
    ]
    table = _initialiser_tableau(
        doc,
        ("Indicateur", "Titre A", "Titre B", "Écart (A − B)", "Unité"),
        len(lignes),
        (4.6, 3.1, 3.1, 3.1, 3.3),
    )
    for indice, (libelle, valeur_a, valeur_b, ecart, unite, couleur_a, couleur_b) in enumerate(
        lignes, start=1
    ):
        ligne = table.rows[indice]
        _empecher_coupure_ligne(ligne)
        fond = "F8FAFC" if indice % 2 == 0 else "FFFFFF"
        for cellule in ligne.cells:
            _fond_cellule(cellule, fond)
            cellule.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
        est_diagnostic = libelle == "Diagnostic"
        _texte_cellule(ligne.cells[0], libelle, gras=True, taille=9.0)
        _texte_cellule(
            ligne.cells[1],
            valeur_a,
            gras=(couleur_a is not None),
            taille=9.0,
            couleur=couleur_a or COULEUR_TEXTE,
            alignement=WD_ALIGN_PARAGRAPH.RIGHT,
        )
        _texte_cellule(
            ligne.cells[2],
            valeur_b,
            gras=(couleur_b is not None),
            taille=9.0,
            couleur=couleur_b or COULEUR_TEXTE,
            alignement=WD_ALIGN_PARAGRAPH.RIGHT,
        )
        _texte_cellule(
            ligne.cells[3],
            ecart,
            gras=True,
            taille=9.0,
            alignement=WD_ALIGN_PARAGRAPH.CENTER if est_diagnostic else WD_ALIGN_PARAGRAPH.RIGHT,
        )
        _texte_cellule(
            ligne.cells[4],
            unite,
            taille=8.5,
            couleur=COULEUR_MUTED,
            italique=not est_diagnostic,
            alignement=WD_ALIGN_PARAGRAPH.CENTER if est_diagnostic else WD_ALIGN_PARAGRAPH.LEFT,
        )
    _espacer_tableau(doc, 5.0)


def _ajouter_image(doc: Any, png: bytes, largeur_cm: float, alt: str, nom: str) -> None:
    paragraphe = doc.add_paragraph()
    paragraphe.alignment = WD_ALIGN_PARAGRAPH.CENTER
    paragraphe.paragraph_format.space_before = Pt(2)
    paragraphe.paragraph_format.space_after = Pt(2)
    paragraphe.paragraph_format.keep_with_next = True
    run = paragraphe.add_run()
    forme = run.add_picture(BytesIO(png), width=Cm(largeur_cm))
    doc_pr = forme._inline.docPr
    doc_pr.set("descr", alt)
    doc_pr.set("title", nom)
    doc_pr.set("name", nom)


def _legende(doc: Any, texte: str) -> None:
    paragraphe = doc.add_paragraph()
    paragraphe.alignment = WD_ALIGN_PARAGRAPH.CENTER
    paragraphe.paragraph_format.space_before = Pt(0)
    paragraphe.paragraph_format.space_after = Pt(8)
    _styliser_run(paragraphe.add_run(texte), taille=8.5, couleur=COULEUR_MUTED, italique=True)


def _ajouter_limites(doc: Any, resultat: CAPMResult, metadonnees: MetadonneesExport) -> None:
    for libelle, texte in limites_et_avertissements(resultat, metadonnees):
        paragraphe = doc.add_paragraph(style="List Bullet")
        paragraphe.paragraph_format.space_after = Pt(3)
        paragraphe.paragraph_format.line_spacing = 1.1
        _styliser_run(paragraphe.add_run(libelle), gras=True, taille=9.5, couleur=COULEUR_TEXTE)
        _styliser_run(paragraphe.add_run(" : " + texte), taille=9.5, couleur=COULEUR_TEXTE)
    _espace(doc, 4.0)


def _ajouter_tracabilite(
    doc: Any,
    resultat: CAPMResult,
    metadonnees: MetadonneesExport,
    horodatage: datetime,
    empreinte: str,
) -> None:
    lignes = list(lignes_source(metadonnees))
    lignes.extend(
        [
            ("Date de génération (ISO 8601)", formater_horodatage(horodatage)),
            ("Version de l'application", VERSION_APPLICATION),
            ("Empreinte SHA-256 des hypothèses", empreinte),
            (
                "Format",
                "Document Word modifiable (.docx), sans protection ; images PNG intégrées.",
            ),
        ]
    )
    table = _initialiser_tableau(doc, ("Élément de traçabilité", "Valeur"), len(lignes), (5.4, 11.8), taille_entete=8.5)
    for indice, (libelle, valeur) in enumerate(lignes, start=1):
        ligne = table.rows[indice]
        _empecher_coupure_ligne(ligne)
        fond = "F8FAFC" if indice % 2 == 0 else "FFFFFF"
        for cellule in ligne.cells:
            _fond_cellule(cellule, fond)
            cellule.vertical_alignment = WD_ALIGN_VERTICAL.TOP
        _texte_cellule(ligne.cells[0], libelle, gras=True, taille=8.5)
        paragraphe = _para_cellule(ligne.cells[1], interligne=1.05)
        _styliser_run(
            paragraphe.add_run(valeur),
            taille=8.0 if libelle.startswith("Empreinte") else 8.5,
            couleur=COULEUR_TEXTE,
        )
    _espacer_tableau(doc, 4.0)


# ---------------------------------------------------------------------------
# API publique
# ---------------------------------------------------------------------------


def exporter_word(
    resultat: CAPMResult,
    *,
    metadonnees: MetadonneesExport | None = None,
    horodatage: datetime | None = None,
) -> bytes:
    """Génère le rapport Word modifiable et retourne son contenu binaire."""
    if not isinstance(resultat, CAPMResult):
        raise TypeError("resultat doit être un CAPMResult.")
    date_generation = normaliser_horodatage(horodatage)
    if metadonnees is None:
        metadonnees = metadonnees_scenarios(resultat)
    if not isinstance(metadonnees, MetadonneesExport):
        raise TypeError("metadonnees doit être un MetadonneesExport ou None.")
    empreinte = empreinte_hypotheses(resultat)

    doc = Document()
    _configurer_page_et_styles(doc)
    _configurer_entete_pied(doc, date_generation)
    _activer_mise_a_jour_champs(doc)

    # --- En-tête du document ---
    paragraphe_titre = doc.add_paragraph()
    paragraphe_titre.paragraph_format.space_before = Pt(6)
    paragraphe_titre.paragraph_format.space_after = Pt(2)
    _styliser_run(
        paragraphe_titre.add_run("Analyse MEDAF / CAPM"),
        gras=True,
        taille=23.0,
        couleur=COULEUR_TEXTE,
    )
    paragraphe_sous_titre = doc.add_paragraph()
    paragraphe_sous_titre.paragraph_format.space_after = Pt(3)
    _styliser_run(
        paragraphe_sous_titre.add_run(
            "Comparaison des titres A et B — scénarios, droite SML et alpha de Jensen"
        ),
        gras=True,
        taille=12.0,
        couleur=COULEUR_BLEU,
    )
    paragraphe_meta = doc.add_paragraph()
    paragraphe_meta.paragraph_format.space_after = Pt(10)
    _styliser_run(
        paragraphe_meta.add_run(
            f"Rapport modifiable · version {VERSION_APPLICATION} · généré le "
            f"{formater_horodatage(date_generation)}"
        ),
        taille=9.0,
        couleur=COULEUR_MUTED,
    )

    _encadre(
        doc,
        MENTION_NON_CONSEIL,
        f"{MENTION_AMMC} Les résultats dépendent entièrement des hypothèses retenues et ne "
        "constituent ni une recommandation ni une garantie de performance.",
    )

    # --- Cartes KPI ---
    _tableau_cartes_actifs(doc, resultat)

    # --- Synthèse exécutive ---
    _titre_section(doc, "1. Synthèse exécutive")
    for indice, paragraphe_synthese in enumerate(paragraphes_synthese(resultat), start=1):
        paragraphe = doc.add_paragraph()
        paragraphe.paragraph_format.space_after = Pt(5)
        paragraphe.paragraph_format.line_spacing = 1.14
        _styliser_run(paragraphe.add_run(paragraphe_synthese), taille=10.5, couleur=COULEUR_TEXTE)

    # --- Hypothèses et méthode ---
    _titre_section(doc, "2. Hypothèses et méthodologie")
    _sous_titre_section(doc, "Paramètres du marché")
    _tableau_parametres(doc, resultat)
    _sous_titre_section(doc, "Scénarios retenus")
    _tableau_scenarios(doc, resultat)
    note = doc.add_paragraph()
    note.paragraph_format.space_after = Pt(2)
    _styliser_run(
        note.add_run(
            "P est une probabilité en fraction (0,30 = 30 %). Les probabilités acceptées sont utilisées "
            "telles quelles, sans renormalisation automatique ; la somme est contrôlée dans la tolérance "
            f"± {formater_nombre(resultat.tolerance_somme_p, 4)}."
        ),
        taille=8.5,
        couleur=COULEUR_MUTED,
        italique=True,
    )
    _sous_titre_section(doc, "Formules appliquées")
    _tableau_formules(doc)

    # --- Résultats ---
    _titre_section(doc, "3. Résultats comparatifs")
    _tableau_resultats(doc, resultat)
    note_resultats = doc.add_paragraph()
    note_resultats.paragraph_format.space_after = Pt(2)
    _styliser_run(
        note_resultats.add_run(
            "Les valeurs de ce rapport sont produites par le même moteur de calcul que l'écran et le "
            "classeur Excel ; le formatage français (virgule décimale, espace insécable, signe moins "
            "typographique) est partagé."
        ),
        taille=8.5,
        couleur=COULEUR_MUTED,
        italique=True,
    )

    # --- Graphiques ---
    _titre_section(doc, "4. Graphiques", page_break_before=True)
    _sous_titre_section(doc, "Droite de marché (SML)")
    png_sml = image_sml_png(resultat)
    alt_sml = (
        f"Droite SML avec Rf = {formater_pourcentage(resultat.rf)}, marché M à "
        f"E(R_M) = {formater_pourcentage(resultat.marche.rendement_attendu)}, titres A et B, "
        "rendements requis et écarts d'alpha."
    )
    _ajouter_image(doc, png_sml, LARGEUR_IMAGES_CM, alt_sml, "Figure 1 — Droite de marché (SML)")
    _legende(
        doc,
        "Figure 1 — Droite de marché (SML) : Rf, marché M, titres A et B, rendements requis "
        "et alpha de Jensen.",
    )
    _sous_titre_section(doc, "Rendement attendu vs rendement requis")
    png_barres = image_barres_png(resultat)
    alt_barres = (
        f"Barres groupées comparant le rendement attendu et le rendement requis pour les titres A "
        f"(alpha {formater_points(resultat.titre_a.alpha)}) et B (alpha {formater_points(resultat.titre_b.alpha)})."
    )
    _ajouter_image(doc, png_barres, LARGEUR_IMAGES_CM, alt_barres, "Figure 2 — Attendu vs requis")
    _legende(
        doc,
        "Figure 2 — Rendement attendu vs rendement requis par titre ; l'écart affiché est l'alpha "
        "de Jensen en points de pourcentage.",
    )

    # --- Limites et avertissement ---
    _titre_section(doc, "5. Limites et avertissement")
    _ajouter_limites(doc, resultat, metadonnees)

    # --- Traçabilité ---
    _sous_titre_section(doc, "Sources et traçabilité")
    _ajouter_tracabilite(doc, resultat, metadonnees, date_generation, empreinte)

    paragraphe_fin = doc.add_paragraph()
    paragraphe_fin.alignment = WD_ALIGN_PARAGRAPH.CENTER
    paragraphe_fin.paragraph_format.space_before = Pt(6)
    _styliser_run(
        paragraphe_fin.add_run(
            "Fin du rapport — outil pédagogique, pas un conseil en investissement · ammc.ma"
        ),
        taille=8.0,
        couleur=COULEUR_MUTED,
        italique=True,
    )

    # --- Propriétés du document ---
    proprietes = doc.core_properties
    proprietes.author = "Application MEDAF/CAPM"
    proprietes.last_modified_by = "Application MEDAF/CAPM"
    proprietes.title = "Analyse MEDAF / CAPM — Comparaison des titres A et B"
    proprietes.subject = "Rapport modifiable : hypothèses, résultats, SML, limites et traçabilité"
    proprietes.comments = f"{MENTION_NON_CONSEIL} {MENTION_AMMC} Version {VERSION_APPLICATION}."
    proprietes.keywords = "MEDAF; CAPM; alpha de Jensen; SML; bêta; scénarios"
    proprietes.category = "Rapport pédagogique"
    proprietes.created = horodatage_naif_utc(date_generation)
    proprietes.modified = horodatage_naif_utc(date_generation)

    tampon = BytesIO()
    doc.save(tampon)
    return tampon.getvalue()
