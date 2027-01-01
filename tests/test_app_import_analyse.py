"""Tests des onglets « Import marchés » et « Analyse & Transparence »."""

from __future__ import annotations

import html
import math
import sys
import types
from dataclasses import replace
from pathlib import Path

import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

from app.state import scenarios_reference
from app.vues.analyse import (
    GRAINE_DEFAUT,
    NOMBRE_TIRAGES,
    html_grille_sensibilite,
    html_journal_tracabilite,
    parametres_depuis_affichage,
    parametres_vers_affichage,
    simuler_monte_carlo,
)
from app.vues.import_marches import (
    CLE_METADONNEES_IMPORT,
    CLE_SCENARIOS_IMPORT,
    REPERTOIRE_SAMPLES,
    charger_historique_yfinance,
    charger_instantane,
    construire_scenarios,
    convertir_serie,
    detecter_colonnes,
    empreinte_octets,
    fusionner_tableaux_concordants,
    lire_tableau_import,
    lister_instantanes,
)
from core import (
    ErreurValidationCAPM,
    calculer_capm,
    formater_points,
    formater_pourcentage,
    parametres_sensibilite_par_defaut,
)
from io_handlers.commun import MetadonneesExport, formater_horodatage

CHEMIN_APP = Path(__file__).resolve().parents[1] / "app" / "streamlit_app.py"
ONGLETS_ATTENDUS = [
    "Scénarios A vs B",
    "Import marchés",
    "Graphiques & SML",
    "Analyse & Transparence",
    "Import/Export",
]


def _lancer() -> AppTest:
    at = AppTest.from_file(str(CHEMIN_APP), default_timeout=60)
    at.run()
    assert at.exception == []
    return at


def _html(at: AppTest) -> list[str]:
    return [
        html.unescape(getattr(element, "body", ""))
        for element in at.get("html")
        if "<style>" not in getattr(element, "body", "")
    ]


def _contenant(at: AppTest, marqueur: str) -> list[str]:
    return [corps for corps in _html(at) if marqueur in corps]


# ---------------------------------------------------------------------------
# Import CSV / Excel et concordance
# ---------------------------------------------------------------------------


def test_detection_alias_et_conversion_unites() -> None:
    df = pd.DataFrame(
        {
            "Nom du scénario": ["Récession", "Central"],
            "Probabilité": ["30 %", "0,70"],
            "R_M (%)": ["-5,0 %", "10,0 %"],
            "Rendement A (%)": ["-12,0 %", "12,0 %"],
            "R_B": ["0.02", "0.09"],
        }
    )
    mapping = detecter_colonnes(df)
    assert mapping["nom"] == "Nom du scénario"
    assert mapping["probabilite"] == "Probabilité"
    assert mapping["r_marche"] == "R_M (%)"
    assert mapping["r_a"] == "Rendement A (%)"
    assert mapping["r_b"] == "R_B"

    assert convertir_serie(df["Probabilité"], "fraction") == pytest.approx([0.30, 0.70])
    assert convertir_serie(df["R_M (%)"], "pct") == pytest.approx([-0.05, 0.10])
    assert convertir_serie(df["R_B"], "dec") == pytest.approx([0.02, 0.09])
    # Les valeurs non numériques sont conservées telles quelles pour le moteur.
    convertis = convertir_serie(pd.Series(["n/a", "", "1,5 %"]), "pct")
    assert convertis[0] == "n/a"
    assert convertis[1] is None
    assert convertis[2] == pytest.approx(0.015)


def test_lecture_csv_et_excel_et_refus_format() -> None:
    csv = b"nom,probabilite,r_marche,r_a,r_b\nA,0.4,0.05,0.08,0.03\nB,0.6,0.15,0.22,0.12\n"
    df = lire_tableau_import(csv, "scenarios.csv")
    assert len(df) == 2
    assert detecter_colonnes(df)["r_a"] == "r_a"
    assert len(empreinte_octets(csv)) == 64

    from io import BytesIO

    tampon = BytesIO()
    df.to_excel(tampon, index=False)
    df_excel = lire_tableau_import(tampon.getvalue(), "scenarios.xlsx")
    assert df_excel.equals(df)

    with pytest.raises(ErreurValidationCAPM, match="Format non pris en charge"):
        lire_tableau_import(csv, "scenarios.json")
    with pytest.raises(ErreurValidationCAPM, match="vide"):
        lire_tableau_import(b"", "vide.csv")


def test_construire_scenarios_preserve_valeurs_manquantes() -> None:
    df = pd.DataFrame(
        {"nom": ["A", "B"], "p": [0.4, 0.6], "rm": [5.0, 15.0], "ra": [8.0, 22.0]}
    )
    mapping = detecter_colonnes(df)
    scenarios = construire_scenarios(df, mapping, "pct", "fraction")
    assert len(scenarios) == 2
    assert scenarios[0].nom == "A"
    assert scenarios[0].probabilite == pytest.approx(0.4)
    assert scenarios[0].r_marche == pytest.approx(0.05)
    assert scenarios[0].r_a == pytest.approx(0.08)
    assert scenarios[1].r_b is None
    with pytest.raises(ErreurValidationCAPM, match="manquante"):
        calculer_capm(scenarios, 0.05)


def test_concordance_tableaux_casablanca_et_divergence() -> None:
    chemin_a = REPERTOIRE_SAMPLES / "casablanca_tableau_A.csv"
    chemin_b = REPERTOIRE_SAMPLES / "casablanca_tableau_B.csv"
    df_a = lire_tableau_import(chemin_a.read_bytes(), chemin_a.name)
    df_b = lire_tableau_import(chemin_b.read_bytes(), chemin_b.name)
    fusionnes = fusionner_tableaux_concordants(
        df_a, df_b, detecter_colonnes(df_a), detecter_colonnes(df_b), "dec", "fraction"
    )
    assert fusionnes == scenarios_reference()

    df_b_modifie = df_b.copy()
    df_b_modifie.loc[0, "r_marche"] = -0.06
    with pytest.raises(ErreurValidationCAPM, match="R_M différent"):
        fusionner_tableaux_concordants(
            df_a,
            df_b_modifie,
            detecter_colonnes(df_a),
            detecter_colonnes(df_b_modifie),
            "dec",
            "fraction",
        )


def test_instantanes_casablanca_sont_traceables_et_sans_donnee_inventee() -> None:
    instantanes = lister_instantanes()
    noms = {item["fichier"] for item in instantanes}
    assert {
        "casablanca_reference_fictif.csv",
        "casablanca_modele_import.csv",
        "casablanca_tableau_A.csv",
        "casablanca_tableau_B.csv",
    } <= noms
    reference = next(
        item for item in instantanes if item["fichier"] == "casablanca_reference_fictif.csv"
    )
    scenarios, metadonnees = charger_instantane(reference)
    assert scenarios == scenarios_reference()
    assert isinstance(metadonnees, MetadonneesExport)
    assert "fictif" in metadonnees.source.lower()
    assert "réelle" in metadonnees.source.lower()
    assert len(metadonnees.empreinte_fichier or "") == 64
    vide = next(
        item for item in instantanes if item["fichier"] == "casablanca_modele_import.csv"
    )
    with pytest.raises(ErreurValidationCAPM, match="aucune ligne"):
        charger_instantane(vide)


def test_yfinance_construit_scenarios_reels_ou_echoue_sans_repli(monkeypatch) -> None:
    date = pd.date_range("2026-01-01", periods=5, freq="D")
    fermeture = pd.DataFrame(
        {
            "^GSPC": [100.0, 101.0, 103.0, 102.0, 105.0],
            "AAPL": [200.0, 202.0, 206.0, 204.0, 210.0],
            "MSFT": [400.0, 398.0, 404.0, 410.0, 412.0],
        },
        index=date,
    )
    multi = pd.concat({"Close": fermeture}, axis=1)
    module = types.ModuleType("yfinance")
    module.download = lambda *args, **kwargs: multi  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "yfinance", module)

    scenarios, metadonnees = charger_historique_yfinance(
        "^GSPC", "AAPL", "MSFT", "1y", rf=0.05
    )
    assert len(scenarios) == 4
    assert all(s.probabilite == pytest.approx(0.25) for s in scenarios)
    assert scenarios[0].nom == "2026-01-02"
    assert "yfinance" in metadonnees.source
    assert metadonnees.date_extraction
    __import__("datetime").datetime.fromisoformat(metadonnees.date_extraction)
    calculer_capm(scenarios, 0.05)

    def _echoue(*args, **kwargs):
        raise ConnectionError("réseau indisponible")

    module.download = _echoue  # type: ignore[attr-defined]
    with pytest.raises(ErreurValidationCAPM, match="(?i)aucune donnée de repli"):
        charger_historique_yfinance("^GSPC", "AAPL", "MSFT", "1y")


# ---------------------------------------------------------------------------
# Analyse : sensibilité, Monte Carlo et journal
# ---------------------------------------------------------------------------


def test_conversions_parametres_sensibilite() -> None:
    resultat = calculer_capm(scenarios_reference(), 0.05)
    params = parametres_sensibilite_par_defaut(resultat)
    affiche = parametres_vers_affichage(params, "pct")
    assert affiche["rf_min"] == pytest.approx(3.0)
    assert affiche["rf_max"] == pytest.approx(7.0)
    assert affiche["prime_pas"] == pytest.approx(2.0)
    reconstruit = parametres_depuis_affichage(affiche, "pct")
    for champ in ("rf_min", "rf_max", "rf_pas", "prime_min", "prime_max", "prime_pas"):
        assert getattr(reconstruit, champ) == pytest.approx(getattr(params, champ))
        assert getattr(
            parametres_depuis_affichage(parametres_vers_affichage(params, "dec"), "dec"),
            champ,
        ) == pytest.approx(getattr(params, champ))


def test_monte_carlo_determinisme_et_convergence() -> None:
    resultat = calculer_capm(scenarios_reference(), 0.05)
    mc1 = simuler_monte_carlo(resultat, graine=GRAINE_DEFAUT)
    mc2 = simuler_monte_carlo(resultat, graine=GRAINE_DEFAUT)
    assert mc1 == mc2
    assert mc1.tirages == NOMBRE_TIRAGES == 10_000
    assert mc1.moyenne_alpha_a == pytest.approx(resultat.titre_a.alpha, abs=0.003)
    assert mc1.moyenne_alpha_b == pytest.approx(resultat.titre_b.alpha, abs=0.003)
    assert mc1.part_sous_evalue_a + mc1.part_sur_evalue_a + mc1.part_equilibre_a == pytest.approx(1.0)
    assert mc1.q05_alpha_a <= mc1.q95_alpha_a
    # Dans le cas de référence, l'alpha est constant sur chaque scénario : la
    # dispersion est nulle. On vérifie la variabilité sur un jeu non dégénéré.
    modifie = calculer_capm(
        tuple(replace(s, r_a=s.r_a + 0.02 * idx) for idx, s in enumerate(scenarios_reference())),
        0.05,
    )
    mc_var1 = simuler_monte_carlo(modifie, graine=GRAINE_DEFAUT)
    mc_var2 = simuler_monte_carlo(modifie, graine=GRAINE_DEFAUT + 1)
    assert mc_var1.ecart_type_alpha_a > 0.0
    assert mc_var1 != mc_var2
    with pytest.raises(TypeError):
        simuler_monte_carlo(None)  # type: ignore[arg-type]


def test_html_sensibilite_et_journal_contiennent_mentions_et_chiffres() -> None:
    resultat = calculer_capm(scenarios_reference(), 0.05)
    params = parametres_sensibilite_par_defaut(resultat)
    from core import calculer_sensibilite

    matrice = calculer_sensibilite(resultat, params)
    grille = html_grille_sensibilite(matrice, "Titre A", "A")
    assert "Titre A" in grille
    assert formater_pourcentage(params.rf_min) in grille
    assert formater_points(resultat.titre_a.alpha) in grille
    mc = simuler_monte_carlo(resultat)
    journal = html_journal_tracabilite(
        resultat, params, mc, MetadonneesExport(source="Cas de référence fictif")
    )
    for fragment in (
        "ammc.ma",
        "pas un conseil en investissement",
        "Probabilités",
        "Liquidité",
        "Journal de traçabilité",
        formater_pourcentage(resultat.rf),
    ):
        assert fragment in html.unescape(journal)
    assert "conforme" not in journal.lower()
    assert "approuv" not in journal.lower()


# ---------------------------------------------------------------------------
# Intégration Streamlit (AppTest)
# ---------------------------------------------------------------------------


def test_onglets_et_bloc_transparence_au_demarrage() -> None:
    at = _lancer()
    assert [onglet.label for onglet in at.tabs] == ONGLETS_ATTENDUS
    corps = "\n".join(
        _html(at) + [getattr(element, "value", "") for element in at.markdown]
    )
    assert "Import marchés" in corps
    assert "Analyse & Transparence" in corps
    assert "Sensibilité locale" in corps
    assert "Monte Carlo déterministe (10 000 tirages" in corps
    assert "Journal de traçabilité" in corps
    assert "Probabilités" in corps and "Liquidité" in corps
    assert "ammc.ma" in corps and "pas un conseil en investissement" in corps
    assert "conforme" not in corps.lower()
    assert "approuv" not in corps.lower()
    assert len(at.get("plotly_chart")) == 2
    assert len(at.get("data_editor")) == 1


def test_application_instantane_casablanca_alimente_scenarios_et_exports() -> None:
    at = _lancer()
    lot_initial = at.session_state["exports_capm"]
    bouton = next(b for b in at.button if b.label == "Appliquer l'instantané Casablanca")
    bouton.click().run()
    assert at.exception == []
    assert at.session_state["scenarios"] == scenarios_reference()
    assert CLE_METADONNEES_IMPORT in at.session_state
    assert at.session_state[CLE_METADONNEES_IMPORT].empreinte_fichier
    assert "fictif" in at.session_state["exports_capm"]["metadonnees"].source.lower()
    assert at.session_state["exports_capm"]["horodatage"] != lot_initial["horodatage"]
    assert any("Instantané" in message.value for message in at.success)


def test_import_csv_par_fichier_televerse() -> None:
    at = _lancer()
    csv = (
        "nom,probabilite,r_marche,r_a,r_b\n"
        "Récession,0.30,-5.0,-12.0,2.0\n"
        "Central,0.40,10.0,12.0,9.0\n"
        "Expansion,0.30,25.0,36.0,16.0\n"
    ).encode("utf-8")
    at.get("file_uploader")[0].set_value(("scenarios.csv", csv, "text/csv")).run()
    assert at.exception == []
    bouton = next(b for b in at.button if b.label == "Appliquer les scénarios importés")
    bouton.click().run()
    assert at.exception == []
    assert at.session_state["scenarios"] == scenarios_reference()
    assert "scenarios.csv" in at.session_state["exports_capm"]["metadonnees"].source


def test_analyse_bloquee_si_calcul_invalide() -> None:
    at = _lancer()
    at.session_state["scenarios"] = tuple(
        replace(s, probabilite=0.2) for s in scenarios_reference()
    )
    at.session_state["revision"] = int(at.session_state["revision"]) + 1
    at.run()
    assert at.exception == []
    assert _contenant(at, "Analyse indisponible — le calcul est bloqué")
    assert _contenant(at, "Grille de sensibilité invalide") == []
    assert _contenant(at, "Journal de traçabilité") == []


def test_reinitialisation_grille_sensibilite() -> None:
    at = _lancer()
    rf_min = next(n for n in at.number_input if n.label == "Rf minimum (%)")
    rf_min.set_value(1.0).run()
    assert at.exception == []
    bouton = next(b for b in at.button if b.label == "Grille par défaut")
    bouton.click().run()
    assert at.exception == []
    assert next(n for n in at.number_input if n.label == "Rf minimum (%)").value == pytest.approx(3.0)
