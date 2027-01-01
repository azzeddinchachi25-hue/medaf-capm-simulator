"""Tests de l'export Excel (.xlsx) : structure, formules actives, sensibilité, audit."""

from __future__ import annotations

from datetime import datetime, timezone
from io import BytesIO
from zipfile import ZipFile

import pytest
from openpyxl import load_workbook
from openpyxl.formatting.formatting import ConditionalFormattingList
from openpyxl.worksheet.worksheet import Worksheet

from core import (
    VERSION_APPLICATION,
    ParametresSensibilite,
    formater_beta,
    formater_nombre,
    formater_points,
    formater_pourcentage,
    formater_sharpe,
)
from io_handlers.commun import (
    MENTION_AMMC,
    MENTION_NON_CONSEIL,
    SOURCE_CAS_REFERENCE,
    SOURCE_SCENARIOS_MANNUELS,
    MetadonneesExport,
    empreinte_hypotheses,
)
from io_handlers.excel import (
    FEUILLE_AUDIT,
    FEUILLE_HYPOTHESES,
    FEUILLE_RESULTATS,
    FEUILLE_SENSIBILITE,
    NB_POINTS_GRILLE_EXCEL_MIN,
    exporter_excel,
)

INSTANT = datetime(2026, 12, 31, 12, 0, tzinfo=timezone.utc)
FMT_ALPHA_PT = '+0.00" pt";-0.00" pt";0.00" pt"'


def _charger(contenu: bytes, *, data_only: bool = False):
    return load_workbook(BytesIO(contenu), data_only=data_only)


def _texte_feuille(ws: Worksheet) -> str:
    morceaux: list[str] = []
    for ligne in ws.iter_rows():
        for cellule in ligne:
            if cellule.value is not None:
                morceaux.append(str(cellule.value))
    return "\n".join(morceaux)


def _formules(ws: Worksheet) -> dict[str, str]:
    return {
        cellule.coordinate: cellule.value
        for ligne in ws.iter_rows()
        for cellule in ligne
        if isinstance(cellule.value, str) and cellule.value.startswith("=")
    }


def _regles_couleur(ws: Worksheet) -> list[tuple[str, int]]:
    resultat: list[tuple[str, int]] = []
    for plage in ws.conditional_formatting:
        if isinstance(ws.conditional_formatting, ConditionalFormattingList):
            resultat.append((str(plage.sqref), len(plage.rules)))
    return resultat


# ---------------------------------------------------------------------------
# Format, structure et propriétés
# ---------------------------------------------------------------------------


def test_export_excel_est_un_xlsx_valide(resultat_ref) -> None:
    contenu = exporter_excel(resultat_ref, horodatage=INSTANT)
    assert isinstance(contenu, bytes)
    assert contenu[:4] == b"PK\x03\x04"
    # Aucun ancien format binaire .xls (OLE) n'est produit.
    assert not contenu.startswith(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1")
    with ZipFile(BytesIO(contenu)) as archive:
        noms = set(archive.namelist())
        assert "[Content_Types].xml" in noms
        assert "xl/workbook.xml" in noms
        assert "xl/worksheets/sheet1.xml" in noms
        assert "xl/worksheets/sheet4.xml" in noms
    wb = _charger(contenu)
    assert wb.sheetnames == [
        FEUILLE_HYPOTHESES,
        FEUILLE_RESULTATS,
        FEUILLE_SENSIBILITE,
        FEUILLE_AUDIT,
    ]
    assert wb.sheetnames == ["Hypotheses_A_B", "Resultats_CAPM", "Sensibilite", "Audit"]


def test_calcul_force_a_l_ouverture(resultat_ref) -> None:
    wb = _charger(exporter_excel(resultat_ref, horodatage=INSTANT))
    assert wb.calculation.fullCalcOnLoad is True
    assert wb.calculation.calcMode == "auto"


def test_proprietes_du_classeur(resultat_ref) -> None:
    wb = _charger(exporter_excel(resultat_ref, horodatage=INSTANT))
    proprietes = wb.properties
    assert proprietes.creator == "Application MEDAF/CAPM"
    assert proprietes.lastModifiedBy == "Application MEDAF/CAPM"
    assert "MEDAF/CAPM" in proprietes.title
    assert "titres A et B" in proprietes.title
    assert "Scénarios" in proprietes.subject
    assert MENTION_NON_CONSEIL in proprietes.description
    assert MENTION_AMMC in proprietes.description
    assert VERSION_APPLICATION in proprietes.description
    assert "alpha de Jensen" in proprietes.keywords
    assert proprietes.created == datetime(2026, 12, 31, 12, 0)
    # openpyxl réécrit « modified » à l'enregistrement : il reste renseigné et postérieur.
    assert proprietes.modified is not None
    assert proprietes.modified >= proprietes.created


# ---------------------------------------------------------------------------
# Feuille Hypotheses_A_B
# ---------------------------------------------------------------------------


def test_feuille_hypotheses_parametres_et_scenarios(resultat_ref) -> None:
    ws = _charger(exporter_excel(resultat_ref, horodatage=INSTANT))[FEUILLE_HYPOTHESES]
    assert ws.freeze_panes == "A11"
    assert ws["B5"].value == pytest.approx(0.05)
    assert ws["B6"].value == pytest.approx(0.001)
    assert ws["B7"].value == pytest.approx(0.001)
    assert ws["B5"].number_format == "0.00%"
    assert ws["B6"].number_format == "0.0000"
    assert ws["B7"].number_format == "0.0000"

    attendus = [
        ("A11", "Récession", 0.30, -0.05, -0.12, 0.02),
        ("A12", "Central", 0.40, 0.10, 0.12, 0.09),
        ("A13", "Expansion", 0.30, 0.25, 0.36, 0.16),
    ]
    for ligne in attendus:
        ligne_ws = int(ligne[0][1:])
        assert ws[f"A{ligne_ws}"].value == ligne[1]
        assert ws[f"B{ligne_ws}"].value == pytest.approx(ligne[2])
        assert ws[f"C{ligne_ws}"].value == pytest.approx(ligne[3])
        assert ws[f"D{ligne_ws}"].value == pytest.approx(ligne[4])
        assert ws[f"E{ligne_ws}"].value == pytest.approx(ligne[5])
        assert ws[f"B{ligne_ws}"].number_format == "0.0000"
        assert ws[f"C{ligne_ws}"].number_format == "0.00%"
        assert ws[f"D{ligne_ws}"].number_format == "0.00%"
        assert ws[f"E{ligne_ws}"].number_format == "0.00%"

    # Contrôles ΣP par formules actives.
    assert ws["B15"].value == "=SUM(B11:B13)"
    assert ws["B16"].value == "=B15-1"
    assert ws["B17"].value.startswith("=IF(ABS(B15-1)<=B6+")
    assert "OK" in ws["B17"].value and "ALERTE" in ws["B17"].value


def test_feuille_hypotheses_cellules_modifiables_et_validation(resultat_ref) -> None:
    ws = _charger(exporter_excel(resultat_ref, horodatage=INSTANT))[FEUILLE_HYPOTHESES]
    for coordonnee in ("B5", "B6", "B7", "B11", "B12", "B13", "C11", "D11", "E13"):
        cellule = ws[coordonnee]
        assert cellule.fill.fill_type == "solid"
        assert cellule.fill.fgColor.rgb.upper().endswith("FEF9C3"), coordonnee
    # Les cellules de contrôle ne sont pas des saisies.
    for coordonnee in ("B15", "B16", "B17"):
        assert ws[coordonnee].fill.fgColor.rgb.upper().endswith("F8FAFC"), coordonnee

    validations = ws.data_validations.dataValidation
    assert len(validations) == 1
    validation = validations[0]
    assert validation.type == "decimal"
    assert validation.operator == "between"
    assert str(validation.sqref) == "B11:B13"
    assert validation.formula1 == "0"
    assert validation.formula2 == "1"
    assert validation.errorStyle == "stop"
    assert validation.showErrorMessage is True


def test_feuille_hypotheses_nombre_de_scenarios_variable() -> None:
    # Le classeur accepte un nombre quelconque de scénarios : les formules suivent la plage.
    from dataclasses import replace

    from core import RF_REFERENCE, Scenario, calculer_capm, scenarios_reference

    base = scenarios_reference()
    scenarios = [
        replace(base[0], probabilite=0.25),
        replace(base[1], probabilite=0.35),
        replace(base[2], probabilite=0.30),
        Scenario(nom="Stress", probabilite=0.10, r_marche=-0.10, r_a=-0.20, r_b=-0.05),
    ]
    resultat = calculer_capm(scenarios, RF_REFERENCE)
    wb = _charger(exporter_excel(resultat, horodatage=INSTANT))
    ws = wb[FEUILLE_HYPOTHESES]
    assert ws["A14"].value == "Stress"
    # Les lignes de synthèse sont décalées après le 4e scénario.
    assert ws["B16"].value == "=SUM(B11:B14)"
    assert ws["B17"].value == "=B16-1"
    assert ws["B18"].value.startswith("=IF(ABS(B16-1)<=B6+")
    assert str(ws.data_validations.dataValidation[0].sqref) == "B11:B14"
    formules = _formules(wb[FEUILLE_RESULTATS])
    assert "$B$11:$B$14" in formules["B6"]
    assert "$C$11:$C$14" in formules["B6"]
    assert "$D$11:$D$14" in formules["B16"]
    assert "$E$11:$E$14" in formules["C16"]
    assert "'Hypotheses_A_B'!$B$11:$B$14" in formules["B6"]


# ---------------------------------------------------------------------------
# Feuille Resultats_CAPM : formules actives
# ---------------------------------------------------------------------------


def test_resultats_formules_marche(resultat_ref) -> None:
    wb = _charger(exporter_excel(resultat_ref, horodatage=INSTANT))
    ws = wb[FEUILLE_RESULTATS]
    assert wb[FEUILLE_HYPOTHESES]["B5"].value == pytest.approx(0.05)

    assert ws["B5"].value == "='Hypotheses_A_B'!$B$5"
    assert ws["B6"].value == (
        "=SUMPRODUCT('Hypotheses_A_B'!$B$11:$B$13,'Hypotheses_A_B'!$C$11:$C$13)"
    )
    assert ws["B7"].value == "=B6-B5"
    assert ws["B8"].value == (
        "=SUMPRODUCT('Hypotheses_A_B'!$B$11:$B$13,"
        "('Hypotheses_A_B'!$C$11:$C$13-B6)^2)"
    )
    assert ws["B9"].value == "=SQRT(B8)"
    assert ws["B10"].value == "=SUM('Hypotheses_A_B'!$B$11:$B$13)"
    assert ws["B11"].value.startswith("=IF(ABS(B10-1)<=")
    assert ws["B12"].value.startswith("=IF(B8>")
    for coordonnee in ("B5", "B6", "B7", "B8", "B9", "B10", "B11", "B12"):
        assert ws[coordonnee].value.startswith("=")
    assert ws["B5"].number_format == "0.00%"
    assert ws["B6"].number_format == "0.00%"
    assert ws["B7"].number_format == '+0.00%;-0.00%;0.00%'
    assert ws["B8"].number_format == "0.000000"
    assert ws["B9"].number_format == "0.00%"
    assert ws["B10"].number_format == "0.0000"
    # Aucune valeur codée en dur dans la colonne des résultats.
    assert not isinstance(ws["B6"].value, (int, float))
    assert not isinstance(ws["B9"].value, (int, float))


def test_resultats_formules_comparatif_a_b(resultat_ref) -> None:
    ws = _charger(exporter_excel(resultat_ref, horodatage=INSTANT))[FEUILLE_RESULTATS]
    attendues = {
        "B16": "=SUMPRODUCT('Hypotheses_A_B'!$B$11:$B$13,'Hypotheses_A_B'!$D$11:$D$13)",
        "C16": "=SUMPRODUCT('Hypotheses_A_B'!$B$11:$B$13,'Hypotheses_A_B'!$E$11:$E$13)",
        "D16": "=B16-C16",
        "B17": (
            "=SUMPRODUCT('Hypotheses_A_B'!$B$11:$B$13,"
            "('Hypotheses_A_B'!$D$11:$D$13-B16)^2)"
        ),
        "C17": (
            "=SUMPRODUCT('Hypotheses_A_B'!$B$11:$B$13,"
            "('Hypotheses_A_B'!$E$11:$E$13-C16)^2)"
        ),
        "D17": "=B17-C17",
        "B18": "=SQRT(B17)",
        "C18": "=SQRT(C17)",
        "D18": "=B18-C18",
        "B19": (
            "=SUMPRODUCT('Hypotheses_A_B'!$B$11:$B$13,"
            "('Hypotheses_A_B'!$D$11:$D$13-B16)*"
            "('Hypotheses_A_B'!$C$11:$C$13-$B$6))"
        ),
        "C19": (
            "=SUMPRODUCT('Hypotheses_A_B'!$B$11:$B$13,"
            "('Hypotheses_A_B'!$E$11:$E$13-C16)*"
            "('Hypotheses_A_B'!$C$11:$C$13-$B$6))"
        ),
        "D19": "=B19-C19",
        "B20": "=B19/$B$8",
        "C20": "=C19/$B$8",
        "D20": "=B20-C20",
        "B21": "=$B$5+B20*$B$7",
        "C21": "=$B$5+C20*$B$7",
        "D21": "=B21-C21",
        "B22": "=(B16-B21)*100",
        "C22": "=(C16-C21)*100",
        "D22": "=B22-C22",
    }
    for coordonnee, formule in attendues.items():
        assert ws[coordonnee].value == formule, coordonnee

    # Sharpe : garde-fou σ = 0 via IF ; diagnostic : IF imbriqué avec seuil paramétré.
    assert ws["B23"].value.startswith("=IF(B18>")
    assert ws["C23"].value.startswith("=IF(C18>")
    assert '"n.d."' in ws["B23"].value and '"n.d."' in ws["C23"].value
    assert "(B16-$B$5)/B18" in ws["B23"].value
    assert ws["D23"].value.startswith("=IF(AND(ISNUMBER(B23),ISNUMBER(C23)),B23-C23,\"n.d.\")")
    for colonne in ("B", "C"):
        formule = ws[f"{colonne}24"].value
        assert formule.startswith("=IF(")
        assert "'Hypotheses_A_B'!$B$7*100" in formule
        assert "Sous-évalué" in formule
        assert "Surévalué" in formule
        assert "Proche de l'équilibre" in formule
        assert ">=" not in formule  # comparaisons strictes avec marge numérique
        assert "0.0000000001" in formule

    # Formats d'affichage (alpha stocké en points de pourcentage).
    assert ws["B22"].number_format == FMT_ALPHA_PT
    assert ws["C22"].number_format == FMT_ALPHA_PT
    assert ws["D22"].number_format == FMT_ALPHA_PT
    assert ws["D20"].number_format == '+0.000;-0.000;0.000'
    assert ws["D16"].number_format == '+0.00%;-0.00%;0.00%'
    assert ws["B23"].number_format == "0.000"
    assert ws["D23"].number_format == '+0.000;-0.000;0.000'
    assert ws["B24"].number_format == "General"


def test_resultats_mise_en_forme_conditionnelle_diagnostic(resultat_ref) -> None:
    ws = _charger(exporter_excel(resultat_ref, horodatage=INSTANT))[FEUILLE_RESULTATS]
    regles = _regles_couleur(ws)
    assert ("B24", 2) in regles
    assert ("C24", 2) in regles
    # Les cellules d'alpha ne portent pas de mise en forme conditionnelle ici :
    # l'échelle de couleurs est réservée à la grille de sensibilité.
    assert all(plage in {"B24", "C24"} for plage, _ in regles)


def test_resultats_aucune_formule_ne_contient_de_valeur_en_dur_pour_les_hypotheses(
    resultat_ref,
) -> None:
    ws = _charger(exporter_excel(resultat_ref, horodatage=INSTANT))[FEUILLE_RESULTATS]
    formules = _formules(ws)
    assert len(formules) >= 30
    texte = " ".join(formules.values())
    # Les rendements et probabilités ne sont jamais recopiés en dur dans les formules.
    assert "0,3" not in texte and "0.3," not in texte
    assert "0.12" not in texte and "0.09" not in texte
    # Toutes les références aux hypothèses pointent vers l'onglet dédié.
    assert "'Hypotheses_A_B'!$B$11:$B$13" in texte
    assert "'Hypotheses_A_B'!$B$5" in texte


# ---------------------------------------------------------------------------
# Feuille Sensibilite : grille 9×9 minimum et formules
# ---------------------------------------------------------------------------


def test_sensibilite_grille_par_defaut_9x9(resultat_ref) -> None:
    ws = _charger(exporter_excel(resultat_ref, horodatage=INSTANT))[FEUILLE_SENSIBILITE]
    assert NB_POINTS_GRILLE_EXCEL_MIN == 9
    assert ws["B6"].value == pytest.approx(0.03)
    assert ws["C6"].value == pytest.approx(0.07)
    assert ws["D6"].value == pytest.approx(0.01)
    assert ws["B7"].value == pytest.approx(0.01)
    assert ws["C7"].value == pytest.approx(0.09)
    assert ws["D7"].value == pytest.approx(0.02)
    for coordonnee in ("B6", "C6", "D6", "B7", "C7", "D7"):
        assert ws[coordonnee].number_format == "0.00%"
        assert ws[coordonnee].fill.fgColor.rgb.upper().endswith("FEF9C3")
    assert ws["A6"].value == "Taux sans risque Rf"
    assert ws["A7"].value == "Prime de marché"

    # En-têtes des blocs et nombre de cellules de grille.
    assert ws["A10"].value.startswith("Alpha de Jensen — Titre A")
    assert ws["A23"].value.startswith("Alpha de Jensen — Titre B")
    assert ws["B11"].value == "Rf ↓ / Prime →"
    assert ws["B24"].value == "Rf ↓ / Prime →"
    # 9 colonnes de prime (C..K) et 9 lignes de Rf (12..20 puis 25..33).
    for indice in range(9):
        from openpyxl.utils import get_column_letter

        colonne = get_column_letter(3 + indice)
        assert ws[f"{colonne}11"].value.startswith("=IF($D$7>0,IF($B$7+")
        assert f"$B$7+{indice}*$D$7" in ws[f"{colonne}11"].value
        assert ws[f"{colonne}24"].value.startswith("=IF($D$7>0,IF($B$7+")
        assert ws[f"B{12 + indice}"].value.startswith("=IF($D$6>0,IF($B$6+")
        assert f"$B$6+{indice}*$D$6" in ws[f"B{12 + indice}"].value
        assert ws[f"B{25 + indice}"].value.startswith("=IF($D$6>0,IF($B$6+")

    assert ws.max_column == 11  # colonnes A..K
    assert ws["C12"].value == (
        "=IF(OR($B12=\"\",C$11=\"\"),\"\","
        "('Resultats_CAPM'!$B$16-($B12+'Resultats_CAPM'!$B$20*C$11))*100)"
    )
    assert ws["K20"].value == (
        "=IF(OR($B20=\"\",K$11=\"\"),\"\","
        "('Resultats_CAPM'!$B$16-($B20+'Resultats_CAPM'!$B$20*K$11))*100)"
    )
    assert ws["C25"].value == (
        "=IF(OR($B25=\"\",C$24=\"\"),\"\","
        "('Resultats_CAPM'!$C$16-($B25+'Resultats_CAPM'!$C$20*C$24))*100)"
    )
    assert ws["K33"].value == (
        "=IF(OR($B33=\"\",K$24=\"\"),\"\","
        "('Resultats_CAPM'!$C$16-($B33+'Resultats_CAPM'!$C$20*K$24))*100)"
    )
    assert ws["C12"].number_format == FMT_ALPHA_PT
    assert ws["C25"].number_format == FMT_ALPHA_PT


def test_sensibilite_echelle_de_couleurs(resultat_ref) -> None:
    ws = _charger(exporter_excel(resultat_ref, horodatage=INSTANT))[FEUILLE_SENSIBILITE]
    regles = _regles_couleur(ws)
    assert regles == [("C12:K20", 1), ("C25:K33", 1)]
    for plage in ws.conditional_formatting:
        regle = plage.rules[0]
        assert regle.type == "colorScale"
        assert len(regle.colorScale.cfvo) == 3
        assert len(regle.colorScale.color) == 3


def test_sensibilite_grille_etendue_au_dela_de_9_points(resultat_ref) -> None:
    # 12 valeurs par axe : la grille s'étend de C à N (14 colonnes) et les blocs se décalent.
    parametres = ParametresSensibilite(
        rf_min=0.03,
        rf_max=0.14,
        rf_pas=0.01,
        prime_min=0.01,
        prime_max=0.12,
        prime_pas=0.01,
    )
    wb = _charger(
        exporter_excel(resultat_ref, parametres_sensibilite=parametres, horodatage=INSTANT)
    )
    ws = wb[FEUILLE_SENSIBILITE]
    assert ws.max_column == 14  # A..N
    from openpyxl.utils import get_column_letter

    for indice in range(12):
        colonne = get_column_letter(3 + indice)
        assert ws[f"{colonne}11"].value.startswith("=IF($D$7>0,IF($B$7+")
        assert f"$B$7+{indice}*$D$7" in ws[f"{colonne}11"].value
        assert ws[f"{colonne}27"].value.startswith("=IF($D$7>0,IF($B$7+")
        assert f"$B$7+{indice}*$D$7" in ws[f"{colonne}27"].value

    # Bloc A : titre 10, en-tête 11, matrice 12..23, note 24 ; bloc B : titre 26, en-tête 27,
    # matrice 28..39, note 40.
    assert ws["A10"].value.startswith("Alpha de Jensen — Titre A")
    assert ws["A24"].value.startswith("Lecture :")
    assert ws["A26"].value.startswith("Alpha de Jensen — Titre B")
    assert ws["N23"].value == (
        "=IF(OR($B23=\"\",N$11=\"\"),\"\","
        "('Resultats_CAPM'!$B$16-($B23+'Resultats_CAPM'!$B$20*N$11))*100)"
    )
    assert ws["C28"].value == (
        "=IF(OR($B28=\"\",C$27=\"\"),\"\","
        "('Resultats_CAPM'!$C$16-($B28+'Resultats_CAPM'!$C$20*C$27))*100)"
    )
    assert ws["N39"].value == (
        "=IF(OR($B39=\"\",N$27=\"\"),\"\","
        "('Resultats_CAPM'!$C$16-($B39+'Resultats_CAPM'!$C$20*N$27))*100)"
    )
    assert ws["A40"].value.startswith("Lecture :")
    assert _regles_couleur(ws) == [("C12:N23", 1), ("C28:N39", 1)]
    assert ws["E5"].value == "Unité / commentaire"
    assert "A1:N1" in {str(plage) for plage in ws.merged_cells.ranges}


def test_sensibilite_parametres_transmis_dans_audit(resultat_ref) -> None:
    parametres = ParametresSensibilite(
        rf_min=0.04,
        rf_max=0.06,
        rf_pas=0.005,
        prime_min=0.02,
        prime_max=0.10,
        prime_pas=0.02,
    )
    wb = _charger(
        exporter_excel(resultat_ref, parametres_sensibilite=parametres, horodatage=INSTANT)
    )
    ws = wb[FEUILLE_SENSIBILITE]
    assert ws["B6"].value == pytest.approx(0.04)
    assert ws["C6"].value == pytest.approx(0.06)
    assert ws["D6"].value == pytest.approx(0.005)
    assert ws["B7"].value == pytest.approx(0.02)
    assert ws["C7"].value == pytest.approx(0.10)
    assert ws["D7"].value == pytest.approx(0.02)
    audit = _texte_feuille(wb[FEUILLE_AUDIT])
    assert "Grille de sensibilité — Rf" in audit
    assert "Grille de sensibilité — prime de marché" in audit
    assert "4,00\xa0%" in audit and "6,00\xa0%" in audit and "0,50\xa0%" in audit
    assert "2,00\xa0%" in audit and "10,00\xa0%" in audit


# ---------------------------------------------------------------------------
# Feuille Audit : traçabilité, formules, limites, mentions
# ---------------------------------------------------------------------------


def test_audit_reference_complet(resultat_ref) -> None:
    wb = _charger(exporter_excel(resultat_ref, horodatage=INSTANT))
    ws = wb[FEUILLE_AUDIT]
    assert ws["A1"].value == "MEDAF / CAPM — Audit et traçabilité"
    texte = _texte_feuille(ws)
    valeurs = {
        ws.cell(row=ligne, column=1).value: ws.cell(row=ligne, column=2).value
        for ligne in range(1, ws.max_row + 1)
        if ws.cell(row=ligne, column=1).value is not None
    }

    assert valeurs["Version de l'application"] == VERSION_APPLICATION
    assert valeurs["Horodatage de génération (ISO 8601)"] == "2026-12-31T12:00:00+00:00"
    assert "Scénarios" in valeurs["Mode de calcul"]
    assert ".xlsx" in valeurs["Format du classeur"]
    assert ".xls" in valeurs["Format du classeur"]
    assert valeurs["Empreinte SHA-256 des hypothèses"] == empreinte_hypotheses(resultat_ref)
    assert len(valeurs["Empreinte SHA-256 des hypothèses"]) == 64
    assert valeurs["Source des données"] == SOURCE_CAS_REFERENCE
    assert valeurs["Date d'extraction des données"].startswith("Sans objet")
    assert valeurs["Empreinte du fichier importé (SHA-256)"].startswith("Sans objet")
    assert valeurs["Devise"].startswith("Sans objet")
    assert valeurs["Retraitements"].startswith("Aucun retraitement")

    # Paramètres et résultats de référence, identiques aux formateurs de l'écran.
    a, b = resultat_ref.titre_a, resultat_ref.titre_b
    assert valeurs["Taux sans risque Rf"].startswith("5,00\xa0%")
    assert valeurs["Rendement attendu du marché E(R_M)"] == "10,00\xa0%"
    assert valeurs["Prime de marché"] == "+5,00\xa0pt"
    assert valeurs["Volatilité du marché σ_M"] == "11,62\xa0%"
    assert "± 0,10\xa0pt" in valeurs["Seuil de diagnostic alpha"]
    assert "1E−12" in valeurs["Marge numérique de comparaison"]
    assert f"minimum 3,00\xa0%, maximum 7,00\xa0%, pas 1,00\xa0%." in valeurs[
        "Grille de sensibilité — Rf"
    ]
    assert f"minimum 1,00\xa0%, maximum 9,00\xa0%, pas 2,00\xa0%." in valeurs[
        "Grille de sensibilité — prime de marché"
    ]

    ligne_a = valeurs["Titre A"]
    for attendu in (
        f"Bêta {formater_beta(a.beta)}",
        f"E(R) {formater_pourcentage(a.rendement_attendu)}",
        f"σ {formater_pourcentage(a.ecart_type)}",
        f"requis {formater_pourcentage(a.rendement_requis)}",
        f"alpha {formater_points(a.alpha)}",
        f"Sharpe {formater_sharpe(a.sharpe)}",
        "diagnostic : surévalué",
    ):
        assert attendu in ligne_a
    ligne_b = valeurs["Titre B"]
    for attendu in (
        "Bêta 0,467",
        "E(R) 9,00\xa0%",
        "σ 5,42\xa0%",
        "requis 7,33\xa0%",
        "alpha +1,67\xa0pt",
        "Sharpe 0,738",
        "diagnostic : sous-évalué",
    ):
        assert attendu in ligne_b
    ecarts = valeurs["Écarts A − B"]
    assert "Bêta +1,133" in ecarts
    assert f"alpha {formater_points(resultat_ref.ecart_alpha)}" in ecarts
    assert f"Sharpe {formater_sharpe(resultat_ref.ecart_sharpe)}" in ecarts

    # Formules de référence.
    for libelle in (
        "Rendement attendu",
        "Variance",
        "Covariance",
        "Bêta",
        "Rendement requis",
        "Alpha de Jensen",
        "Ratio de Sharpe",
        "Diagnostic",
    ):
        assert libelle in valeurs, libelle
    assert "sans correction n−1" in valeurs["Variance"]
    assert "α > +0,10 pt" in valeurs["Diagnostic"]

    # Limites, mentions et absence de revendication réglementaire.
    for libelle in (
        "Nature de l'outil",
        "Portée réglementaire",
        "Source des hypothèses",
        "Données de marché",
        "Méthode de calcul",
        "Sensibilité des résultats",
        "Limites statistiques",
        "Liquidité",
        "Ratio de Sharpe",
        "Mention non-conseil",
    ):
        assert libelle in valeurs, libelle
    mention = valeurs["Mention non-conseil"]
    assert MENTION_NON_CONSEIL in mention
    assert MENTION_AMMC in mention
    assert "ammc.ma" in mention
    assert "fictif" in valeurs["Source des hypothèses"]
    assert "pas un conseil en investissement" in valeurs["Nature de l'outil"]
    assert "conforme" not in texte.lower()
    assert "approuv" not in texte.lower()
    for interdit in ("article", "circulaire", "visa"):
        assert interdit not in texte.lower()
    # Toutes les feuilles sont citées dans le journal.
    for feuille in ("Hypotheses_A_B", "Resultats_CAPM", "Sensibilite"):
        assert feuille in texte
    # L'audit est un instantané : il rappelle qu'il n'est pas recalculé.
    assert "Audit" in texte and "recalcul" in texte


def test_audit_metadonnees_personnalisees(resultat_ref) -> None:
    metadonnees = MetadonneesExport(
        source="Fichier test.csv",
        date_extraction="2026-01-15T10:00:00+01:00",
        empreinte_fichier="b" * 64,
        devise="MAD",
        retraitements=("Prix ajustés", "Fréquence hebdomadaire"),
    )
    wb = _charger(exporter_excel(resultat_ref, metadonnees=metadonnees, horodatage=INSTANT))
    ws = wb[FEUILLE_AUDIT]
    valeurs = {
        ws.cell(row=ligne, column=1).value: ws.cell(row=ligne, column=2).value
        for ligne in range(1, ws.max_row + 1)
        if ws.cell(row=ligne, column=1).value is not None
    }
    assert valeurs["Source des données"] == "Fichier test.csv"
    assert valeurs["Date d'extraction des données"] == "2026-01-15T10:00:00+01:00"
    assert valeurs["Empreinte du fichier importé (SHA-256)"] == "b" * 64
    assert valeurs["Devise"] == "MAD"
    assert valeurs["Retraitements"] == "Prix ajustés; Fréquence hebdomadaire"
    # L'audit rappelle la source personnalisée ; la mention fictive ne s'applique pas.
    assert "fictif" not in valeurs["Source des hypothèses"].lower()


def test_audit_scenarios_manuels(resultat_ref) -> None:
    from dataclasses import replace

    scenarios = list(resultat_ref.scenarios)
    scenarios[0] = replace(scenarios[0], probabilite=0.35)
    scenarios[1] = replace(scenarios[1], probabilite=0.35)
    from core import RF_REFERENCE, calculer_capm

    resultat = calculer_capm(scenarios, RF_REFERENCE)
    wb = _charger(exporter_excel(resultat, horodatage=INSTANT))
    ws = wb[FEUILLE_AUDIT]
    valeurs = {
        ws.cell(row=ligne, column=1).value: ws.cell(row=ligne, column=2).value
        for ligne in range(1, ws.max_row + 1)
        if ws.cell(row=ligne, column=1).value is not None
    }
    assert valeurs["Source des données"] == SOURCE_SCENARIOS_MANNUELS
    assert "fictif" not in valeurs["Source des hypothèses"].lower()
    # L'empreinte change avec les hypothèses.
    assert valeurs["Empreinte SHA-256 des hypothèses"] != empreinte_hypotheses(resultat_ref)


def test_audit_signale_les_cas_limites(resultat_ref) -> None:
    # Titre B à rendement constant : σ_B = 0, ratio de Sharpe « n.d. ».
    from core import RF_REFERENCE, Scenario, calculer_capm

    scenarios = [
        Scenario(nom="Bas", probabilite=0.50, r_marche=-0.10, r_a=-0.05, r_b=0.05),
        Scenario(nom="Haut", probabilite=0.50, r_marche=0.30, r_a=0.55, r_b=0.05),
    ]
    resultat = calculer_capm(scenarios, RF_REFERENCE)
    wb = _charger(exporter_excel(resultat, horodatage=INSTANT))
    ws = wb[FEUILLE_AUDIT]
    valeurs = {
        ws.cell(row=ligne, column=1).value: ws.cell(row=ligne, column=2).value
        for ligne in range(1, ws.max_row + 1)
        if ws.cell(row=ligne, column=1).value is not None
    }
    assert "Sharpe n.d." in valeurs["Titre B"]
    assert resultat.ecart_sharpe is None
    assert "Sharpe n.d." in valeurs["Écarts A − B"]


def test_resultats_formules_sharpe_et_diagnostic_pour_sigma_nul() -> None:
    # Les formules Excel prévoient explicitement le cas σ = 0 et le seuil paramétré.
    from core import RF_REFERENCE, Scenario, calculer_capm

    scenarios = [
        Scenario(nom="Bas", probabilite=0.50, r_marche=-0.10, r_a=-0.05, r_b=0.05),
        Scenario(nom="Haut", probabilite=0.50, r_marche=0.30, r_a=0.55, r_b=0.05),
    ]
    resultat = calculer_capm(scenarios, RF_REFERENCE)
    wb = _charger(exporter_excel(resultat, horodatage=INSTANT))
    ws = wb[FEUILLE_HYPOTHESES]
    assert ws["B5"].value == pytest.approx(resultat.rf)
    resultats = wb[FEUILLE_RESULTATS]
    # Formules inchangées et robustes au σ nul.
    assert resultats["C23"].value.startswith("=IF(C18>")
    assert "n.d." in resultats["C23"].value
    assert resultats["D23"].value.startswith("=IF(AND(ISNUMBER(B23),ISNUMBER(C23))")
    # Le classeur reste ouvrable et les cellules d'hypothèses reflètent les scénarios.
    assert wb[FEUILLE_HYPOTHESES]["E11"].value == pytest.approx(0.05)
    assert wb[FEUILLE_HYPOTHESES]["E12"].value == pytest.approx(0.05)
    assert wb[FEUILLE_HYPOTHESES]["E13"].value is None


# ---------------------------------------------------------------------------
# Validation des entrées
# ---------------------------------------------------------------------------


def test_export_excel_types_invalides(resultat_ref) -> None:
    with pytest.raises(TypeError, match="CAPMResult"):
        exporter_excel(None)  # type: ignore[arg-type]
    with pytest.raises(TypeError, match="CAPMResult"):
        exporter_excel("resultat")  # type: ignore[arg-type]
    with pytest.raises(TypeError, match="MetadonneesExport"):
        exporter_excel(resultat_ref, metadonnees="test")  # type: ignore[arg-type]
    with pytest.raises(TypeError, match="ParametresSensibilite"):
        exporter_excel(resultat_ref, parametres_sensibilite="grille")  # type: ignore[arg-type]
    with pytest.raises(TypeError, match="datetime"):
        exporter_excel(resultat_ref, horodatage="2026-12-31")  # type: ignore[arg-type]


def test_export_excel_sans_horodatage_utilise_maintenant(resultat_ref) -> None:
    from datetime import datetime as dt

    avant = dt.now(timezone.utc).replace(tzinfo=None)
    wb = _charger(exporter_excel(resultat_ref))
    apres = dt.now(timezone.utc).replace(tzinfo=None)
    cree = wb.properties.created
    assert cree is not None
    assert avant.replace(microsecond=0) <= cree.replace(microsecond=0) <= apres
    assert wb.properties.modified is not None
    ws = wb[FEUILLE_AUDIT]
    horodatage = ws["B6"].value
    assert isinstance(horodatage, str)
    assert horodatage.startswith(str(cree.year))
    assert "T" in horodatage


def test_export_excel_n_ecrit_aucun_fichier_sur_le_disque(resultat_ref, tmp_path) -> None:
    # L'export retourne des octets en mémoire et ne dépend pas du répertoire de travail.
    contenu = exporter_excel(resultat_ref, horodatage=INSTANT)
    assert len(contenu) > 10_000
    assert list(tmp_path.iterdir()) == []
