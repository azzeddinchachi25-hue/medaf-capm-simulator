"""Export PDF exécutif A4 (rapport pédagogique MEDAF/CAPM)."""

from __future__ import annotations

import os
from datetime import datetime
from functools import lru_cache, partial
from io import BytesIO
from typing import Any, Sequence
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.colors import HexColor
from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import cm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas
from reportlab.platypus import (
    HRFlowable,
    Image,
    KeepTogether,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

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
    lignes_source,
    limites_et_avertissements,
    metadonnees_scenarios,
    normaliser_horodatage,
    paragraphes_synthese,
)
from .graphiques import (
    HAUTEUR_IMAGE_BARRES,
    HAUTEUR_IMAGE_SML,
    LARGEUR_IMAGE,
    image_barres_png,
    image_sml_png,
)

COULEUR_TEXTE = "#0f172a"
COULEUR_MUTED = "#475569"
COULEUR_BLEU = "#2563eb"
COULEUR_BLEU_FONCE = "#1e3a8a"
COULEUR_ORANGE = "#d97706"
COULEUR_VERT = "#0b7a53"
COULEUR_ROUGE = "#b42318"
COULEUR_GRIS = "#64748b"
COULEUR_AMBRE_FONCE = "#92400e"
COULEUR_LIGNE = "#cbd5e1"

COULEUR_DIAGNOSTIC = {
    Diagnostic.SOUS_EVALUE: COULEUR_VERT,
    Diagnostic.SUR_EVALUE: COULEUR_ROUGE,
    Diagnostic.EQUILIBRE: COULEUR_GRIS,
}

LARGEUR_CONTENU_CM = 17.6
LARGEUR_IMAGES_CM = 16.8

_POLICES: dict[str, Any] = {"enregistre": False, "ttf": False}


# ---------------------------------------------------------------------------
# Polices et échappement
# ---------------------------------------------------------------------------

_CANDIDATS_POLICES = (
    (
        lambda: os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts", "segoeui.ttf"),
        lambda: os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts", "segoeuib.ttf"),
        lambda: os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts", "segoeuii.ttf"),
    ),
    (
        lambda: os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts", "arial.ttf"),
        lambda: os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts", "arialbd.ttf"),
        lambda: os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts", "ariali.ttf"),
    ),
    (
        lambda: "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        lambda: "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        lambda: "/usr/share/fonts/truetype/dejavu/DejaVuSans-Oblique.ttf",
    ),
    (
        lambda: "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
        lambda: "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
        lambda: "/usr/share/fonts/truetype/liberation/LiberationSans-Italic.ttf",
    ),
    (
        lambda: "/usr/share/fonts/truetype/liberation2/LiberationSans-Regular.ttf",
        lambda: "/usr/share/fonts/truetype/liberation2/LiberationSans-Bold.ttf",
        lambda: "/usr/share/fonts/truetype/liberation2/LiberationSans-Italic.ttf",
    ),
)


def _enregistrer_polices() -> None:
    if _POLICES["enregistre"]:
        return
    for chemins in _CANDIDATS_POLICES:
        try:
            normal, gras, italique = (chemin() for chemin in chemins)
        except Exception:
            continue
        if os.path.exists(normal) and os.path.exists(gras):
            try:
                pdfmetrics.registerFont(TTFont("CAPM", normal))
                pdfmetrics.registerFont(TTFont("CAPM-Bold", gras))
                chemin_italique = italique if os.path.exists(italique) else normal
                pdfmetrics.registerFont(TTFont("CAPM-Italic", chemin_italique))
                pdfmetrics.registerFontFamily(
                    "CAPM",
                    normal="CAPM",
                    bold="CAPM-Bold",
                    italic="CAPM-Italic",
                    boldItalic="CAPM-Bold",
                )
                _POLICES.update(
                    {
                        "enregistre": True,
                        "ttf": True,
                        "normale": "CAPM",
                        "gras": "CAPM-Bold",
                        "italique": "CAPM-Italic",
                    }
                )
                return
            except Exception:
                continue
    _POLICES.update(
        {
            "enregistre": True,
            "ttf": False,
            "normale": "Helvetica",
            "gras": "Helvetica-Bold",
            "italique": "Helvetica-Oblique",
        }
    )


_REMPLACEMENTS_FALLBACK = {
    "\u202f": " ",
    "\u00a0": " ",
    "\u2212": "-",
    "\u2011": "-",
    "\u2013": "-",
    "\u2014": "—",
    "β": "bêta ",
    "α": "alpha ",
    "σ": "sigma ",
    "Σ": "Somme ",
    "²": "²",
    "·": "·",
    "≤": "<=",
    "≥": ">=",
    "→": "->",
}


def _echapper(texte: Any) -> str:
    texte = str(texte)
    if not _POLICES["ttf"]:
        for source, cible in _REMPLACEMENTS_FALLBACK.items():
            texte = texte.replace(source, cible)
    return escape(texte)


# ---------------------------------------------------------------------------
# Styles
# ---------------------------------------------------------------------------


@lru_cache(maxsize=1)
def _styles() -> dict[str, ParagraphStyle]:
    _enregistrer_polices()
    normale = _POLICES["normale"]
    gras = _POLICES["gras"]
    italique = _POLICES["italique"]
    base = ParagraphStyle(
        "base",
        fontName=normale,
        fontSize=9.4,
        leading=13.0,
        textColor=HexColor(COULEUR_TEXTE),
        alignment=TA_LEFT,
        spaceAfter=3,
    )
    return {
        "titre": ParagraphStyle(
            "titre",
            parent=base,
            fontName=gras,
            fontSize=21.5,
            leading=25.5,
            textColor=HexColor(COULEUR_TEXTE),
            spaceAfter=2,
        ),
        "sous_titre": ParagraphStyle(
            "sous_titre",
            parent=base,
            fontName=gras,
            fontSize=11.2,
            leading=14.5,
            textColor=HexColor(COULEUR_BLEU),
            spaceAfter=3,
        ),
        "meta": ParagraphStyle(
            "meta",
            parent=base,
            fontSize=8.4,
            leading=11.0,
            textColor=HexColor(COULEUR_MUTED),
            spaceAfter=2,
        ),
        "section": ParagraphStyle(
            "section",
            parent=base,
            fontName=gras,
            fontSize=13.6,
            leading=16.8,
            textColor=HexColor(COULEUR_TEXTE),
            spaceBefore=8,
            spaceAfter=1,
            keepWithNext=1,
        ),
        "sous_section": ParagraphStyle(
            "sous_section",
            parent=base,
            fontName=gras,
            fontSize=10.2,
            leading=13.0,
            textColor=HexColor(COULEUR_BLEU_FONCE),
            spaceBefore=7,
            spaceAfter=3,
            keepWithNext=1,
        ),
        "corps": ParagraphStyle(
            "corps",
            parent=base,
            fontSize=9.5,
            leading=13.4,
            spaceAfter=5,
        ),
        "note": ParagraphStyle(
            "note",
            parent=base,
            fontName=italique,
            fontSize=8.1,
            leading=10.8,
            textColor=HexColor(COULEUR_MUTED),
            spaceAfter=3,
        ),
        "legende": ParagraphStyle(
            "legende",
            parent=base,
            fontName=italique,
            fontSize=8.0,
            leading=10.5,
            textColor=HexColor(COULEUR_MUTED),
            alignment=TA_CENTER,
            spaceAfter=0,
        ),
        "puce": ParagraphStyle(
            "puce",
            parent=base,
            fontSize=8.8,
            leading=12.2,
            leftIndent=11,
            bulletIndent=1,
            bulletFontName=normale,
            spaceAfter=3,
        ),
        "entete_tableau": ParagraphStyle(
            "entete_tableau",
            parent=base,
            fontName=gras,
            fontSize=8.1,
            leading=10.2,
            textColor=HexColor("#ffffff"),
            alignment=TA_CENTER,
            spaceAfter=0,
        ),
        "cellule": ParagraphStyle(
            "cellule",
            parent=base,
            fontSize=8.2,
            leading=10.4,
            spaceAfter=0,
        ),
        "cellule_gras": ParagraphStyle(
            "cellule_gras",
            parent=base,
            fontName=gras,
            fontSize=8.2,
            leading=10.4,
            spaceAfter=0,
        ),
        "cellule_droite": ParagraphStyle(
            "cellule_droite",
            parent=base,
            fontSize=8.2,
            leading=10.4,
            alignment=TA_RIGHT,
            spaceAfter=0,
        ),
        "cellule_centre": ParagraphStyle(
            "cellule_centre",
            parent=base,
            fontSize=8.2,
            leading=10.4,
            alignment=TA_CENTER,
            spaceAfter=0,
        ),
        "cellule_gras_centre": ParagraphStyle(
            "cellule_gras_centre",
            parent=base,
            fontName=gras,
            fontSize=8.2,
            leading=10.4,
            alignment=TA_CENTER,
            spaceAfter=0,
        ),
        "unite": ParagraphStyle(
            "unite",
            parent=base,
            fontName=italique,
            fontSize=7.7,
            leading=10.0,
            textColor=HexColor(COULEUR_MUTED),
            spaceAfter=0,
        ),
        "unite_centre": ParagraphStyle(
            "unite_centre",
            parent=base,
            fontName=italique,
            fontSize=7.7,
            leading=10.0,
            textColor=HexColor(COULEUR_MUTED),
            alignment=TA_CENTER,
            spaceAfter=0,
        ),
        "carte_entete": ParagraphStyle(
            "carte_entete",
            parent=base,
            fontSize=8.6,
            leading=11.0,
            spaceAfter=2,
        ),
        "carte_detail": ParagraphStyle(
            "carte_detail",
            parent=base,
            fontSize=8.3,
            leading=11.2,
            textColor=HexColor("#334155"),
            spaceAfter=0,
        ),
        "encadre": ParagraphStyle(
            "encadre",
            parent=base,
            fontSize=8.9,
            leading=12.2,
            textColor=HexColor(COULEUR_TEXTE),
            spaceAfter=0,
        ),
        "tracabilite": ParagraphStyle(
            "tracabilite",
            parent=base,
            fontSize=7.5,
            leading=9.8,
            spaceAfter=0,
        ),
        "tracabilite_gras": ParagraphStyle(
            "tracabilite_gras",
            parent=base,
            fontName=gras,
            fontSize=7.5,
            leading=9.8,
            spaceAfter=0,
        ),
    }


# ---------------------------------------------------------------------------
# Canvas numéroté (en-tête et pied de page sur chaque page)
# ---------------------------------------------------------------------------


class _CanevasNumerote(canvas.Canvas):
    def __init__(
        self,
        *args: Any,
        date_courte: str = "",
        horodatage: datetime | None = None,
        **kwargs: Any,
    ) -> None:
        super().__init__(*args, **kwargs)
        self._sauvegardes: list[dict[str, Any]] = []
        self._date_courte = date_courte
        if horodatage is not None:
            self._appliquer_horodatage(normaliser_horodatage(horodatage))

    def _appliquer_horodatage(self, date: datetime) -> None:
        """Aligne CreationDate/ModDate du PDF sur l'horodatage de génération."""
        horodatage_pdf = self._doc._timeStamp
        horodatage_pdf.YMDhms = (
            date.year,
            date.month,
            date.day,
            date.hour,
            date.minute,
            date.second,
        )
        decalage = date.utcoffset()
        minutes = 0 if decalage is None else int(decalage.total_seconds() // 60)
        signe = -1 if minutes < 0 else 1
        minutes_absolus = abs(minutes)
        horodatage_pdf.dhh = signe * (minutes_absolus // 60)
        horodatage_pdf.dmm = minutes_absolus % 60
        horodatage_pdf.t = date.timestamp()

    def showPage(self) -> None:  # noqa: N802 (API reportlab)
        self._sauvegardes.append(dict(self.__dict__))
        self._startPage()

    def save(self) -> None:
        total = len(self._sauvegardes)
        for etat in self._sauvegardes:
            self.__dict__.update(etat)
            self._dessiner_entete_pied(total)
            super().showPage()
        super().save()

    def _dessiner_entete_pied(self, total: int) -> None:
        largeur, hauteur = self._pagesize
        self.saveState()
        couleur_texte = HexColor(COULEUR_TEXTE)
        couleur_muted = HexColor(COULEUR_MUTED)
        couleur_ligne = HexColor(COULEUR_LIGNE)

        # En-tête
        self.setFont(_POLICES["gras"], 7.8)
        self.setFillColor(couleur_texte)
        self.drawString(1.7 * cm, hauteur - 1.05 * cm, "MEDAF / CAPM — Comparaison des titres A et B")
        self.setFont(_POLICES["normale"], 7.5)
        self.setFillColor(couleur_muted)
        texte_droit = f"Rapport exécutif · version {VERSION_APPLICATION}"
        if self._date_courte:
            texte_droit += f" · {self._date_courte}"
        self.drawRightString(largeur - 1.7 * cm, hauteur - 1.05 * cm, texte_droit)
        self.setStrokeColor(couleur_ligne)
        self.setLineWidth(0.5)
        self.line(1.7 * cm, hauteur - 1.27 * cm, largeur - 1.7 * cm, hauteur - 1.27 * cm)

        # Pied
        self.line(1.7 * cm, 1.28 * cm, largeur - 1.7 * cm, 1.28 * cm)
        self.setFont(_POLICES["normale"], 7.2)
        self.setFillColor(couleur_muted)
        self.drawString(
            1.7 * cm,
            0.82 * cm,
            "Outil pédagogique — pas un conseil en investissement · ammc.ma",
        )
        self.drawRightString(largeur - 1.7 * cm, 0.82 * cm, f"Page {self._pageNumber} / {total}")
        self.restoreState()


# ---------------------------------------------------------------------------
# Blocs de contenu
# ---------------------------------------------------------------------------


def _par(texte: Any, style: ParagraphStyle, *, markup: bool = False) -> Paragraph:
    return Paragraph(str(texte) if markup else _echapper(texte), style)


def _titre_section(texte: str, styles: dict[str, ParagraphStyle]) -> list[Any]:
    return [
        _par(texte, styles["section"]),
        HRFlowable(
            width="100%",
            thickness=0.6,
            color=HexColor(COULEUR_LIGNE),
            spaceBefore=1,
            spaceAfter=6,
            hAlign="LEFT",
        ),
    ]


def _sous_titre(texte: str, styles: dict[str, ParagraphStyle]) -> Paragraph:
    return _par(texte, styles["sous_section"])


def _tableau(
    donnees: list[list[Any]],
    largeurs_cm: Sequence[float],
    styles: dict[str, ParagraphStyle],
    *,
    fonds_lignes: Sequence[str] | None = None,
) -> Table:
    table = Table(donnees, colWidths=[largeur * cm for largeur in largeurs_cm], repeatRows=1, hAlign="LEFT")
    commandes: list[Any] = [
        ("BACKGROUND", (0, 0), (-1, 0), HexColor(COULEUR_BLEU_FONCE)),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 4.5),
        ("RIGHTPADDING", (0, 0), (-1, -1), 4.5),
        ("TOPPADDING", (0, 0), (-1, -1), 3.2),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3.2),
        ("LINEBELOW", (0, 0), (-1, 0), 0.6, HexColor("#1e3a8a")),
    ]
    if fonds_lignes is not None:
        for indice, fond in enumerate(fonds_lignes, start=1):
            if fond:
                commandes.append(("BACKGROUND", (0, indice), (-1, indice), HexColor(fond)))
    commandes.extend(
        [
            ("GRID", (0, 0), (-1, -1), 0.4, HexColor(COULEUR_LIGNE)),
            ("BOX", (0, 0), (-1, -1), 0.5, HexColor(COULEUR_LIGNE)),
        ]
    )
    table.setStyle(TableStyle(commandes))
    return table


def _tableau_parametres(resultat: CAPMResult, styles: dict[str, ParagraphStyle]) -> Table:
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
    donnees: list[list[Any]] = [
        [_par("Paramètre", styles["entete_tableau"]), _par("Valeur", styles["entete_tableau"])]
    ]
    fonds: list[str] = []
    for indice, (libelle, valeur) in enumerate(lignes):
        donnees.append(
            [
                _par(libelle, styles["cellule_gras"]),
                _par(valeur, styles["cellule"]),
            ]
        )
        fonds.append("#f8fafc" if indice % 2 == 1 else "#ffffff")
    return _tableau(donnees, (6.2, 11.4), styles, fonds_lignes=fonds)


def _tableau_scenarios(resultat: CAPMResult, styles: dict[str, ParagraphStyle]) -> Table:
    donnees: list[list[Any]] = [
        [
            _par("Scénario", styles["entete_tableau"]),
            _par("P", styles["entete_tableau"]),
            _par("R_M", styles["entete_tableau"]),
            _par("R_A", styles["entete_tableau"]),
            _par("R_B", styles["entete_tableau"]),
        ]
    ]
    fonds: list[str] = []
    for indice, scenario in enumerate(resultat.scenarios):
        donnees.append(
            [
                _par(scenario.nom, styles["cellule_gras"]),
                _par(formater_probabilite(scenario.probabilite), styles["cellule_centre"]),
                _par(formater_pourcentage(scenario.r_marche), styles["cellule_droite"]),
                _par(formater_pourcentage(scenario.r_a), styles["cellule_droite"]),
                _par(formater_pourcentage(scenario.r_b), styles["cellule_droite"]),
            ]
        )
        fonds.append("#f8fafc" if indice % 2 == 1 else "#ffffff")
    donnees.append(
        [
            _par("ΣP (contrôle)", styles["cellule_gras"]),
            _par(formater_probabilite(resultat.somme_probabilites), styles["cellule_gras_centre"]),
            _par("—", styles["cellule_gras_centre"]),
            _par("—", styles["cellule_gras_centre"]),
            _par("—", styles["cellule_gras_centre"]),
        ]
    )
    fonds.append("#f1f5f9")
    return _tableau(donnees, (4.4, 2.6, 3.6, 3.5, 3.5), styles, fonds_lignes=fonds)


def _tableau_formules(styles: dict[str, ParagraphStyle]) -> Table:
    donnees: list[list[Any]] = [
        [_par("Grandeur", styles["entete_tableau"]), _par("Formule appliquée", styles["entete_tableau"])]
    ]
    fonds: list[str] = []
    for indice, (libelle, expression) in enumerate(formules_reference()):
        donnees.append(
            [
                _par(libelle, styles["cellule_gras"]),
                _par(expression, styles["cellule"]),
            ]
        )
        fonds.append("#f8fafc" if indice % 2 == 1 else "#ffffff")
    return _tableau(donnees, (4.0, 13.6), styles, fonds_lignes=fonds)


def _tableau_resultats(resultat: CAPMResult, styles: dict[str, ParagraphStyle]) -> Table:
    a, b = resultat.titre_a, resultat.titre_b
    couleur_a = COULEUR_DIAGNOSTIC[a.diagnostic]
    couleur_b = COULEUR_DIAGNOSTIC[b.diagnostic]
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
            couleur_a,
            couleur_b,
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
            couleur_a,
            couleur_b,
        ),
    ]
    donnees: list[list[Any]] = [
        [
            _par("Indicateur", styles["entete_tableau"]),
            _par("Titre A", styles["entete_tableau"]),
            _par("Titre B", styles["entete_tableau"]),
            _par("Écart (A − B)", styles["entete_tableau"]),
            _par("Unité", styles["entete_tableau"]),
        ]
    ]
    fonds: list[str] = []
    for indice, (libelle, valeur_a, valeur_b, ecart, unite, couleur_cell_a, couleur_cell_b) in enumerate(lignes):
        est_diagnostic = libelle == "Diagnostic"
        if couleur_cell_a:
            texte_a = (
                f"<font color='{couleur_cell_a}'><b>{_echapper(valeur_a)}</b></font>"
            )
            texte_b = (
                f"<font color='{couleur_cell_b}'><b>{_echapper(valeur_b)}</b></font>"
            )
            para_a = Paragraph(texte_a, styles["cellule_droite"])
            para_b = Paragraph(texte_b, styles["cellule_droite"])
        else:
            para_a = _par(valeur_a, styles["cellule_droite"])
            para_b = _par(valeur_b, styles["cellule_droite"])
        donnees.append(
            [
                _par(libelle, styles["cellule_gras"]),
                para_a,
                para_b,
                _par(
                    ecart,
                    styles["cellule_gras_centre"] if est_diagnostic else styles["cellule_droite"],
                ),
                _par(
                    unite,
                    styles["unite_centre"] if est_diagnostic else styles["unite"],
                ),
            ]
        )
        fonds.append("#f8fafc" if indice % 2 == 1 else "#ffffff")
    return _tableau(donnees, (4.6, 3.1, 3.1, 3.1, 3.7), styles, fonds_lignes=fonds)


def _tableau_tracabilite(
    resultat: CAPMResult,
    metadonnees: MetadonneesExport,
    horodatage: datetime,
    empreinte: str,
    styles: dict[str, ParagraphStyle],
) -> Table:
    lignes = list(lignes_source(metadonnees))
    lignes.extend(
        [
            ("Date de génération (ISO 8601)", formater_horodatage(horodatage)),
            ("Version de l'application", VERSION_APPLICATION),
            ("Empreinte SHA-256 des hypothèses", empreinte),
            ("Format", "PDF exécutif A4 ; graphiques intégrés en images PNG."),
        ]
    )
    donnees: list[list[Any]] = [
        [
            _par("Élément de traçabilité", styles["entete_tableau"]),
            _par("Valeur", styles["entete_tableau"]),
        ]
    ]
    fonds: list[str] = []
    for indice, (libelle, valeur) in enumerate(lignes):
        donnees.append(
            [
                _par(libelle, styles["tracabilite_gras"]),
                _par(valeur, styles["tracabilite"]),
            ]
        )
        fonds.append("#f8fafc" if indice % 2 == 1 else "#ffffff")
    return _tableau(donnees, (4.5, 13.1), styles, fonds_lignes=fonds)


def _encadre_non_conseil(styles: dict[str, ParagraphStyle]) -> Table:
    texte = (
        f"<font color='{COULEUR_AMBRE_FONCE}'><b>{_echapper(MENTION_NON_CONSEIL)}</b></font> "
        f"{_echapper(MENTION_AMMC)} Les résultats dépendent entièrement des hypothèses retenues "
        "et ne constituent ni une recommandation ni une garantie de performance."
    )
    table = Table([[Paragraph(texte, styles["encadre"])]], colWidths=[LARGEUR_CONTENU_CM * cm], hAlign="LEFT")
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), HexColor("#fef3c7")),
                ("LINEBEFORE", (0, 0), (0, -1), 3.0, HexColor(COULEUR_ORANGE)),
                ("BOX", (0, 0), (-1, -1), 0.5, HexColor("#fde68a")),
                ("LEFTPADDING", (0, 0), (-1, -1), 9),
                ("RIGHTPADDING", (0, 0), (-1, -1), 9),
                ("TOPPADDING", (0, 0), (-1, -1), 7),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
            ]
        )
    )
    return table


def _cartes_actifs(resultat: CAPMResult, styles: dict[str, ParagraphStyle]) -> Table:
    cellules: list[Any] = []
    configurations = (
        (resultat.titre_a, "EFF6FF", COULEUR_BLEU, "#1D4ED8"),
        (resultat.titre_b, "FFF7ED", COULEUR_ORANGE, "#B45309"),
    )
    cellules_gauche: list[Any] = []
    cellules_droite: list[Any] = []
    for index, (actif, fond, accent, couleur_nom) in enumerate(configurations):
        couleur_diag = COULEUR_DIAGNOSTIC[actif.diagnostic]
        entete = Paragraph(
            f"<font color='{couleur_nom}'><b>{_echapper(actif.libelle.upper())}</b></font>"
            f"&nbsp;&nbsp;<font color='{couleur_diag}'><b>{_echapper(actif.diagnostic.libelle.upper())}</b></font>",
            styles["carte_entete"],
        )
        style_alpha = ParagraphStyle(
            f"alpha_{index}",
            parent=styles["cellule"],
            fontName=_POLICES["gras"],
            fontSize=17.5,
            leading=21.0,
            textColor=HexColor(couleur_diag),
            spaceAfter=2,
        )
        alpha = Paragraph(
            _echapper(f"α = {formater_points(actif.alpha)}"),
            style_alpha,
        )
        detail = Paragraph(
            _echapper(
                f"E(R) {formater_pourcentage(actif.rendement_attendu)}  ·  "
                f"Requis {formater_pourcentage(actif.rendement_requis)}  ·  "
                f"β {formater_beta(actif.beta)}  ·  Sharpe {formater_sharpe(actif.sharpe)}"
            ),
            styles["carte_detail"],
        )
        contenu = [entete, alpha, detail]
        if index == 0:
            cellules_gauche = contenu
        else:
            cellules_droite = contenu

    donnees = [[cellules_gauche, "", cellules_droite]]
    table = Table(donnees, colWidths=[8.5 * cm, 0.6 * cm, 8.5 * cm], hAlign="LEFT")
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (0, 0), HexColor("#eff6ff")),
                ("BACKGROUND", (2, 0), (2, 0), HexColor("#fff7ed")),
                ("LINEBEFORE", (0, 0), (0, 0), 3.0, HexColor(COULEUR_BLEU)),
                ("LINEBEFORE", (2, 0), (2, 0), 3.0, HexColor(COULEUR_ORANGE)),
                ("LINEAFTER", (0, 0), (0, 0), 0.5, HexColor("#e2e8f0")),
                ("LINEAFTER", (2, 0), (2, 0), 0.5, HexColor("#e2e8f0")),
                ("LINEABOVE", (0, 0), (0, 0), 0.5, HexColor("#e2e8f0")),
                ("LINEABOVE", (2, 0), (2, 0), 0.5, HexColor("#e2e8f0")),
                ("LINEBELOW", (0, 0), (0, 0), 0.5, HexColor("#e2e8f0")),
                ("LINEBELOW", (2, 0), (2, 0), 0.5, HexColor("#e2e8f0")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (0, 0), 9),
                ("RIGHTPADDING", (0, 0), (0, 0), 9),
                ("LEFTPADDING", (2, 0), (2, 0), 9),
                ("RIGHTPADDING", (2, 0), (2, 0), 9),
                ("TOPPADDING", (0, 0), (-1, -1), 7),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
            ]
        )
    )
    return table


def _image_flowable(png: bytes, hauteur_px: int, largeur_cm: float = LARGEUR_IMAGES_CM) -> Image:
    largeur = largeur_cm * cm
    hauteur = largeur * hauteur_px / LARGEUR_IMAGE
    return Image(BytesIO(png), width=largeur, height=hauteur)


# ---------------------------------------------------------------------------
# API publique
# ---------------------------------------------------------------------------


def exporter_pdf(
    resultat: CAPMResult,
    *,
    metadonnees: MetadonneesExport | None = None,
    horodatage: datetime | None = None,
) -> bytes:
    """Génère le rapport exécutif PDF et retourne son contenu binaire."""
    if not isinstance(resultat, CAPMResult):
        raise TypeError("resultat doit être un CAPMResult.")
    date_generation = normaliser_horodatage(horodatage)
    if metadonnees is None:
        metadonnees = metadonnees_scenarios(resultat)
    if not isinstance(metadonnees, MetadonneesExport):
        raise TypeError("metadonnees doit être un MetadonneesExport ou None.")
    empreinte = empreinte_hypotheses(resultat)

    _enregistrer_polices()
    styles = _styles()

    histoire: list[Any] = []
    histoire.append(_par("Analyse MEDAF / CAPM", styles["titre"]))
    histoire.append(
        _par(
            "Comparaison des titres A et B — scénarios, droite SML et alpha de Jensen",
            styles["sous_titre"],
        )
    )
    histoire.append(
        _par(
            f"Rapport exécutif · version {VERSION_APPLICATION} · généré le "
            f"{formater_horodatage(date_generation)}",
            styles["meta"],
        )
    )
    histoire.append(Spacer(1, 7))
    histoire.append(_encadre_non_conseil(styles))
    histoire.append(Spacer(1, 8))
    histoire.append(_cartes_actifs(resultat, styles))
    histoire.append(Spacer(1, 8))

    # --- Synthèse exécutive ---
    histoire.extend(_titre_section("1. Synthèse exécutive", styles))
    for paragraphe in paragraphes_synthese(resultat):
        histoire.append(_par(paragraphe, styles["corps"]))

    # --- Hypothèses et méthode ---
    histoire.extend(_titre_section("2. Hypothèses et méthode", styles))
    histoire.append(_sous_titre("Paramètres du marché", styles))
    histoire.append(_tableau_parametres(resultat, styles))
    histoire.append(Spacer(1, 6))
    histoire.append(_sous_titre("Scénarios retenus", styles))
    histoire.append(_tableau_scenarios(resultat, styles))
    histoire.append(Spacer(1, 4))
    histoire.append(
        _par(
            "P est une probabilité en fraction (0,30 = 30 %). Les probabilités acceptées sont utilisées "
            "telles quelles, sans renormalisation automatique ; la somme est contrôlée dans la tolérance "
            f"± {formater_nombre(resultat.tolerance_somme_p, 4)}.",
            styles["note"],
        )
    )
    histoire.append(_sous_titre("Formules appliquées", styles))
    histoire.append(_tableau_formules(styles))
    histoire.append(Spacer(1, 8))

    # --- Résultats ---
    histoire.extend(_titre_section("3. Résultats comparatifs", styles))
    histoire.append(_tableau_resultats(resultat, styles))
    histoire.append(Spacer(1, 4))
    histoire.append(
        _par(
            "Les valeurs de ce rapport sont produites par le même moteur de calcul que l'écran et le "
            "classeur Excel ; le formatage français est partagé.",
            styles["note"],
        )
    )

    # --- Graphiques ---
    histoire.append(PageBreak())
    histoire.extend(_titre_section("4. Graphiques", styles))
    histoire.append(_sous_titre("Droite de marché (SML)", styles))
    png_sml = image_sml_png(resultat)
    histoire.append(
        KeepTogether(
            [
                _image_flowable(png_sml, HAUTEUR_IMAGE_SML),
                Spacer(1, 2),
                _par(
                    "Figure 1 — Droite de marché (SML) : Rf, marché M, titres A et B, rendements requis "
                    "et alpha de Jensen.",
                    styles["legende"],
                ),
            ]
        )
    )
    histoire.append(Spacer(1, 6))
    histoire.append(_sous_titre("Rendement attendu vs rendement requis", styles))
    png_barres = image_barres_png(resultat)
    histoire.append(
        KeepTogether(
            [
                _image_flowable(png_barres, HAUTEUR_IMAGE_BARRES),
                Spacer(1, 2),
                _par(
                    "Figure 2 — Rendement attendu vs rendement requis par titre ; l'écart affiché est "
                    "l'alpha de Jensen en points de pourcentage.",
                    styles["legende"],
                ),
            ]
        )
    )

    # --- Limites et avertissement ---
    histoire.append(Spacer(1, 4))
    histoire.extend(_titre_section("5. Limites et avertissement", styles))
    for libelle, texte in limites_et_avertissements(resultat, metadonnees):
        histoire.append(
            Paragraph(
                f"<b>{_echapper(libelle)} :</b> {_echapper(texte)}",
                styles["puce"],
                bulletText="•",
            )
        )
    histoire.append(Spacer(1, 5))
    histoire.append(_sous_titre("Sources et traçabilité", styles))
    histoire.append(_tableau_tracabilite(resultat, metadonnees, date_generation, empreinte, styles))
    histoire.append(Spacer(1, 8))
    histoire.append(
        _par(
            "Fin du rapport — outil pédagogique, pas un conseil en investissement · ammc.ma",
            styles["legende"],
        )
    )

    tampon = BytesIO()
    doc = SimpleDocTemplate(
        tampon,
        pagesize=A4,
        leftMargin=1.7 * cm,
        rightMargin=1.7 * cm,
        topMargin=1.8 * cm,
        bottomMargin=1.75 * cm,
        title="Analyse MEDAF / CAPM — Comparaison des titres A et B",
        author="Application MEDAF/CAPM",
        subject="Rapport exécutif : hypothèses, résultats, SML, limites et traçabilité",
        creator=f"Application MEDAF/CAPM {VERSION_APPLICATION}",
        keywords="MEDAF; CAPM; alpha de Jensen; SML; bêta; scénarios",
    )
    date_courte = f"{date_generation:%d/%m/%Y}"
    doc.build(
        histoire,
        canvasmaker=partial(
            _CanevasNumerote,
            date_courte=date_courte,
            horodatage=date_generation,
        ),
    )
    return tampon.getvalue()
