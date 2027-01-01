"""Rendu PNG des graphiques SML et attendu vs requis, sans navigateur.

Les images sont dessinées avec Pillow à partir du même ``CAPMResult`` et des
mêmes formateurs français que l'écran, puis suréchantillonnées pour un rendu
net dans Word et dans le PDF. Aucune dépendance à Kaleido ni à Chrome n'est
nécessaire : les exports fonctionnent hors ligne.
"""

from __future__ import annotations

import io
import math
import os
from functools import lru_cache
from typing import Sequence

from PIL import Image, ImageDraw, ImageFont

from core import (
    CAPMResult,
    Diagnostic,
    ESPACE_INSECABLE,
    formater_nombre,
    formater_points,
    formater_pourcentage,
)

LARGEUR_IMAGE = 1600
HAUTEUR_IMAGE_SML = 900
HAUTEUR_IMAGE_BARRES = 760
FACTEUR_SURECHANTILLONNAGE = 2

COULEUR_A = "#2563eb"
COULEUR_B = "#d97706"
COULEUR_MARCHE = "#0f172a"
COULEUR_RF = "#0f766e"
COULEUR_SML = "#64748b"
COULEUR_GRILLE = "#eef2f7"
COULEUR_AXE = "#cbd5e1"
COULEUR_TEXTE = "#0f172a"
COULEUR_TEXTE_AXE = "#334155"
COULEUR_MUTED = "#64748b"
COULEUR_REQUIS_BARRE = "#e2e8f0"
COULEUR_REQUIS_HACHURE = "#cbd5e1"
COULEUR_REQUIS_CONTOUR = "#64748b"
COULEUR_DIAGNOSTIC = {
    Diagnostic.SOUS_EVALUE: "#0b7a53",
    Diagnostic.SUR_EVALUE: "#b42318",
    Diagnostic.EQUILIBRE: "#64748b",
}


# ---------------------------------------------------------------------------
# Polices et canevas
# ---------------------------------------------------------------------------

_CHEMINS_POLICES: dict[bool, tuple[str, ...]] = {
    False: (
        os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts", "segoeui.ttf"),
        os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts", "arial.ttf"),
        os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts", "calibri.ttf"),
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
        "/usr/share/fonts/truetype/liberation2/LiberationSans-Regular.ttf",
    ),
    True: (
        os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts", "segoeuib.ttf"),
        os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts", "arialbd.ttf"),
        os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts", "calibrib.ttf"),
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
        "/usr/share/fonts/truetype/liberation2/LiberationSans-Bold.ttf",
    ),
}


@lru_cache(maxsize=64)
def _police(taille: int, gras: bool = False) -> ImageFont.ImageFont:
    for chemin in _CHEMINS_POLICES[gras]:
        if os.path.exists(chemin):
            try:
                return ImageFont.truetype(chemin, taille)
            except OSError:
                continue
    try:
        return ImageFont.load_default(size=taille)
    except TypeError:  # Pillow ancien sans paramètre size
        return ImageFont.load_default()


class _Canevas:
    """Canevas logique suréchantillonné, avec primitives en pixels logiques."""

    def __init__(self, largeur: int, hauteur: int) -> None:
        self.largeur = largeur
        self.hauteur = hauteur
        self.echelle = FACTEUR_SURECHANTILLONNAGE
        self.image = Image.new(
            "RGB",
            (largeur * self.echelle, hauteur * self.echelle),
            "#ffffff",
        )
        self.draw = ImageDraw.Draw(self.image)

    def _p(self, x: float, y: float) -> tuple[int, int]:
        return (round(x * self.echelle), round(y * self.echelle))

    def _i(self, valeur: float) -> int:
        return max(1, int(round(valeur * self.echelle)))

    def police(self, taille_logique: float, gras: bool = False) -> ImageFont.ImageFont:
        return _police(int(round(taille_logique * self.echelle)), gras)

    def largeur_texte(self, texte: str, taille: float, gras: bool = False) -> float:
        return (
            self.draw.textlength(texte, font=self.police(taille, gras)) / self.echelle
        )

    def texte(
        self,
        x: float,
        y: float,
        texte: str,
        taille: float,
        couleur: str,
        *,
        gras: bool = False,
        ancrage: str = "la",
    ) -> None:
        self.draw.text(
            self._p(x, y),
            texte,
            font=self.police(taille, gras),
            fill=couleur,
            anchor=ancrage,
        )

    def ligne(
        self,
        x1: float,
        y1: float,
        x2: float,
        y2: float,
        couleur: str,
        largeur: float = 1.5,
    ) -> None:
        self.draw.line([self._p(x1, y1), self._p(x2, y2)], fill=couleur, width=self._i(largeur))

    def ligne_pointillee(
        self,
        x1: float,
        y1: float,
        x2: float,
        y2: float,
        couleur: str,
        largeur: float = 3.6,
        longueur: float = 2.0,
        espace: float = 4.8,
    ) -> None:
        dx, dy = x2 - x1, y2 - y1
        distance = math.hypot(dx, dy)
        if distance <= 0.0:
            return
        ux, uy = dx / distance, dy / distance
        position = 0.0
        while position < distance:
            fin = min(position + longueur, distance)
            self.ligne(
                x1 + ux * position,
                y1 + uy * position,
                x1 + ux * fin,
                y1 + uy * fin,
                couleur,
                largeur,
            )
            position += longueur + espace

    def polygone(
        self,
        points: Sequence[tuple[float, float]],
        fond: str,
        contour: str | None = None,
        largeur_contour: float = 1.0,
    ) -> None:
        self.draw.polygon(
            [self._p(x, y) for x, y in points],
            fill=fond,
            outline=contour,
            width=self._i(largeur_contour) if contour else 1,
        )

    def rectangle(
        self,
        x1: float,
        y1: float,
        x2: float,
        y2: float,
        fond: str | None = None,
        contour: str | None = None,
        largeur_contour: float = 1.0,
    ) -> None:
        gauche, droite = sorted((x1, x2))
        haut, bas = sorted((y1, y2))
        self.draw.rectangle(
            [self._p(gauche, haut), self._p(droite, bas)],
            fill=fond,
            outline=contour,
            width=self._i(largeur_contour) if contour else 1,
        )

    def rectangle_hachure(
        self,
        x1: float,
        y1: float,
        x2: float,
        y2: float,
        fond: str,
        hachure: str,
        contour: str,
        *,
        espace: float = 11.0,
        largeur_contour: float = 1.5,
    ) -> None:
        """Rectangle rempli de hachures diagonales « / » (barres requises)."""
        gauche, droite = sorted((x1, x2))
        haut, bas = sorted((y1, y2))
        largeur_px = round((droite - gauche) * self.echelle)
        hauteur_px = round((bas - haut) * self.echelle)
        if largeur_px < 1 or hauteur_px < 1:
            return
        tuile = Image.new("RGB", (largeur_px, hauteur_px), fond)
        pinceau = ImageDraw.Draw(tuile)
        pas = max(2, round(espace * self.echelle))
        largeur_trait = max(1, round(1.35 * self.echelle))
        for decalage in range(0, largeur_px + hauteur_px + pas, pas):
            pinceau.line(
                [(decalage - hauteur_px, hauteur_px), (decalage, 0)],
                fill=hachure,
                width=largeur_trait,
            )
        position = self._p(gauche, haut)
        self.image.paste(tuile, position)
        self.draw.rectangle(
            [position, (position[0] + largeur_px, position[1] + hauteur_px)],
            outline=contour,
            width=self._i(largeur_contour),
        )

    def ellipse(
        self,
        cx: float,
        cy: float,
        rayon: float,
        fond: str | None = None,
        contour: str | None = None,
        largeur_contour: float = 1.0,
    ) -> None:
        gauche, haut = self._p(cx - rayon, cy - rayon)
        droite, bas = self._p(cx + rayon, cy + rayon)
        self.draw.ellipse(
            [gauche, haut, droite, bas],
            fill=fond,
            outline=contour,
            width=self._i(largeur_contour) if contour else 1,
        )

    def texte_vertical(
        self,
        x: float,
        y: float,
        texte: str,
        taille: float,
        couleur: str,
        *,
        gras: bool = False,
    ) -> None:
        police = self.police(taille, gras)
        bbox = self.draw.textbbox((0, 0), texte, font=police)
        largeur = bbox[2] - bbox[0] + 12
        hauteur = bbox[3] - bbox[1] + 12
        calque = Image.new("RGBA", (largeur, hauteur), (0, 0, 0, 0))
        ImageDraw.Draw(calque).text(
            (6 - bbox[0], 6 - bbox[1]), texte, font=police, fill=couleur
        )
        calque = calque.rotate(90, expand=True)
        px, py = self._p(x, y)
        self.image.paste(
            calque,
            (int(px - calque.width / 2), int(py - calque.height / 2)),
            calque,
        )

    def png(self) -> bytes:
        finale = self.image.resize((self.largeur, self.hauteur), Image.Resampling.LANCZOS)
        tampon = io.BytesIO()
        finale.save(tampon, format="PNG", optimize=True)
        return tampon.getvalue()


def _bloc_texte(
    canevas: _Canevas,
    x: float,
    y: float,
    lignes: Sequence[tuple[str, float, str, bool]],
    *,
    align: str = "center",
    vertical: str = "top",
) -> None:
    """Texte multi-lignes avec styles mixtes, ancré et borné au canevas."""
    hauteurs = [taille * 1.3 for _, taille, _, _ in lignes]
    largeurs = [
        canevas.largeur_texte(texte, taille, gras) for texte, taille, _, gras in lignes
    ]
    interligne = 3.0
    largeur_bloc = max(largeurs)
    hauteur_bloc = sum(hauteurs) + interligne * (len(lignes) - 1)

    if align == "center":
        gauche = x - largeur_bloc / 2.0
    elif align == "right":
        gauche = x - largeur_bloc
    else:
        gauche = x
    gauche = min(max(gauche, 8.0), canevas.largeur - 8.0 - largeur_bloc)

    if vertical == "bottom":
        haut = y - hauteur_bloc
    elif vertical == "middle":
        haut = y - hauteur_bloc / 2.0
    else:
        haut = y
    haut = min(max(haut, 6.0), canevas.hauteur - 6.0 - hauteur_bloc)

    ancrage = {"left": "lm", "center": "mm", "right": "rm"}[align]
    if align == "left":
        x_ligne = gauche
    elif align == "center":
        x_ligne = gauche + largeur_bloc / 2.0
    else:
        x_ligne = gauche + largeur_bloc

    curseur = haut
    for (texte, taille, couleur, gras), hauteur in zip(lignes, hauteurs):
        canevas.texte(
            x_ligne,
            curseur + hauteur / 2.0,
            texte,
            taille,
            couleur,
            gras=gras,
            ancrage=ancrage,
        )
        curseur += hauteur + interligne


# ---------------------------------------------------------------------------
# Graduations « propres »
# ---------------------------------------------------------------------------


def _pas_nice(etendue: float, cible: int = 6) -> float:
    if etendue <= 0.0:
        return 1.0
    brut = etendue / max(cible, 1)
    exposant = math.floor(math.log10(brut))
    fraction = brut / (10.0**exposant)
    if fraction <= 1.0:
        nice = 1.0
    elif fraction <= 2.0:
        nice = 2.0
    elif fraction <= 2.5:
        nice = 2.5
    elif fraction <= 5.0:
        nice = 5.0
    else:
        nice = 10.0
    return nice * (10.0**exposant)


def _valeurs_ticks(minimum: float, maximum: float, pas: float) -> tuple[float, ...]:
    if pas <= 0.0 or maximum < minimum:
        return ()
    depart = math.ceil((minimum - pas * 1e-9) / pas)
    fin = math.floor((maximum + pas * 1e-9) / pas)
    valeurs: list[float] = []
    for rang in range(depart, fin + 1):
        valeur = rang * pas
        if abs(valeur) <= pas * 1e-9:
            valeur = 0.0
        valeurs.append(valeur)
    return tuple(valeurs)


def _decimales_pour_pas(pas: float, minimum: int = 0) -> int:
    if pas >= 1.0:
        return max(minimum, 0)
    if pas >= 0.1:
        return max(minimum, 1)
    if pas >= 0.01:
        return max(minimum, 2)
    if pas >= 0.001:
        return max(minimum, 3)
    return max(minimum, 4)


# ---------------------------------------------------------------------------
# Droite SML
# ---------------------------------------------------------------------------


def _bornes_sml(resultat: CAPMResult) -> tuple[float, float, float, float]:
    """Mêmes bornes de tracé que la figure Plotly de l'écran (en % pour l'axe y)."""
    rf = resultat.rf
    e_m = resultat.marche.rendement_attendu
    prime = resultat.marche.prime_marche
    a, b = resultat.titre_a, resultat.titre_b
    betas = (a.beta, b.beta)
    x_min_donnees = min(0.0, *betas)
    x_max_donnees = max(1.0, *betas)
    etendue_x = max(x_max_donnees - x_min_donnees, 1e-6)
    x_min = x_min_donnees - 0.14 * etendue_x
    x_max = x_max_donnees + 0.16 * etendue_x

    def y_sml(beta: float) -> float:
        return (rf + beta * prime) * 100.0

    valeurs_y = [rf * 100.0, e_m * 100.0, y_sml(x_min), y_sml(x_max)]
    for actif in (a, b):
        valeurs_y.extend(
            [actif.rendement_attendu * 100.0, actif.rendement_requis * 100.0]
        )
    y_min_donnees, y_max_donnees = min(valeurs_y), max(valeurs_y)
    etendue_y = y_max_donnees - y_min_donnees
    if etendue_y < 1e-9:
        etendue_y = 0.02
    y_min = y_min_donnees - 0.22 * etendue_y
    y_max = y_max_donnees + 0.26 * etendue_y
    return x_min, x_max, y_min, y_max


def _dessiner_legende_sml(canevas: _Canevas, y: float) -> None:
    items = (
        ("ligne", "Droite de marché (MEDAF)", COULEUR_SML),
        ("losange", "Rf", COULEUR_RF),
        ("carre", "M — marché", COULEUR_MARCHE),
        ("cercle", "Titre A", COULEUR_A),
        ("cercle", "Titre B", COULEUR_B),
    )
    x = 112.0
    for forme, libelle, couleur in items:
        if forme == "ligne":
            canevas.ligne(x, y, x + 26.0, y, couleur, 3.0)
        elif forme == "losange":
            cx, cy, r = x + 13.0, y, 7.5
            canevas.polygone(
                [(cx, cy - r), (cx + r, cy), (cx, cy + r), (cx - r, cy)], couleur
            )
        elif forme == "carre":
            canevas.rectangle(x + 3.0, y - 7.5, x + 18.0, y + 7.5, fond=couleur)
        else:
            canevas.ellipse(x + 13.0, y, 7.0, fond=couleur)
        canevas.texte(
            x + 34.0, y, libelle, 16.0, COULEUR_TEXTE_AXE, ancrage="lm"
        )
        x += 34.0 + canevas.largeur_texte(libelle, 16.0) + 26.0


@lru_cache(maxsize=32)
def image_sml_png(resultat: CAPMResult) -> bytes:
    """Image PNG de la droite SML (Rf, M, titres A et B, rendements requis, alpha)."""
    if not isinstance(resultat, CAPMResult):
        raise TypeError("resultat doit être un CAPMResult.")

    rf = resultat.rf
    e_m = resultat.marche.rendement_attendu
    prime = resultat.marche.prime_marche
    a, b = resultat.titre_a, resultat.titre_b
    x_min, x_max, y_min, y_max = _bornes_sml(resultat)

    def y_sml(beta: float) -> float:
        return (rf + beta * prime) * 100.0

    canevas = _Canevas(LARGEUR_IMAGE, HAUTEUR_IMAGE_SML)
    x0, x1 = 112.0, LARGEUR_IMAGE - 44.0
    y0, y1 = 112.0, HAUTEUR_IMAGE_SML - 86.0

    def mx(beta: float) -> float:
        return x0 + (beta - x_min) / (x_max - x_min) * (x1 - x0)

    def my(valeur_pct: float) -> float:
        return y1 - (valeur_pct - y_min) / (y_max - y_min) * (y1 - y0)

    # Titre et légende
    canevas.texte(
        36.0, 35.0, "Droite de marché (SML)", 26.0, COULEUR_TEXTE, gras=True, ancrage="lm"
    )
    _dessiner_legende_sml(canevas, 76.0)

    # Grille et graduations
    pas_x = _pas_nice(x_max - x_min, cible=7)
    ticks_x = _valeurs_ticks(x_min, x_max, pas_x)
    for tick in ticks_x:
        xt = mx(tick)
        canevas.ligne(xt, y0, xt, y1, COULEUR_GRILLE, 1.2)
    pas_y = _pas_nice(y_max - y_min, cible=7)
    ticks_y = _valeurs_ticks(y_min, y_max, pas_y)
    for tick in ticks_y:
        yt = my(tick)
        canevas.ligne(x0, yt, x1, yt, COULEUR_GRILLE, 1.2)
    if y_min < 0.0 < y_max:
        canevas.ligne(x0, my(0.0), x1, my(0.0), COULEUR_AXE, 1.4)

    # Axes, graduations et titres
    canevas.ligne(x0, y1, x1, y1, COULEUR_AXE, 1.5)
    canevas.ligne(x0, y0, x0, y1, COULEUR_AXE, 1.5)
    dec_x = _decimales_pour_pas(pas_x)
    for tick in ticks_x:
        xt = mx(tick)
        canevas.ligne(xt, y1, xt, y1 + 6.0, COULEUR_AXE, 1.3)
        canevas.texte(
            xt,
            y1 + 25.0,
            formater_nombre(tick, dec_x),
            15.5,
            COULEUR_MUTED,
            ancrage="mm",
        )
    dec_y = _decimales_pour_pas(pas_y, minimum=1)
    for tick in ticks_y:
        yt = my(tick)
        canevas.ligne(x0 - 6.0, yt, x0, yt, COULEUR_AXE, 1.3)
        canevas.texte(
            x0 - 14.0,
            yt,
            f"{formater_nombre(tick, dec_y)}{ESPACE_INSECABLE}%",
            15.5,
            COULEUR_MUTED,
            ancrage="rm",
        )
    canevas.texte(
        (x0 + x1) / 2.0,
        y1 + 61.0,
        "Bêta (β) — sensibilité au marché",
        17.5,
        COULEUR_TEXTE_AXE,
        gras=True,
        ancrage="mm",
    )
    canevas.texte_vertical(
        25.0,
        (y0 + y1) / 2.0,
        "Rendement attendu E(R) en %",
        17.5,
        COULEUR_TEXTE_AXE,
        gras=True,
    )

    # Droite SML
    canevas.ligne(mx(x_min), my(y_sml(x_min)), mx(x_max), my(y_sml(x_max)), COULEUR_SML, 3.0)

    # Segments d'alpha, points requis et points des titres
    for actif, autre in ((a, b), (b, a)):
        beta = actif.beta
        y_attendu = actif.rendement_attendu * 100.0
        y_requis = actif.rendement_requis * 100.0
        couleur_alpha = COULEUR_DIAGNOSTIC[actif.diagnostic]
        xt = mx(beta)
        canevas.ligne_pointillee(
            xt, my(y_attendu), xt, my(y_requis), couleur_alpha, 3.6, 2.0, 4.8
        )

    for actif in (a, b):
        beta = actif.beta
        couleur_alpha = COULEUR_DIAGNOSTIC[actif.diagnostic]
        canevas.ellipse(
            mx(beta),
            my(actif.rendement_requis * 100.0),
            8.5,
            fond="#ffffff",
            contour=couleur_alpha,
            largeur_contour=3.0,
        )

    # Taux sans risque Rf (losange) et marché M (carré)
    xrf, yrf = mx(0.0), my(rf * 100.0)
    for rayon, couleur in ((12.0, "#ffffff"), (9.2, COULEUR_RF)):
        canevas.polygone(
            [(xrf, yrf - rayon), (xrf + rayon, yrf), (xrf, yrf + rayon), (xrf - rayon, yrf)],
            couleur,
        )
    xm, ym = mx(1.0), my(e_m * 100.0)
    canevas.rectangle(xm - 11.5, ym - 11.5, xm + 11.5, ym + 11.5, fond="#ffffff")
    canevas.rectangle(xm - 9.0, ym - 9.0, xm + 9.0, ym + 9.0, fond=COULEUR_MARCHE)

    # Points des titres A et B
    for actif in (a, b):
        xa, ya = mx(actif.beta), my(actif.rendement_attendu * 100.0)
        couleur = COULEUR_A if actif.cle == "A" else COULEUR_B
        canevas.ellipse(xa, ya, 10.5, fond="#ffffff")
        canevas.ellipse(xa, ya, 8.2, fond=couleur)

    # Annotations Rf et M, du côté libre de la droite selon le signe de la prime
    sens = 1.0 if prime >= 0.0 else -1.0
    _bloc_texte(
        canevas,
        xrf + 14.0,
        yrf + 11.0 * sens if sens > 0 else yrf - 11.0,
        [(f"Rf = {formater_pourcentage(rf)}", 16.0, COULEUR_RF, True)],
        align="left",
        vertical="top" if sens > 0 else "bottom",
    )
    _bloc_texte(
        canevas,
        xm - 10.0,
        ym - 10.0 if sens > 0 else ym + 10.0,
        [
            ("M — marché", 16.5, COULEUR_MARCHE, True),
            (f"E(R_M) = {formater_pourcentage(e_m)}", 15.5, COULEUR_MARCHE, False),
        ],
        align="right",
        vertical="bottom" if sens > 0 else "top",
    )

    # Annotations des titres et des alpha
    for actif, autre in ((a, b), (b, a)):
        beta = actif.beta
        y_attendu = actif.rendement_attendu * 100.0
        y_requis = actif.rendement_requis * 100.0
        couleur_actif = COULEUR_A if actif.cle == "A" else COULEUR_B
        couleur_alpha = COULEUR_DIAGNOSTIC[actif.diagnostic]
        xa = mx(beta)

        lignes_titre = [
            (actif.libelle, 16.0, couleur_actif, True),
            (f"E(R) = {formater_pourcentage(actif.rendement_attendu)}", 15.5, couleur_actif, False),
        ]
        if actif.alpha > 0.0:
            _bloc_texte(
                canevas,
                xa,
                my(y_attendu) - 13.0,
                lignes_titre,
                align="center",
                vertical="bottom",
            )
        else:
            _bloc_texte(
                canevas,
                xa,
                my(y_attendu) + 13.0,
                lignes_titre,
                align="center",
                vertical="top",
            )

        a_droite = beta > autre.beta or (beta == autre.beta and actif.cle == "A")
        _bloc_texte(
            canevas,
            xa + (15.0 if a_droite else -15.0),
            my((y_attendu + y_requis) / 2.0),
            [(f"α {actif.cle} = {formater_points(actif.alpha)}", 16.0, couleur_alpha, True)],
            align="left" if a_droite else "right",
            vertical="middle",
        )

    return canevas.png()


# ---------------------------------------------------------------------------
# Barres attendu vs requis
# ---------------------------------------------------------------------------


def _dessiner_legende_barres(canevas: _Canevas, y: float) -> None:
    x = 112.0
    canevas.rectangle(x, y - 8.0, x + 24.0, y + 8.0, fond=COULEUR_A)
    libelle = "Rendement attendu E(R)"
    canevas.texte(x + 32.0, y, libelle, 16.0, COULEUR_TEXTE_AXE, ancrage="lm")
    x += 32.0 + canevas.largeur_texte(libelle, 16.0) + 28.0
    canevas.rectangle_hachure(
        x,
        y - 8.0,
        x + 24.0,
        y + 8.0,
        COULEUR_REQUIS_BARRE,
        COULEUR_REQUIS_HACHURE,
        COULEUR_REQUIS_CONTOUR,
        espace=7.0,
        largeur_contour=1.2,
    )
    libelle = "Rendement requis (MEDAF)"
    canevas.texte(x + 32.0, y, libelle, 16.0, COULEUR_TEXTE_AXE, ancrage="lm")


@lru_cache(maxsize=32)
def image_barres_png(resultat: CAPMResult) -> bytes:
    """Image PNG des barres groupées attendu vs requis, avec alpha par titre."""
    if not isinstance(resultat, CAPMResult):
        raise TypeError("resultat doit être un CAPMResult.")

    actifs = list(resultat.actifs)
    attendus = [actif.rendement_attendu * 100.0 for actif in actifs]
    requis = [actif.rendement_requis * 100.0 for actif in actifs]
    couleurs = [COULEUR_A if actif.cle == "A" else COULEUR_B for actif in actifs]

    valeurs = attendus + requis
    min_v, max_v = min(0.0, *valeurs), max(0.0, *valeurs)
    etendue = max(max_v - min_v, 1e-6)
    marge = max(0.35 * etendue, 0.35)
    y_min = min_v - (1.3 * marge if min_v < 0.0 else 0.3 * marge)
    y_max = max_v + (1.3 * marge if max_v > 0.0 else 0.3 * marge)

    canevas = _Canevas(LARGEUR_IMAGE, HAUTEUR_IMAGE_BARRES)
    x0, x1 = 112.0, LARGEUR_IMAGE - 44.0
    y0, y1 = 112.0, HAUTEUR_IMAGE_BARRES - 72.0

    def my(valeur_pct: float) -> float:
        return y1 - (valeur_pct - y_min) / (y_max - y_min) * (y1 - y0)

    canevas.texte(
        36.0,
        35.0,
        "Attendu vs requis — alpha de Jensen",
        26.0,
        COULEUR_TEXTE,
        gras=True,
        ancrage="lm",
    )
    _dessiner_legende_barres(canevas, 76.0)

    # Grille et graduations y
    pas_y = _pas_nice(y_max - y_min, cible=6)
    ticks_y = _valeurs_ticks(y_min, y_max, pas_y)
    for tick in ticks_y:
        yt = my(tick)
        canevas.ligne(x0, yt, x1, yt, COULEUR_GRILLE, 1.2)
    if y_min < 0.0 < y_max:
        canevas.ligne(x0, my(0.0), x1, my(0.0), "#94a3b8", 1.6)
    canevas.ligne(x0, y1, x1, y1, COULEUR_AXE, 1.5)
    canevas.ligne(x0, y0, x0, y1, COULEUR_AXE, 1.5)
    dec_y = _decimales_pour_pas(pas_y, minimum=1)
    for tick in ticks_y:
        yt = my(tick)
        canevas.ligne(x0 - 6.0, yt, x0, yt, COULEUR_AXE, 1.3)
        canevas.texte(
            x0 - 14.0,
            yt,
            f"{formater_nombre(tick, dec_y)}{ESPACE_INSECABLE}%",
            15.5,
            COULEUR_MUTED,
            ancrage="rm",
        )
    canevas.texte_vertical(
        25.0,
        (y0 + y1) / 2.0,
        "Rendement (%)",
        17.5,
        COULEUR_TEXTE_AXE,
        gras=True,
    )

    largeur_bande = (x1 - x0) / len(actifs)
    largeur_barre = 112.0
    espace_barres = 12.0
    centres = [x0 + largeur_bande * (rang + 0.5) for rang in range(len(actifs))]

    for actif, centre, couleur, attendu, requise in zip(
        actifs, centres, couleurs, attendus, requis
    ):
        y_zero = my(0.0)
        positions = (
            centre - espace_barres / 2.0 - largeur_barre,
            centre + espace_barres / 2.0,
        )
        # Barre attendue (pleine, couleur du titre)
        xg, xd = positions[0], positions[0] + largeur_barre
        canevas.rectangle(xg, y_zero, xd, my(attendu), fond=couleur, contour="#ffffff", largeur_contour=1.6)
        # Barre requise (hachurée)
        xg2, xd2 = positions[1], positions[1] + largeur_barre
        canevas.rectangle_hachure(
            xg2,
            y_zero,
            xd2,
            my(requise),
            COULEUR_REQUIS_BARRE,
            COULEUR_REQUIS_HACHURE,
            COULEUR_REQUIS_CONTOUR,
            espace=11.0,
            largeur_contour=1.7,
        )

        # Étiquettes de valeurs
        for x_centre, valeur, couleur_texte in (
            (positions[0] + largeur_barre / 2.0, attendu, COULEUR_TEXTE),
            (positions[1] + largeur_barre / 2.0, requise, COULEUR_TEXTE_AXE),
        ):
            if valeur >= 0.0:
                canevas.texte(
                    x_centre,
                    my(valeur) - 8.0,
                    formater_pourcentage(valeur / 100.0),
                    15.5,
                    couleur_texte,
                    gras=True,
                    ancrage="mb",
                )
            else:
                canevas.texte(
                    x_centre,
                    my(valeur) + 8.0,
                    formater_pourcentage(valeur / 100.0),
                    15.5,
                    couleur_texte,
                    gras=True,
                    ancrage="mt",
                )

        # Annotation alpha au-dessus (ou en dessous) du groupe
        couleur_alpha = COULEUR_DIAGNOSTIC[actif.diagnostic]
        extremum = max(attendu, requise) if max(attendu, requise) >= 0.0 else min(attendu, requise)
        if extremum >= 0.0:
            canevas.texte(
                centre,
                my(extremum) - 40.0,
                f"α = {formater_points(actif.alpha)}",
                18.0,
                couleur_alpha,
                gras=True,
                ancrage="mb",
            )
        else:
            canevas.texte(
                centre,
                my(extremum) + 40.0,
                f"α = {formater_points(actif.alpha)}",
                18.0,
                couleur_alpha,
                gras=True,
                ancrage="mt",
            )

    # Étiquettes des catégories
    for centre, actif in zip(centres, actifs):
        canevas.texte(
            centre,
            y1 + 27.0,
            actif.libelle,
            17.0,
            COULEUR_TEXTE_AXE,
            gras=True,
            ancrage="mm",
        )

    return canevas.png()
