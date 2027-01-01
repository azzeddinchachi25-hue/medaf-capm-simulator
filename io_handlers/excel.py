"""Export Excel ``.xlsx`` avec formules actives (mode Scénarios).

Le classeur contient quatre onglets :

* ``Hypotheses_A_B`` : Rf, tolérances et scénarios (cellules jaunes modifiables) ;
* ``Resultats_CAPM`` : marché et comparatif A/B, entièrement recalculé par
  formules à partir de ``Hypotheses_A_B`` ;
* ``Sensibilite`` : grille d'alpha Rf x prime, dont les bornes, le pas et les
  axes sont des formules modifiables ;
* ``Audit`` : source, horodatage, empreinte SHA-256, paramètres, formules,
  limites et mentions.

Seul le format ``.xlsx`` est produit. Les montants sont stockés en décimal
(0,05 = 5 %) et affichés en pourcentage ; l'alpha est affiché en points de
pourcentage (pt), converti par formule depuis les rendements décimaux.
"""

from __future__ import annotations

import math
from datetime import datetime
from io import BytesIO
from typing import Any

from openpyxl import Workbook
from openpyxl.formatting.rule import ColorScaleRule, FormulaRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation
from openpyxl.worksheet.worksheet import Worksheet

from core import (
    CAPMResult,
    Diagnostic,
    MetriquesActif,
    ParametresSensibilite,
    VERSION_APPLICATION,
    formater_beta,
    formater_nombre,
    formater_points,
    formater_pourcentage,
    formater_probabilite,
    formater_sharpe,
    parametres_sensibilite_par_defaut,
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
)

FEUILLE_HYPOTHESES = "Hypotheses_A_B"
FEUILLE_RESULTATS = "Resultats_CAPM"
FEUILLE_SENSIBILITE = "Sensibilite"
FEUILLE_AUDIT = "Audit"

POLICE = "Calibri"
COULEUR_TEXTE = "0F172A"
COULEUR_MUTED = "475569"
COULEUR_SECTION = "1E3A8A"
COULEUR_VERT = "0B7A53"
COULEUR_ROUGE = "B42318"
COULEUR_ORANGE = "D97706"

FMT_POURCENTAGE = "0.00%"
FMT_POURCENTAGE_SIGNE = "+0.00%;-0.00%;0.00%"
FMT_PROBABILITE = "0.0000"
FMT_PROBABILITE_SIGNE = "+0.0000;-0.0000;0.0000"
FMT_BETA = "0.000"
FMT_BETA_SIGNE = "+0.000;-0.000;0.000"
FMT_VARIANCE = "0.000000"
FMT_SHARPE = "0.000"
FMT_SHARPE_SIGNE = "+0.000;-0.000;0.000"
FMT_ALPHA_PT = '+0.00" pt";-0.00" pt";0.00" pt"'
FMT_ENTIER = "0"

_FOND_TITRE = PatternFill("solid", fgColor="0F172A")
_FOND_SOUS_TITRE = PatternFill("solid", fgColor="F1F5F9")
_FOND_SECTION = PatternFill("solid", fgColor=COULEUR_SECTION)
_FOND_ENTETE = PatternFill("solid", fgColor="E2E8F0")
_FOND_INPUT = PatternFill("solid", fgColor="FEF9C3")
_FOND_LECTURE = PatternFill("solid", fgColor="F8FAFC")
_FOND_BLANC = PatternFill("solid", fgColor="FFFFFF")
_FOND_A_TITRE = PatternFill("solid", fgColor="2563EB")
_FOND_B_TITRE = PatternFill("solid", fgColor=COULEUR_ORANGE)

_POLICE_TITRE = Font(name=POLICE, size=14, bold=True, color="FFFFFF")
_POLICE_SOUS_TITRE = Font(name=POLICE, size=10, italic=True, color=COULEUR_MUTED)
_POLICE_SECTION = Font(name=POLICE, size=11, bold=True, color="FFFFFF")
_POLICE_ENTETE = Font(name=POLICE, size=10.5, bold=True, color=COULEUR_TEXTE)
_POLICE_NORMALE = Font(name=POLICE, size=10.5, color=COULEUR_TEXTE)
_POLICE_GRAS = Font(name=POLICE, size=10.5, bold=True, color=COULEUR_TEXTE)
_POLICE_PETITE_ITALIQUE = Font(name=POLICE, size=10, italic=True, color=COULEUR_MUTED)

_BORD_FIN = Side(style="thin", color="CBD5E1")
_BORDURE = Border(left=_BORD_FIN, right=_BORD_FIN, top=_BORD_FIN, bottom=_BORD_FIN)
_BORDURE_EPAISSE = Border(
    left=Side(style="thin", color="CBD5E1"),
    right=Side(style="thin", color="CBD5E1"),
    top=Side(style="thin", color="CBD5E1"),
    bottom=Side(style="medium", color="64748B"),
)


# ---------------------------------------------------------------------------
# Aides de mise en forme
# ---------------------------------------------------------------------------


def _styliser_plage(
    ws: Worksheet,
    ligne1: int,
    col1: int,
    ligne2: int,
    col2: int,
    *,
    police: Font | None = None,
    remplissage: PatternFill | None = None,
    alignement: Alignment | None = None,
    bordure: Border | None = None,
) -> None:
    for ligne in range(ligne1, ligne2 + 1):
        for colonne in range(col1, col2 + 1):
            cellule = ws.cell(ligne, colonne)
            if police is not None:
                cellule.font = police
            if remplissage is not None:
                cellule.fill = remplissage
            if alignement is not None:
                cellule.alignment = alignement
            if bordure is not None:
                cellule.border = bordure


def _fusionner(
    ws: Worksheet,
    ligne1: int,
    col1: int,
    ligne2: int,
    col2: int,
    valeur: Any = None,
    *,
    police: Font | None = None,
    remplissage: PatternFill | None = None,
    alignement: Alignment | None = None,
    bordure: Border | None = None,
    format_nombre: str | None = None,
) -> Any:
    if ligne1 != ligne2 or col1 != col2:
        ws.merge_cells(
            start_row=ligne1, start_column=col1, end_row=ligne2, end_column=col2
        )
    _styliser_plage(
        ws,
        ligne1,
        col1,
        ligne2,
        col2,
        police=police,
        remplissage=remplissage,
        alignement=alignement,
        bordure=bordure,
    )
    cellule = ws.cell(ligne1, col1)
    if valeur is not None:
        cellule.value = valeur
    if format_nombre is not None:
        cellule.number_format = format_nombre
    return cellule


def _en_tete_feuille(ws: Worksheet, titre: str, sous_titre: str, derniere_col: int) -> None:
    ws.sheet_view.showGridLines = False
    _fusionner(
        ws,
        1,
        1,
        1,
        derniere_col,
        titre,
        police=_POLICE_TITRE,
        remplissage=_FOND_TITRE,
        alignement=Alignment(horizontal="left", vertical="center", indent=1),
    )
    ws.row_dimensions[1].height = 28
    _fusionner(
        ws,
        2,
        1,
        2,
        derniere_col,
        sous_titre,
        police=_POLICE_SOUS_TITRE,
        remplissage=_FOND_SOUS_TITRE,
        alignement=Alignment(horizontal="left", vertical="center", wrap_text=True, indent=1),
    )
    ws.row_dimensions[2].height = 30


def _section(ws: Worksheet, ligne: int, texte: str, derniere_col: int, *, couleur: PatternFill | None = None) -> None:
    _fusionner(
        ws,
        ligne,
        1,
        ligne,
        derniere_col,
        texte,
        police=_POLICE_SECTION,
        remplissage=couleur or _FOND_SECTION,
        alignement=Alignment(horizontal="left", vertical="center", indent=1),
    )
    ws.row_dimensions[ligne].height = 22


def _ecrire(
    ws: Worksheet,
    ligne: int,
    colonne: int,
    valeur: Any,
    *,
    format_nombre: str | None = None,
    police: Font | None = None,
    remplissage: PatternFill | None = None,
    alignement: Alignment | None = None,
    bordure: Border | None = _BORDURE,
) -> Any:
    cellule = ws.cell(ligne, colonne, valeur)
    cellule.font = police or _POLICE_NORMALE
    if remplissage is not None:
        cellule.fill = remplissage
    if bordure is not None:
        cellule.border = bordure
    if format_nombre is not None:
        cellule.number_format = format_nombre
    cellule.alignment = alignement or Alignment(vertical="center")
    return cellule


def _entetes_tableau(ws: Worksheet, ligne: int, libelles: tuple[str, ...]) -> None:
    for colonne, libelle in enumerate(libelles, start=1):
        _ecrire(
            ws,
            ligne,
            colonne,
            libelle,
            police=_POLICE_ENTETE,
            remplissage=_FOND_ENTETE,
            alignement=Alignment(horizontal="center", vertical="center", wrap_text=True),
            bordure=_BORDURE_EPAISSE,
        )
    ws.row_dimensions[ligne].height = 28


def _note(ws: Worksheet, ligne: int, texte: str, derniere_col: int, *, hauteur: float = 18.0) -> None:
    _fusionner(
        ws,
        ligne,
        1,
        ligne,
        derniere_col,
        texte,
        police=_POLICE_PETITE_ITALIQUE,
        alignement=Alignment(horizontal="left", vertical="center", wrap_text=True, indent=1),
    )
    ws.row_dimensions[ligne].height = hauteur


def _configurer_impression(ws: Worksheet, *, paysage: bool = False) -> None:
    ws.page_setup.orientation = "landscape" if paysage else "portrait"
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 0
    ws.sheet_properties.pageSetUpPr.fitToPage = True


# ---------------------------------------------------------------------------
# Feuille Hypotheses_A_B
# ---------------------------------------------------------------------------


def _construire_hypotheses(ws: Worksheet, resultat: CAPMResult) -> dict[str, Any]:
    nombre = len(resultat.scenarios)
    premiere_donnee = 11
    fin_donnees = 10 + nombre
    ligne_somme = fin_donnees + 2
    ligne_ecart = ligne_somme + 1
    ligne_controle = ligne_somme + 2
    ligne_note = ligne_controle + 2

    _en_tete_feuille(
        ws,
        "MEDAF / CAPM — Hypothèses A vs B",
        "Mode Scénarios : les cellules jaunes sont modifiables ; les onglets "
        "Resultats_CAPM et Sensibilite se recalculent par formules actives. "
        "Traçabilité : onglet Audit.",
        5,
    )
    _fusionner(
        ws,
        3,
        1,
        3,
        5,
        "Cellules jaunes = hypothèses modifiables ; les autres cellules sont calculées ou descriptives.",
        police=Font(name=POLICE, size=10, italic=True, color="92400E"),
        remplissage=_FOND_INPUT,
        alignement=Alignment(horizontal="left", vertical="center", indent=1),
    )
    ws.row_dimensions[3].height = 18

    _section(ws, 4, "Paramètres", 5)
    parametres = (
        (5, "Taux sans risque Rf", resultat.rf, FMT_POURCENTAGE, "Décimal ; affiché en pourcentage (0,05 = 5 %)."),
        (6, "Tolérance sur ΣP", resultat.tolerance_somme_p, FMT_PROBABILITE, "Contrôle |ΣP − 1| ≤ tolérance."),
        (7, "Seuil de diagnostic alpha", resultat.seuil_alpha, "0.0000", "Décimal ; 0,001 = 0,10 point de pourcentage."),
    )
    for ligne, libelle, valeur, format_nombre, commentaire in parametres:
        _ecrire(ws, ligne, 1, libelle, police=_POLICE_GRAS, remplissage=_FOND_LECTURE)
        _ecrire(
            ws,
            ligne,
            2,
            float(valeur),
            format_nombre=format_nombre,
            police=_POLICE_GRAS,
            remplissage=_FOND_INPUT,
            alignement=Alignment(horizontal="center", vertical="center"),
        )
        _fusionner(
            ws,
            ligne,
            3,
            ligne,
            5,
            commentaire,
            police=_POLICE_PETITE_ITALIQUE,
            alignement=Alignment(horizontal="left", vertical="center", wrap_text=True, indent=1),
        )
        ws.row_dimensions[ligne].height = 20

    _section(ws, 9, "Scénarios (marché commun à A et B)", 5)
    _entetes_tableau(ws, 10, ("Scénario", "P (fraction)", "R_M", "R_A", "R_B"))
    for indice, scenario in enumerate(resultat.scenarios, start=1):
        ligne = 10 + indice
        _ecrire(ws, ligne, 1, scenario.nom, police=_POLICE_GRAS, remplissage=_FOND_BLANC)
        _ecrire(
            ws,
            ligne,
            2,
            float(scenario.probabilite),
            format_nombre=FMT_PROBABILITE,
            remplissage=_FOND_INPUT,
            alignement=Alignment(horizontal="center", vertical="center"),
        )
        for colonne, valeur in ((3, scenario.r_marche), (4, scenario.r_a), (5, scenario.r_b)):
            _ecrire(
                ws,
                ligne,
                colonne,
                float(valeur),
                format_nombre=FMT_POURCENTAGE,
                remplissage=_FOND_INPUT,
                alignement=Alignment(horizontal="center", vertical="center"),
            )
        ws.row_dimensions[ligne].height = 20

    # Contrôles de somme des probabilités
    _ecrire(ws, ligne_somme, 1, "ΣP — somme des probabilités", police=_POLICE_GRAS, remplissage=_FOND_LECTURE)
    _ecrire(
        ws,
        ligne_somme,
        2,
        f"=SUM(B{premiere_donnee}:B{fin_donnees})",
        format_nombre=FMT_PROBABILITE,
        police=_POLICE_GRAS,
        remplissage=_FOND_LECTURE,
        alignement=Alignment(horizontal="center", vertical="center"),
    )
    _fusionner(
        ws,
        ligne_somme,
        3,
        ligne_somme,
        5,
        "Utilisée telle quelle dans les formules (aucune renormalisation automatique).",
        police=_POLICE_PETITE_ITALIQUE,
        alignement=Alignment(horizontal="left", vertical="center", wrap_text=True, indent=1),
    )
    ws.row_dimensions[ligne_somme].height = 20

    _ecrire(ws, ligne_ecart, 1, "Écart ΣP − 1", police=_POLICE_GRAS, remplissage=_FOND_LECTURE)
    _ecrire(
        ws,
        ligne_ecart,
        2,
        f"=B{ligne_somme}-1",
        format_nombre=FMT_PROBABILITE_SIGNE,
        police=_POLICE_GRAS,
        remplissage=_FOND_LECTURE,
        alignement=Alignment(horizontal="center", vertical="center"),
    )
    _fusionner(
        ws,
        ligne_ecart,
        3,
        ligne_ecart,
        5,
        "Doit rester dans la tolérance fixée en B6.",
        police=_POLICE_PETITE_ITALIQUE,
        alignement=Alignment(horizontal="left", vertical="center", wrap_text=True, indent=1),
    )
    ws.row_dimensions[ligne_ecart].height = 20

    _ecrire(
        ws,
        ligne_controle,
        1,
        "Contrôle ΣP (|ΣP − 1| ≤ tolérance)",
        police=_POLICE_GRAS,
        remplissage=_FOND_LECTURE,
    )
    formule_controle = (
        f'=IF(ABS(B{ligne_somme}-1)<=B6+0.000000000001,'
        '"OK — dans la tolérance","ALERTE — corrigez ou normalisez les P")'
    )
    _fusionner(
        ws,
        ligne_controle,
        2,
        ligne_controle,
        5,
        formule_controle,
        police=_POLICE_GRAS,
        remplissage=_FOND_LECTURE,
        alignement=Alignment(horizontal="left", vertical="center", indent=1),
    )
    ws.row_dimensions[ligne_controle].height = 20

    _note(
        ws,
        ligne_note,
        "P est une fraction entre 0 et 1 (jamais en pourcentage) ; Rf et rendements sont en décimal et "
        "affichés en pourcentage. Pour ajouter des scénarios, insérez des lignes à l'intérieur de la plage "
        f"B{premiere_donnee}:E{fin_donnees} afin que les formules étendent leurs références.",
        5,
        hauteur=32,
    )

    # Validation de saisie sur les probabilités
    validation = DataValidation(
        type="decimal",
        operator="between",
        formula1="0",
        formula2="1",
        allow_blank=False,
        showErrorMessage=True,
        errorStyle="stop",
        showInputMessage=True,
        errorTitle="Probabilité invalide",
        error="P doit être une fraction entre 0 et 1 (par exemple 0,30).",
        promptTitle="Probabilité P",
        prompt="Fraction entre 0 et 1 (0,30 = 30 %).",
    )
    ws.add_data_validation(validation)
    validation.add(f"B{premiere_donnee}:B{fin_donnees}")

    for colonne, largeur in ((1, 42), (2, 17), (3, 18), (4, 18), (5, 18)):
        ws.column_dimensions[get_column_letter(colonne)].width = largeur
    ws.freeze_panes = f"A{premiere_donnee}"

    return {
        "premiere_donnee": premiere_donnee,
        "fin_donnees": fin_donnees,
        "ligne_somme": ligne_somme,
        "rf": f"'{FEUILLE_HYPOTHESES}'!$B$5",
        "tolerance": f"'{FEUILLE_HYPOTHESES}'!$B$6",
        "seuil": f"'{FEUILLE_HYPOTHESES}'!$B$7",
        "p": f"'{FEUILLE_HYPOTHESES}'!$B${premiere_donnee}:$B${fin_donnees}",
        "rm": f"'{FEUILLE_HYPOTHESES}'!$C${premiere_donnee}:$C${fin_donnees}",
        "ra": f"'{FEUILLE_HYPOTHESES}'!$D${premiere_donnee}:$D${fin_donnees}",
        "rb": f"'{FEUILLE_HYPOTHESES}'!$E${premiere_donnee}:$E${fin_donnees}",
    }


# ---------------------------------------------------------------------------
# Feuille Resultats_CAPM
# ---------------------------------------------------------------------------


def _construire_resultats(
    ws: Worksheet,
    layout: dict[str, Any],
    resultat: CAPMResult,
) -> None:
    p_ref = layout["p"]
    rm_ref = layout["rm"]
    ra_ref = layout["ra"]
    rb_ref = layout["rb"]
    rf_ref = layout["rf"]
    tolerance_ref = layout["tolerance"]
    seuil_ref = layout["seuil"]

    _en_tete_feuille(
        ws,
        "MEDAF / CAPM — Résultats A vs B",
        "Mode Scénarios : formules actives. Modifiez les hypothèses dans l'onglet "
        "Hypotheses_A_B ; ce tableau se recalcule automatiquement.",
        5,
    )

    # --- Marché ---
    _section(ws, 4, "Marché", 5)
    lignes_marche = (
        (5, "Taux sans risque Rf", f"={rf_ref}", FMT_POURCENTAGE, "Hypothèses (onglet Hypotheses_A_B)."),
        (6, "Rendement attendu E(R_M)", f"=SUMPRODUCT({p_ref},{rm_ref})", FMT_POURCENTAGE, "E(R_M) = Σ P · R_M."),
        (7, "Prime de marché", "=B6-B5", FMT_POURCENTAGE_SIGNE, "E(R_M) − Rf, pente de la droite SML."),
        (8, "Variance Var(R_M)", f"=SUMPRODUCT({p_ref},({rm_ref}-B6)^2)", FMT_VARIANCE, "Σ P · (R_M − E(R_M))², sans correction n−1."),
        (9, "Volatilité σ_M", "=SQRT(B8)", FMT_POURCENTAGE, "σ_M = √Var(R_M)."),
        (10, "Somme des probabilités ΣP", f"=SUM({p_ref})", FMT_PROBABILITE, "Utilisée telle quelle, sans renormalisation."),
    )
    for ligne, libelle, formule, format_nombre, commentaire in lignes_marche:
        _ecrire(ws, ligne, 1, libelle, police=_POLICE_GRAS)
        _ecrire(
            ws,
            ligne,
            2,
            formule,
            format_nombre=format_nombre,
            police=_POLICE_GRAS,
            alignement=Alignment(horizontal="right", vertical="center"),
        )
        _fusionner(
            ws,
            ligne,
            3,
            ligne,
            5,
            commentaire,
            police=_POLICE_PETITE_ITALIQUE,
            alignement=Alignment(horizontal="left", vertical="center", wrap_text=True, indent=1),
        )
        ws.row_dimensions[ligne].height = 20

    controles = (
        (
            11,
            "Contrôle ΣP (|ΣP − 1| ≤ tolérance)",
            f'=IF(ABS(B10-1)<={tolerance_ref}+0.000000000001,"OK — dans la tolérance",'
            '"ALERTE — corrigez ou normalisez les P")',
        ),
        (
            12,
            "Contrôle variance du marché",
            '=IF(B8>0.000000000001,"OK — bêta calculable","BLOQUÉ — variance nulle")',
        ),
    )
    for ligne, libelle, formule in controles:
        _ecrire(ws, ligne, 1, libelle, police=_POLICE_GRAS, remplissage=_FOND_LECTURE)
        _fusionner(
            ws,
            ligne,
            2,
            ligne,
            5,
            formule,
            police=_POLICE_GRAS,
            remplissage=_FOND_LECTURE,
            alignement=Alignment(horizontal="left", vertical="center", indent=1),
        )
        ws.row_dimensions[ligne].height = 20

    # --- Comparatif A vs B ---
    _section(ws, 14, "Comparatif A vs B", 5)
    _entetes_tableau(ws, 15, ("Indicateur", "Titre A", "Titre B", "Écart (A − B)", "Unité"))
    largeur_centre = Alignment(horizontal="center", vertical="center")
    largeur_droite = Alignment(horizontal="right", vertical="center")

    # Chaque ligne : (ligne, libellé, formule A, formule B, formule écart, format A/B, format écart, unité, fond)
    lignes_comparatif: tuple[tuple[Any, ...], ...] = (
        (
            16,
            "Rendement attendu E(R)",
            f"=SUMPRODUCT({p_ref},{ra_ref})",
            f"=SUMPRODUCT({p_ref},{rb_ref})",
            "=B16-C16",
            FMT_POURCENTAGE,
            FMT_POURCENTAGE_SIGNE,
            "%",
            _FOND_BLANC,
        ),
        (
            17,
            "Variance Var(R)",
            f"=SUMPRODUCT({p_ref},({ra_ref}-B16)^2)",
            f"=SUMPRODUCT({p_ref},({rb_ref}-C16)^2)",
            "=B17-C17",
            FMT_VARIANCE,
            FMT_VARIANCE,
            "décimal²",
            _FOND_LECTURE,
        ),
        (
            18,
            "Volatilité σ(R)",
            "=SQRT(B17)",
            "=SQRT(C17)",
            "=B18-C18",
            FMT_POURCENTAGE,
            FMT_POURCENTAGE_SIGNE,
            "%",
            _FOND_BLANC,
        ),
        (
            19,
            "Covariance Cov(R_i, R_M)",
            f"=SUMPRODUCT({p_ref},({ra_ref}-B16)*({rm_ref}-$B$6))",
            f"=SUMPRODUCT({p_ref},({rb_ref}-C16)*({rm_ref}-$B$6))",
            "=B19-C19",
            FMT_VARIANCE,
            FMT_VARIANCE,
            "décimal²",
            _FOND_LECTURE,
        ),
        (
            20,
            "Bêta β",
            "=B19/$B$8",
            "=C19/$B$8",
            "=B20-C20",
            FMT_BETA,
            FMT_BETA_SIGNE,
            "sans unité",
            _FOND_BLANC,
        ),
        (
            21,
            "Rendement requis (MEDAF)",
            "=$B$5+B20*$B$7",
            "=$B$5+C20*$B$7",
            "=B21-C21",
            FMT_POURCENTAGE,
            FMT_POURCENTAGE_SIGNE,
            "%",
            _FOND_LECTURE,
        ),
        (
            22,
            "Alpha de Jensen (pt)",
            "=(B16-B21)*100",
            "=(C16-C21)*100",
            "=B22-C22",
            FMT_ALPHA_PT,
            FMT_ALPHA_PT,
            "points de % (pt)",
            _FOND_BLANC,
        ),
        (
            23,
            "Ratio de Sharpe",
            '=IF(B18>0.000000000001,(B16-$B$5)/B18,"n.d.")',
            '=IF(C18>0.000000000001,(C16-$B$5)/C18,"n.d.")',
            '=IF(AND(ISNUMBER(B23),ISNUMBER(C23)),B23-C23,"n.d.")',
            FMT_SHARPE,
            FMT_SHARPE_SIGNE,
            "sans unité",
            _FOND_LECTURE,
        ),
    )

    for (
        ligne,
        libelle,
        formule_a,
        formule_b,
        formule_ecart,
        format_ab,
        format_ecart,
        unite,
        fond,
    ) in lignes_comparatif:
        _ecrire(ws, ligne, 1, libelle, police=_POLICE_GRAS, remplissage=fond)
        _ecrire(
            ws,
            ligne,
            2,
            formule_a,
            format_nombre=format_ab,
            remplissage=fond,
            alignement=largeur_droite,
        )
        _ecrire(
            ws,
            ligne,
            3,
            formule_b,
            format_nombre=format_ab,
            remplissage=fond,
            alignement=largeur_droite,
        )
        _ecrire(
            ws,
            ligne,
            4,
            formule_ecart,
            format_nombre=format_ecart,
            police=_POLICE_GRAS,
            remplissage=fond,
            alignement=largeur_droite,
        )
        _ecrire(
            ws,
            ligne,
            5,
            unite,
            police=_POLICE_PETITE_ITALIQUE,
            remplissage=fond,
            alignement=Alignment(horizontal="left", vertical="center", indent=1),
        )
        ws.row_dimensions[ligne].height = 20

    # Diagnostic (texte calculé par formule ; alpha en points en B22/C22)
    seuil_pt = float(resultat.seuil_alpha) * 100.0
    marge_pt = 1e-10

    def formule_diagnostic(colonne: str) -> str:
        return (
            f"=IF({colonne}22>{seuil_ref}*100+0.0000000001,\"Sous-évalué\","
            f"IF({colonne}22<-{seuil_ref}*100-0.0000000001,\"Surévalué\","
            "\"Proche de l'équilibre\"))"
        )

    _ecrire(ws, 24, 1, "Diagnostic", police=_POLICE_GRAS, remplissage=_FOND_BLANC)
    for colonne, lettre, actif in ((2, "B", resultat.titre_a), (3, "C", resultat.titre_b)):
        couleur = {
            Diagnostic.SOUS_EVALUE: (COULEUR_VERT, "D1FAE5"),
            Diagnostic.SUR_EVALUE: (COULEUR_ROUGE, "FEE2E2"),
            Diagnostic.EQUILIBRE: ("475569", "F1F5F9"),
        }[actif.diagnostic]
        _ecrire(
            ws,
            24,
            colonne,
            formule_diagnostic(lettre),
            police=Font(name=POLICE, size=10.5, bold=True, color=couleur[0]),
            remplissage=PatternFill("solid", fgColor=couleur[1]),
            alignement=largeur_centre,
        )
    _ecrire(ws, 24, 4, "—", remplissage=_FOND_BLANC, alignement=largeur_centre)
    _ecrire(
        ws,
        24,
        5,
        f"seuil ± {formater_points(abs(resultat.seuil_alpha), signe=False)}",
        police=_POLICE_PETITE_ITALIQUE,
        remplissage=_FOND_BLANC,
        alignement=Alignment(horizontal="left", vertical="center", indent=1),
    )
    ws.row_dimensions[24].height = 22

    # Mise en forme conditionnelle du diagnostic (vert / rouge selon l'alpha)
    for colonne in ("B", "C"):
        plage = f"{colonne}24"
        ws.conditional_formatting.add(
            plage,
            FormulaRule(
                formula=[f"${colonne}$22>{seuil_pt + marge_pt:.10f}"],
                fill=PatternFill("solid", fgColor="D1FAE5"),
                font=Font(name=POLICE, bold=True, color=COULEUR_VERT),
            ),
        )
        ws.conditional_formatting.add(
            plage,
            FormulaRule(
                formula=[f"${colonne}$22<-{seuil_pt + marge_pt:.10f}"],
                fill=PatternFill("solid", fgColor="FEE2E2"),
                font=Font(name=POLICE, bold=True, color=COULEUR_ROUGE),
            ),
        )

    _note(
        ws,
        26,
        "L'alpha est exprimé en points de pourcentage (pt) ; les autres taux sont stockés en décimal et "
        "affichés en pourcentage. L'écart (A − B) est calculé dans l'unité de la ligne.",
        5,
        hauteur=20,
    )
    _note(
        ws,
        27,
        "Formules actives : toute modification des cellules jaunes de l'onglet Hypotheses_A_B recalcule "
        "ce tableau. Les hypothèses doivent rester valides : 0 ≤ P ≤ 1, |ΣP − 1| ≤ tolérance et Var(R_M) > 0.",
        5,
        hauteur=30,
    )

    for colonne, largeur in ((1, 44), (2, 18), (3, 18), (4, 18), (5, 24)):
        ws.column_dimensions[get_column_letter(colonne)].width = largeur
    _configurer_impression(ws)


# ---------------------------------------------------------------------------
# Feuille Sensibilite
# ---------------------------------------------------------------------------

NB_POINTS_GRILLE_EXCEL_MIN = 9


def _construire_sensibilite(
    ws: Worksheet,
    resultat: CAPMResult,
    parametres: ParametresSensibilite,
) -> None:
    axe_rf, axe_prime = parametres.axes()
    nb_lignes_rf = max(NB_POINTS_GRILLE_EXCEL_MIN, len(axe_rf))
    nb_colonnes_prime = max(NB_POINTS_GRILLE_EXCEL_MIN, len(axe_prime))
    col_derniere = 2 + nb_colonnes_prime
    lettre_derniere = get_column_letter(col_derniere)

    _en_tete_feuille(
        ws,
        "MEDAF / CAPM — Sensibilité de l'alpha",
        "Sensibilité locale de l'alpha de Jensen (en points de pourcentage) au taux sans risque Rf et à "
        "la prime de marché, à bêtas et rendements attendus constants.",
        col_derniere,
    )

    _section(ws, 4, "Grille (bornes et pas modifiables)", col_derniere)
    _entetes_tableau(ws, 5, ("Axe", "Minimum", "Maximum", "Pas"))
    _fusionner(
        ws,
        5,
        5,
        5,
        col_derniere,
        "Unité / commentaire",
        police=_POLICE_ENTETE,
        remplissage=_FOND_ENTETE,
        alignement=Alignment(horizontal="center", vertical="center"),
        bordure=_BORDURE_EPAISSE,
    )

    lignes_parametres = (
        (
            6,
            "Taux sans risque Rf",
            parametres.rf_min,
            parametres.rf_max,
            parametres.rf_pas,
            "Décimal ; affiché en pourcentage (0,05 = 5 %).",
        ),
        (
            7,
            "Prime de marché",
            parametres.prime_min,
            parametres.prime_max,
            parametres.prime_pas,
            "Décimal ; affiché en pourcentage (0,05 = 5 %).",
        ),
    )
    for ligne, libelle, minimum, maximum, pas, commentaire in lignes_parametres:
        _ecrire(ws, ligne, 1, libelle, police=_POLICE_GRAS, remplissage=_FOND_LECTURE)
        for colonne, valeur in ((2, minimum), (3, maximum), (4, pas)):
            _ecrire(
                ws,
                ligne,
                colonne,
                float(valeur),
                format_nombre=FMT_POURCENTAGE,
                remplissage=_FOND_INPUT,
                alignement=Alignment(horizontal="center", vertical="center"),
            )
        _fusionner(
            ws,
            ligne,
            5,
            ligne,
            col_derniere,
            commentaire,
            police=_POLICE_PETITE_ITALIQUE,
            alignement=Alignment(horizontal="left", vertical="center", wrap_text=True, indent=1),
        )
        ws.row_dimensions[ligne].height = 20

    _note(
        ws,
        8,
        f"Jusqu'à {nb_lignes_rf} valeurs Rf et {nb_colonnes_prime} valeurs de prime : minimum + k × pas, "
        "tant que la valeur reste ≤ maximum. Les axes et les matrices se recalculent si vous modifiez "
        "ces bornes ou ces pas.",
        col_derniere,
        hauteur=30,
    )

    ligne_bloc_a_titre = 10
    ligne_bloc_a_entete = 11
    ligne_bloc_a_matrice = 12
    ligne_bloc_a_note = ligne_bloc_a_matrice + nb_lignes_rf
    ligne_bloc_b_titre = ligne_bloc_a_note + 2
    ligne_bloc_b_entete = ligne_bloc_b_titre + 1
    ligne_bloc_b_matrice = ligne_bloc_b_titre + 2
    ligne_bloc_b_note = ligne_bloc_b_matrice + nb_lignes_rf

    def construire_bloc(
        titre: str,
        ligne_titre: int,
        ligne_entete: int,
        ligne_matrice: int,
        ligne_note: int,
        *,
        fond_titre: PatternFill,
        colonne_resultat: str,
    ) -> None:
        """Construit un bloc (titre A ou B) : axes formule et matrice d'alpha."""
        _section(ws, ligne_titre, titre, col_derniere, couleur=fond_titre)

        _ecrire(
            ws,
            ligne_entete,
            2,
            "Rf ↓ / Prime →",
            police=_POLICE_ENTETE,
            remplissage=_FOND_ENTETE,
            alignement=Alignment(horizontal="center", vertical="center", wrap_text=True),
            bordure=_BORDURE,
        )
        for indice in range(nb_colonnes_prime):
            colonne = 3 + indice
            formule = (
                f"=IF($D$7>0,IF($B$7+{indice}*$D$7<=$C$7+0.000000000001,"
                f"$B$7+{indice}*$D$7,\"\"),\"\")"
            )
            _ecrire(
                ws,
                ligne_entete,
                colonne,
                formule,
                format_nombre=FMT_POURCENTAGE,
                police=_POLICE_GRAS,
                remplissage=_FOND_ENTETE,
                alignement=Alignment(horizontal="center", vertical="center"),
                bordure=_BORDURE,
            )
        ws.row_dimensions[ligne_entete].height = 24

        for indice_rf in range(nb_lignes_rf):
            ligne = ligne_matrice + indice_rf
            formule_rf = (
                f"=IF($D$6>0,IF($B$6+{indice_rf}*$D$6<=$C$6+0.000000000001,"
                f"$B$6+{indice_rf}*$D$6,\"\"),\"\")"
            )
            _ecrire(
                ws,
                ligne,
                2,
                formule_rf,
                format_nombre=FMT_POURCENTAGE,
                police=_POLICE_GRAS,
                remplissage=_FOND_ENTETE,
                alignement=Alignment(horizontal="center", vertical="center"),
                bordure=_BORDURE,
            )
            for indice_prime in range(nb_colonnes_prime):
                colonne = 3 + indice_prime
                lettre_colonne = get_column_letter(colonne)
                formule = (
                    f"=IF(OR($B{ligne}=\"\",{lettre_colonne}${ligne_entete}=\"\"),\"\","
                    f"('{FEUILLE_RESULTATS}'!${colonne_resultat}$16-($B{ligne}+"
                    f"'{FEUILLE_RESULTATS}'!${colonne_resultat}$20*"
                    f"{lettre_colonne}${ligne_entete}))*100)"
                )
                _ecrire(
                    ws,
                    ligne,
                    colonne,
                    formule,
                    format_nombre=FMT_ALPHA_PT,
                    remplissage=_FOND_BLANC,
                    alignement=Alignment(horizontal="center", vertical="center"),
                    bordure=_BORDURE,
                )
            ws.row_dimensions[ligne].height = 21

        # Échelle de couleurs : rouge (alpha négatif) → blanc (0) → vert (alpha positif)
        plage = f"C{ligne_matrice}:{lettre_derniere}{ligne_matrice + nb_lignes_rf - 1}"
        ws.conditional_formatting.add(
            plage,
            ColorScaleRule(
                start_type="min",
                start_color="FECACA",
                mid_type="num",
                mid_value=0,
                mid_color="FFFFFF",
                end_type="max",
                end_color="BBF7D0",
            ),
        )
        _note(
            ws,
            ligne_note,
            "Lecture : α_i = E(R_i) − [Rf + β_i × prime]. Vert : alpha positif (titre sous-évalué dans "
            "cette combinaison) ; rouge : alpha négatif (surévalué). Les bêtas et rendements attendus "
            "proviennent de l'onglet Resultats_CAPM.",
            col_derniere,
            hauteur=30,
        )

    construire_bloc(
        "Alpha de Jensen — Titre A (en points de pourcentage)",
        ligne_bloc_a_titre,
        ligne_bloc_a_entete,
        ligne_bloc_a_matrice,
        ligne_bloc_a_note,
        fond_titre=_FOND_A_TITRE,
        colonne_resultat="B",
    )
    construire_bloc(
        "Alpha de Jensen — Titre B (en points de pourcentage)",
        ligne_bloc_b_titre,
        ligne_bloc_b_entete,
        ligne_bloc_b_matrice,
        ligne_bloc_b_note,
        fond_titre=_FOND_B_TITRE,
        colonne_resultat="C",
    )

    ws.column_dimensions["A"].width = 3
    ws.column_dimensions["B"].width = 16
    for colonne in range(3, col_derniere + 1):
        ws.column_dimensions[get_column_letter(colonne)].width = 11.5
    ws.freeze_panes = "C12"
    _configurer_impression(ws, paysage=True)


# ---------------------------------------------------------------------------
# Feuille Audit
# ---------------------------------------------------------------------------


def _estimer_lignes(texte: str, largeur_caracteres: int = 105) -> int:
    total = 0
    for ligne in str(texte).splitlines() or [""]:
        total += max(1, math.ceil(len(ligne) / largeur_caracteres))
    return total


def _ligne_audit(ws: Worksheet, ligne: int, libelle: str, valeur: Any) -> int:
    texte_valeur = str(valeur)
    _ecrire(
        ws,
        ligne,
        1,
        libelle,
        police=_POLICE_GRAS,
        remplissage=_FOND_LECTURE,
        alignement=Alignment(horizontal="left", vertical="top", wrap_text=True),
    )
    _ecrire(
        ws,
        ligne,
        2,
        valeur,
        alignement=Alignment(horizontal="left", vertical="top", wrap_text=True),
    )
    ws.row_dimensions[ligne].height = max(18.0, 15.0 * _estimer_lignes(texte_valeur) + 4.0)
    return ligne + 1


def _section_audit(ws: Worksheet, ligne: int, titre: str) -> int:
    _section(ws, ligne, titre, 2)
    return ligne + 1


def _description_actif(actif: MetriquesActif) -> str:
    return (
        f"Bêta {formater_beta(actif.beta)} ; E(R) {formater_pourcentage(actif.rendement_attendu)} ; "
        f"σ {formater_pourcentage(actif.ecart_type)} ; requis {formater_pourcentage(actif.rendement_requis)} ; "
        f"alpha {formater_points(actif.alpha)} ; Sharpe {formater_sharpe(actif.sharpe)} ; "
        f"diagnostic : {actif.diagnostic.libelle.lower()}."
    )


def _construire_audit(
    ws: Worksheet,
    resultat: CAPMResult,
    metadonnees: MetadonneesExport,
    horodatage: datetime,
    empreinte: str,
    parametres: ParametresSensibilite,
) -> None:
    _en_tete_feuille(
        ws,
        "MEDAF / CAPM — Audit et traçabilité",
        "Journal des hypothèses, paramètres, formules et limites de l'export. "
        "Outil pédagogique — pas un conseil en investissement.",
        2,
    )
    ws.column_dimensions["A"].width = 40
    ws.column_dimensions["B"].width = 108

    ligne = 4
    ligne = _section_audit(ws, ligne, "Identification")
    for libelle, valeur in (
        ("Version de l'application", VERSION_APPLICATION),
        ("Horodatage de génération (ISO 8601)", formater_horodatage(horodatage)),
        (
            "Mode de calcul",
            "Scénarios — probabilités et rendements saisis dans l'application "
            "(cas test fictif ou hypothèses utilisateur).",
        ),
        ("Format du classeur", "Excel .xlsx avec formules actives (aucun fichier .xls produit)."),
        ("Empreinte SHA-256 des hypothèses", empreinte),
    ):
        ligne = _ligne_audit(ws, ligne, libelle, valeur)

    ligne += 1
    ligne = _section_audit(ws, ligne, "Données et source")
    for libelle, valeur in lignes_source(metadonnees):
        ligne = _ligne_audit(ws, ligne, libelle, valeur)

    ligne += 1
    ligne = _section_audit(ws, ligne, "Paramètres de calcul")
    somme = resultat.somme_probabilites
    parametres_lignes = (
        (
            "Taux sans risque Rf",
            f"{formater_pourcentage(resultat.rf)} — décimal : {formater_nombre(resultat.rf, 4)}.",
        ),
        (
            "Somme des probabilités ΣP (utilisée telle quelle)",
            f"{formater_probabilite(somme)} — écart {formater_nombre(somme - 1.0, 4, signe=True)} ; "
            f"tolérance ± {formater_nombre(resultat.tolerance_somme_p, 4)}.",
        ),
        (
            "Rendement attendu du marché E(R_M)",
            formater_pourcentage(resultat.marche.rendement_attendu),
        ),
        ("Prime de marché", formater_points(resultat.marche.prime_marche)),
        (
            "Variance du marché Var(R_M)",
            f"{formater_nombre(resultat.marche.variance, 6)} (décimal²).",
        ),
        (
            "Volatilité du marché σ_M",
            formater_pourcentage(resultat.marche.ecart_type),
        ),
        (
            "Seuil de diagnostic alpha",
            f"± {formater_points(abs(resultat.seuil_alpha), signe=False)} — alpha > +seuil : sous-évalué ; "
            "alpha < −seuil : surévalué ; sinon proche de l'équilibre.",
        ),
        (
            "Marge numérique de comparaison",
            "1E−12 en décimal (1E−10 pt pour l'alpha autour du seuil).",
        ),
        (
            "Grille de sensibilité — Rf",
            f"minimum {formater_pourcentage(parametres.rf_min)}, maximum "
            f"{formater_pourcentage(parametres.rf_max)}, pas {formater_pourcentage(parametres.rf_pas)}.",
        ),
        (
            "Grille de sensibilité — prime de marché",
            f"minimum {formater_pourcentage(parametres.prime_min)}, maximum "
            f"{formater_pourcentage(parametres.prime_max)}, pas {formater_pourcentage(parametres.prime_pas)}.",
        ),
        (
            "Méthode de sensibilité",
            "Alpha_i = E(R_i) − (Rf + β_i × prime), à bêta et rendement attendu constants.",
        ),
    )
    for libelle, valeur in parametres_lignes:
        ligne = _ligne_audit(ws, ligne, libelle, valeur)

    ligne += 1
    ligne = _section_audit(ws, ligne, "Résultats de référence (identiques au moteur et à l'écran)")
    ligne = _ligne_audit(ws, ligne, "Titre A", _description_actif(resultat.titre_a))
    ligne = _ligne_audit(ws, ligne, "Titre B", _description_actif(resultat.titre_b))
    ligne = _ligne_audit(
        ws,
        ligne,
        "Écarts A − B",
        f"Bêta {formater_beta(resultat.ecart_beta, signe=True)} ; alpha "
        f"{formater_points(resultat.ecart_alpha)} ; Sharpe "
        f"{formater_nombre(resultat.ecart_sharpe, 3, signe=True) if resultat.ecart_sharpe is not None else 'n.d.'}.",
    )

    ligne += 1
    ligne = _section_audit(ws, ligne, "Formules appliquées")
    for libelle, expression in formules_reference():
        ligne = _ligne_audit(ws, ligne, libelle, expression)

    ligne += 1
    ligne = _section_audit(ws, ligne, "Limites et avertissement")
    for libelle, texte in limites_et_avertissements(resultat, metadonnees):
        ligne = _ligne_audit(ws, ligne, libelle, texte)
    ligne = _ligne_audit(
        ws,
        ligne,
        "Mention non-conseil",
        f"{MENTION_NON_CONSEIL} {MENTION_AMMC}",
    )
    _note(
        ws,
        ligne + 1,
        "Les cellules jaunes de l'onglet Hypotheses_A_B sont modifiables ; les feuilles Resultats_CAPM "
        "et Sensibilite se recalculent par formules. La feuille Audit est un instantané à la génération.",
        2,
        hauteur=28,
    )
    _configurer_impression(ws)


# ---------------------------------------------------------------------------
# API publique
# ---------------------------------------------------------------------------


def exporter_excel(
    resultat: CAPMResult,
    *,
    parametres_sensibilite: ParametresSensibilite | None = None,
    metadonnees: MetadonneesExport | None = None,
    horodatage: datetime | None = None,
) -> bytes:
    """Génère le classeur Excel ``.xlsx`` et retourne son contenu binaire.

    * ``parametres_sensibilite`` : bornes et pas de la grille ; par défaut,
      grille centrée sur Rf et la prime du résultat ;
    * ``metadonnees`` : source et traçabilité ; par défaut, mode Scénarios ;
    * ``horodatage`` : date de génération ; par défaut, maintenant.
    """
    if not isinstance(resultat, CAPMResult):
        raise TypeError("resultat doit être un CAPMResult.")
    date_generation = normaliser_horodatage(horodatage)
    if metadonnees is None:
        metadonnees = metadonnees_scenarios(resultat)
    if not isinstance(metadonnees, MetadonneesExport):
        raise TypeError("metadonnees doit être un MetadonneesExport ou None.")
    if parametres_sensibilite is None:
        parametres_sensibilite = parametres_sensibilite_par_defaut(resultat)
    if not isinstance(parametres_sensibilite, ParametresSensibilite):
        raise TypeError("parametres_sensibilite doit être un ParametresSensibilite ou None.")

    empreinte = empreinte_hypotheses(resultat)

    classeur = Workbook()
    ws_hypotheses = classeur.active
    ws_hypotheses.title = FEUILLE_HYPOTHESES
    ws_hypotheses.sheet_properties.tabColor = "2563EB"
    ws_resultats = classeur.create_sheet(FEUILLE_RESULTATS)
    ws_resultats.sheet_properties.tabColor = "0F172A"
    ws_sensibilite = classeur.create_sheet(FEUILLE_SENSIBILITE)
    ws_sensibilite.sheet_properties.tabColor = COULEUR_ORANGE
    ws_audit = classeur.create_sheet(FEUILLE_AUDIT)
    ws_audit.sheet_properties.tabColor = "64748B"

    layout = _construire_hypotheses(ws_hypotheses, resultat)
    _construire_resultats(ws_resultats, layout, resultat)
    _construire_sensibilite(ws_sensibilite, resultat, parametres_sensibilite)
    _construire_audit(
        ws_audit,
        resultat,
        metadonnees,
        date_generation,
        empreinte,
        parametres_sensibilite,
    )

    classeur.properties.creator = "Application MEDAF/CAPM"
    classeur.properties.lastModifiedBy = "Application MEDAF/CAPM"
    classeur.properties.title = "Analyse MEDAF/CAPM — Comparaison des titres A et B"
    classeur.properties.subject = "Hypothèses, résultats, sensibilité et audit (mode Scénarios)"
    classeur.properties.description = (
        f"{MENTION_NON_CONSEIL} {MENTION_AMMC} Version {VERSION_APPLICATION}."
    )
    classeur.properties.keywords = "MEDAF; CAPM; alpha de Jensen; SML; bêta; scénarios"
    classeur.properties.created = horodatage_naif_utc(date_generation)
    classeur.properties.modified = horodatage_naif_utc(date_generation)

    # Recalcul complet à l'ouverture (les formules n'ont pas de valeur en cache dans openpyxl)
    classeur.calculation.fullCalcOnLoad = True
    classeur.calculation.calcMode = "auto"

    tampon = BytesIO()
    classeur.save(tampon)
    return tampon.getvalue()
