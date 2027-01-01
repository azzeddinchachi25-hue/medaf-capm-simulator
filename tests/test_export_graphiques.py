"""Tests des images PNG Pillow utilisées dans les exports Word et PDF."""

from __future__ import annotations

from io import BytesIO

import pytest
from PIL import Image

from core import calculer_capm, scenarios_reference
from io_handlers.graphiques import (
    FACTEUR_SURECHANTILLONNAGE,
    HAUTEUR_IMAGE_BARRES,
    HAUTEUR_IMAGE_SML,
    LARGEUR_IMAGE,
    image_barres_png,
    image_sml_png,
)

SIGNATURE_PNG = b"\x89PNG\r\n\x1a\n"


def _ouvrir_png(contenu: bytes) -> Image.Image:
    assert contenu.startswith(SIGNATURE_PNG)
    image = Image.open(BytesIO(contenu))
    image.load()
    return image


def test_image_sml_png_format_et_dimensions(resultat_ref) -> None:
    contenu = image_sml_png(resultat_ref)
    assert isinstance(contenu, bytes)
    assert 5_000 < len(contenu) < 600_000
    with _ouvrir_png(contenu) as image:
        assert image.format == "PNG"
        assert image.size == (LARGEUR_IMAGE, HAUTEUR_IMAGE_SML)
        assert image.mode == "RGB"
        # Image non vide : plusieurs couleurs distinctes (fond, grille, courbes, textes).
        couleurs = image.getcolors(maxcolors=100_000)
        assert couleurs is not None
        assert len(couleurs) > 20


def test_image_barres_png_format_et_dimensions(resultat_ref) -> None:
    contenu = image_barres_png(resultat_ref)
    assert isinstance(contenu, bytes)
    assert 4_000 < len(contenu) < 600_000
    with _ouvrir_png(contenu) as image:
        assert image.format == "PNG"
        assert image.size == (LARGEUR_IMAGE, HAUTEUR_IMAGE_BARRES)
        assert image.mode == "RGB"
        couleurs = image.getcolors(maxcolors=100_000)
        assert couleurs is not None
        assert len(couleurs) > 20


def test_constantes_d_export() -> None:
    assert LARGEUR_IMAGE == 1600
    assert HAUTEUR_IMAGE_SML == 900
    assert HAUTEUR_IMAGE_BARRES == 760
    assert FACTEUR_SURECHANTILLONNAGE >= 1


def test_images_deterministes_et_mises_en_cache(resultat_ref) -> None:
    image_sml_png.cache_clear()
    image_barres_png.cache_clear()
    assert image_sml_png(resultat_ref) == image_sml_png(resultat_ref)
    assert image_sml_png.cache_info().hits >= 1
    assert image_barres_png(resultat_ref) == image_barres_png(resultat_ref)
    assert image_barres_png.cache_info().hits >= 1

    resultat_bis = calculer_capm(scenarios_reference(), resultat_ref.rf)
    assert hash(resultat_bis) == hash(resultat_ref)
    assert image_sml_png(resultat_bis) == image_sml_png(resultat_ref)


def test_images_different_selon_les_hypotheses(resultat_ref) -> None:
    autre = calculer_capm(scenarios_reference(), 0.02)
    assert image_sml_png(autre) != image_sml_png(resultat_ref)
    assert image_barres_png(autre) != image_barres_png(resultat_ref)


def test_images_titres_modifies(resultat_ref) -> None:
    from dataclasses import replace

    resultat = replace(
        resultat_ref,
        titre_a=replace(resultat_ref.titre_a, libelle="Titre X"),
        titre_b=replace(resultat_ref.titre_b, libelle="Titre Y"),
    )
    contenu_sml = image_sml_png(resultat)
    contenu_barres = image_barres_png(resultat)
    with _ouvrir_png(contenu_sml) as image:
        assert image.size == (LARGEUR_IMAGE, HAUTEUR_IMAGE_SML)
    with _ouvrir_png(contenu_barres) as image:
        assert image.size == (LARGEUR_IMAGE, HAUTEUR_IMAGE_BARRES)
    assert contenu_sml != image_sml_png(resultat_ref)
    assert contenu_barres != image_barres_png(resultat_ref)


def test_images_cas_sharpe_non_defini() -> None:
    from core import Scenario

    scenarios = [
        Scenario(nom="Bas", probabilite=0.50, r_marche=-0.10, r_a=-0.05, r_b=0.05),
        Scenario(nom="Haut", probabilite=0.50, r_marche=0.30, r_a=0.55, r_b=0.05),
    ]
    resultat = calculer_capm(scenarios, 0.05)
    assert resultat.titre_b.sharpe is None
    contenu = image_barres_png(resultat)
    with _ouvrir_png(contenu) as image:
        assert image.size == (LARGEUR_IMAGE, HAUTEUR_IMAGE_BARRES)
    contenu_sml = image_sml_png(resultat)
    with _ouvrir_png(contenu_sml) as image:
        assert image.size == (LARGEUR_IMAGE, HAUTEUR_IMAGE_SML)


@pytest.mark.parametrize("fonction", [image_sml_png, image_barres_png])
@pytest.mark.parametrize("valeur", [None, "resultat", 42])
def test_images_type_invalide(fonction, valeur: object) -> None:
    with pytest.raises(TypeError, match="CAPMResult"):
        fonction(valeur)
