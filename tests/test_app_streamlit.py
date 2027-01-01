"""Tests d'intégration de l'interface Streamlit (AppTest, sans navigateur)."""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from app.state import scenarios_reference
from core import (
    VERSION_APPLICATION,
    Scenario,
    calculer_capm,
    formater_beta,
    formater_points,
    formater_pourcentage,
    formater_probabilite,
    normaliser_scenarios,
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
        getattr(h, "body", "")
        for h in at.get("html")
        if "<style>" not in getattr(h, "body", "")
    ]


def _html_contenant(at: AppTest, marqueur: str) -> list[str]:
    return [corps for corps in _html(at) if marqueur in corps]


def _bandeau(at: AppTest) -> str:
    blocs = _html_contenant(at, "bandeau-controle")
    assert len(blocs) == 1
    return blocs[0]


def _panneaux_erreur(at: AppTest) -> list[str]:
    return _html_contenant(at, "panneau-erreur")


def _carte(at: AppTest, cle: str) -> str:
    blocs = _html_contenant(at, f'class="carte carte-{cle.lower()}"')
    assert len(blocs) == 1
    return blocs[0]


def _decaler_revision(at: AppTest) -> None:
    at.session_state["revision"] = int(at.session_state["revision"]) + 1


def _injecter_scenarios(at: AppTest, scenarios: tuple[Scenario, ...]) -> None:
    at.session_state["scenarios"] = scenarios
    # Nouvelle clé d'éditeur pour que le tableau soit remonté avec ces données.
    _decaler_revision(at)


def _avec_p(probabilites: list[float]) -> tuple[Scenario, ...]:
    return tuple(
        replace(scenario, probabilite=p)
        for scenario, p in zip(scenarios_reference(), probabilites)
    )


# ---------------------------------------------------------------------------
# Rendu initial (cas de référence)
# ---------------------------------------------------------------------------


def test_rendu_initial_cas_de_reference() -> None:
    at = _lancer()

    assert [onglet.label for onglet in at.tabs] == [
        "Scénarios A vs B",
        "Import marchés",
        "Graphiques & SML",
        "Analyse & Transparence",
        "Import/Export",
    ]
    assert [bouton.label for bouton in at.button][:2] == [
        "Normaliser les probabilités",
        "Recharger le cas de référence",
    ]
    assert at.radio[0].label == "Unité des taux"
    assert at.radio[0].value == "pct"
    assert _rf(at).label == "Taux sans risque Rf"
    assert _rf(at).value == pytest.approx(5.0)
    assert len(at.get("plotly_chart")) == 2

    # Tableau édité : P en fraction, taux en points de pourcentage.
    editeur = at.get("data_editor")[0].value
    assert list(editeur.columns) == ["nom", "probabilite", "r_marche", "r_a", "r_b"]
    assert list(editeur["nom"]) == ["Récession", "Central", "Expansion"]
    assert list(editeur["probabilite"]) == pytest.approx([0.30, 0.40, 0.30])
    assert list(editeur["r_marche"]) == pytest.approx([-5.0, 10.0, 25.0])
    assert list(editeur["r_a"]) == pytest.approx([-12.0, 12.0, 36.0])
    assert list(editeur["r_b"]) == pytest.approx([2.0, 9.0, 16.0])

    bandeau = _bandeau(at)
    assert "bandeau-ok" in bandeau
    assert f"ΣP = {formater_probabilite(1.0)} · dans la tolérance (± 0,001)" in bandeau
    assert "Contrôles validés — calcul effectué" in bandeau
    assert f"Rf = {formater_pourcentage(0.05)}" in bandeau
    assert f"σ_M = {formater_pourcentage(0.1161895)} · Var(R_M) &gt; 0" in bandeau
    assert "bandeau-alerte" not in bandeau


def test_rendu_initial_comparatif_et_sml() -> None:
    at = _lancer()

    carte_a = _carte(at, "A")
    assert "Titre A" in carte_a
    assert "Surévalué" in carte_a
    assert "badge-sur_evalue" in carte_a
    for attendu in (
        formater_pourcentage(0.12),  # E(R)
        formater_beta(1.6),
        formater_pourcentage(0.13),  # requis
        formater_points(-0.01),  # alpha
        formater_pourcentage(0.1859032),  # sigma
        "0,377",  # Sharpe
    ):
        assert attendu in carte_a

    carte_b = _carte(at, "B")
    assert "Titre B" in carte_b
    assert "Sous-évalué" in carte_b
    assert "badge-sous_evalue" in carte_b
    for attendu in (
        formater_pourcentage(0.09),
        formater_beta(7 / 15),
        formater_pourcentage(7.333333333333333 / 100),
        formater_points(0.05 / 3),
        formater_pourcentage(0.0542218),
        "0,738",
    ):
        assert attendu in carte_b

    ecarts = _html_contenant(at, 'class="ecarts"')[0]
    assert formater_beta(1.6 - 7 / 15, signe=True) in ecarts
    assert formater_points(-0.01 - 0.05 / 3) in ecarts
    assert "−0,361" in ecarts
    assert "A est plus sensible au marché que B" in ecarts
    assert "En faveur de B" in ecarts

    tableau = _html_contenant(at, "tableau-detail")[0]
    assert "Détail des calculs" in tableau
    assert "Badge" not in tableau  # pas de texte technique parasite
    assert "Surévalué" in tableau and "Sous-évalué" in tableau

    lecture = _html_contenant(at, "carte-lecture")[0]
    assert "Lecture de la SML" in lecture
    assert "au-dessus de la droite SML" in lecture
    assert "sous la droite SML" in lecture
    assert "titre sous-évalué" in lecture
    assert "titre surévalué" in lecture

    pied = _html_contenant(at, 'class="pied"')[0]
    assert VERSION_APPLICATION in pied
    assert "ammc.ma" in pied
    assert "pas un conseil en investissement" in pied
    assert "conforme" not in pied.lower()
    assert "approuv" not in pied.lower()


def test_bandeau_sml_et_survol_des_points() -> None:
    at = _lancer()

    bandeau = _bandeau(at)
    # Le bandeau est unique et placé avant les onglets dans l'arbre de rendu.
    corps = _html(at)
    assert sum("bandeau-controle" in bloc for bloc in corps) == 1
    assert "Bandeau de contrôle" in bandeau

    graphiques = at.get("plotly_chart")
    assert len(graphiques) == 2
    serialises = [
        json.dumps(json.loads(g.proto.spec), ensure_ascii=False) for g in graphiques
    ]
    # Le premier graphique est la SML : Rf, M, A, B et les alphas sont présents.
    sml = serialises[0]
    for attendu in (
        "Titre A",
        "Titre B",
        "Rf",
        "M — marché",
        "Droite de marché (MEDAF)",
        formater_points(-0.01),
        formater_points(0.05 / 3),
    ):
        assert attendu in sml
    barres = serialises[1]
    for attendu in ("Rendement attendu E(R)", "Rendement requis (MEDAF)", "Titre A", "Titre B"):
        assert attendu in barres


# ---------------------------------------------------------------------------
# Paramètres : Rf et unité
# ---------------------------------------------------------------------------


def test_changement_rf_met_a_jour_bandeau_et_resultats() -> None:
    at = _lancer()
    _rf(at).set_value(4.0).run()
    assert at.exception == []

    bandeau = _bandeau(at)
    assert f"Rf = {formater_pourcentage(0.04)}" in bandeau
    assert "ΣP = 1,0000 · dans la tolérance" in bandeau

    carte_a = _carte(at, "A")
    # Requis A = 4 % + 1,6 × (10 % − 4 %) = 13,60 % ; alpha = −1,60 pt ; Sharpe ≈ 0,430.
    assert formater_pourcentage(0.136) in carte_a
    assert formater_points(-0.016) in carte_a
    assert "0,430" in carte_a

    carte_b = _carte(at, "B")
    # Requis B = 4 % + (7/15) × 6 % = 6,80 % ; alpha = +2,20 pt ; Sharpe ≈ 0,922.
    assert formater_pourcentage(0.068) in carte_b
    assert formater_points(0.022) in carte_b
    assert "0,922" in carte_b
    assert len(at.get("plotly_chart")) == 2


def test_changement_unite_conserve_economie_et_resultats() -> None:
    at = _lancer()

    at.radio[0].set_value("dec").run()
    assert at.exception == []
    assert _rf(at).value == pytest.approx(0.05)
    editeur = at.get("data_editor")[0].value
    assert list(editeur["probabilite"]) == pytest.approx([0.30, 0.40, 0.30])
    assert list(editeur["r_marche"]) == pytest.approx([-0.05, 0.10, 0.25])
    assert list(editeur["r_a"]) == pytest.approx([-0.12, 0.12, 0.36])
    assert list(editeur["r_b"]) == pytest.approx([0.02, 0.09, 0.16])
    # Les résultats ne changent pas : même cas de référence.
    assert formater_beta(1.6) in _carte(at, "A")
    assert formater_points(-0.01) in _carte(at, "A")
    assert "ΣP = 1,0000 · dans la tolérance" in _bandeau(at)
    assert len(at.get("plotly_chart")) == 2
    assert "décimal" in " ".join(_html(at)).lower()

    # Rf saisi en décimal : 0,04 = 4 %.
    _rf(at).set_value(0.04).run()
    assert at.exception == []
    assert f"Rf = {formater_pourcentage(0.04)}" in _bandeau(at)
    assert formater_pourcentage(0.136) in _carte(at, "A")

    at.radio[0].set_value("pct").run()
    assert at.exception == []
    assert _rf(at).value == pytest.approx(4.0)
    editeur = at.get("data_editor")[0].value
    assert list(editeur["r_marche"]) == pytest.approx([-5.0, 10.0, 25.0])
    assert f"Rf = {formater_pourcentage(0.04)}" in _bandeau(at)
    assert len(at.get("plotly_chart")) == 2


# ---------------------------------------------------------------------------
# Contrôles ΣP : bandeau, normalisation, réinitialisation
# ---------------------------------------------------------------------------


def test_alerte_somme_p_dans_le_bandeau_et_normalisation() -> None:
    at = _lancer()
    _injecter_scenarios(at, _avec_p([0.20, 0.30, 0.30]))
    at.run()
    assert at.exception == []

    # Bandeau : alerte explicite sur ΣP, calcul bloqué.
    bandeau = _bandeau(at)
    assert "bandeau-alerte" in bandeau
    assert "Alerte ΣP : ΣP = 0,8000" in bandeau
    assert "écart −0,2000" in bandeau
    assert "tolérance ± 0,001" in bandeau
    assert "normalisez ou corrigez les poids" in bandeau
    assert "Calcul bloqué — 1 contrôle en échec" in bandeau
    assert "conforme" not in bandeau
    assert len(at.get("plotly_chart")) == 0
    assert _html_contenant(at, 'class="tableau-detail"') == []

    panneaux = _panneaux_erreur(at)
    assert any("La somme des probabilités vaut 0.800000" in p for p in panneaux)
    # Un panneau dans l'onglet Scénarios, un dans l'onglet Graphiques & SML.
    assert any("Graphiques indisponibles" in p for p in panneaux)

    # Normalisation : ΣP devient 1, les poids sont divisés par ΣP.
    at.button[0].click().run()
    assert at.exception == []
    assert any("Probabilités normalisées" in message.value for message in at.success)
    editeur = at.get("data_editor")[0].value
    assert list(editeur["probabilite"]) == pytest.approx([0.25, 0.375, 0.375])
    bandeau = _bandeau(at)
    assert "bandeau-ok" in bandeau
    assert "ΣP = 1,0000 · dans la tolérance (± 0,001)" in bandeau
    assert "Alerte ΣP" not in bandeau
    assert len(at.get("plotly_chart")) == 2
    assert _panneaux_erreur(at) == []

    # Les cartes affichent exactement les chiffres du moteur pour les poids normalisés.
    attendu = calculer_capm(normaliser_scenarios(_avec_p([0.20, 0.30, 0.30])), 0.05)
    assert formater_pourcentage(attendu.titre_a.rendement_attendu) in _carte(at, "A")
    assert formater_pourcentage(attendu.titre_b.rendement_attendu) in _carte(at, "B")
    assert attendu.titre_a.rendement_attendu == pytest.approx(0.15)
    assert attendu.titre_b.rendement_attendu == pytest.approx(0.09875)
    assert attendu.marche.rendement_attendu == pytest.approx(0.11875)
    contexte = _html_contenant(at, "contexte-marche")[0]
    assert f"E(R_M) = {formater_pourcentage(attendu.marche.rendement_attendu)}" in contexte
    assert f"σ_M = {formater_pourcentage(attendu.marche.ecart_type)}" in bandeau


def test_normalisation_refusee_si_probabilite_invalide() -> None:
    at = _lancer()
    _injecter_scenarios(at, _avec_p([0.20, 0.30, 1.30]))
    at.run()
    assert at.exception == []

    bandeau = _bandeau(at)
    assert "bandeau-alerte" in bandeau
    assert "Alerte ΣP" in bandeau
    assert "P hors de [0, 1]" in bandeau
    assert len(at.get("plotly_chart")) == 0

    at.button[0].click().run()
    assert at.exception == []
    # Le clic n'a rien normalisé : l'erreur de normalisation est affichée.
    assert any("Normalisation impossible" in p for p in _panneaux_erreur(at))
    editeur = at.get("data_editor")[0].value
    assert list(editeur["probabilite"]) == pytest.approx([0.20, 0.30, 1.30])
    assert "Alerte ΣP" in _bandeau(at)
    assert len(at.get("plotly_chart")) == 0


def test_reinitialisation_du_cas_de_reference() -> None:
    at = _lancer()
    _injecter_scenarios(at, _avec_p([0.25, 0.375, 0.375]))
    at.run()  # applique la nouvelle révision avant de modifier Rf
    _rf(at).set_value(4.0).run()
    assert at.exception == []
    assert f"Rf = {formater_pourcentage(0.04)}" in _bandeau(at)

    at.button[1].click().run()
    assert at.exception == []
    assert any("Cas de référence fictif rechargé" in message.value for message in at.success)
    assert _rf(at).value == pytest.approx(5.0)
    editeur = at.get("data_editor")[0].value
    assert list(editeur["probabilite"]) == pytest.approx([0.30, 0.40, 0.30])
    assert list(editeur["r_marche"]) == pytest.approx([-5.0, 10.0, 25.0])
    assert f"Rf = {formater_pourcentage(0.05)}" in _bandeau(at)
    assert formater_beta(1.6) in _carte(at, "A")
    assert formater_points(-0.01) in _carte(at, "A")
    assert len(at.get("plotly_chart")) == 2


def test_somme_dans_la_tolerance_acceptee_sans_renormalisation() -> None:
    # ΣP = 1,0005 : acceptée telle quelle (pas de renormalisation automatique).
    at = _lancer()
    _injecter_scenarios(at, _avec_p([0.30, 0.40, 0.3005]))
    at.run()
    assert at.exception == []
    bandeau = _bandeau(at)
    assert "bandeau-ok" in bandeau
    assert "ΣP = 1,0005 · dans la tolérance (± 0,001)" in bandeau
    assert "Alerte ΣP" not in bandeau
    assert len(at.get("plotly_chart")) == 2
    editeur = at.get("data_editor")[0].value
    assert list(editeur["probabilite"]) == pytest.approx([0.30, 0.40, 0.3005])


def test_somme_hors_tolerance_juste_au_dela_de_la_borne() -> None:
    at = _lancer()
    _injecter_scenarios(at, _avec_p([0.30, 0.40, 0.3011]))
    at.run()
    assert at.exception == []
    bandeau = _bandeau(at)
    assert "Alerte ΣP : ΣP = 1,0011" in bandeau
    assert "écart +0,0011" in bandeau
    assert "tolérance ± 0,001" in bandeau
    assert len(at.get("plotly_chart")) == 0


# ---------------------------------------------------------------------------
# Autres contrôles bloquants
# ---------------------------------------------------------------------------


def test_probabilite_manquante_bandeau_et_blocage() -> None:
    at = _lancer()
    scenarios = list(scenarios_reference())
    scenarios[1] = replace(scenarios[1], probabilite=None)
    _injecter_scenarios(at, tuple(scenarios))
    at.run()
    assert at.exception == []

    bandeau = _bandeau(at)
    assert "bandeau-alerte" in bandeau
    assert "ΣP indisponible — probabilité manquante ou invalide" in bandeau
    assert "Calcul bloqué — 1 contrôle en échec" in bandeau
    assert len(at.get("plotly_chart")) == 0
    assert _html_contenant(at, 'class="carte carte-a"') == []
    assert any("manquante" in p for p in _panneaux_erreur(at))


def test_variance_marche_nulle_bandeau_et_blocage() -> None:
    at = _lancer()
    scenarios = tuple(replace(s, r_marche=0.10) for s in scenarios_reference())
    _injecter_scenarios(at, scenarios)
    at.run()
    assert at.exception == []

    bandeau = _bandeau(at)
    # ΣP reste affichée conforme ; le blocage vient de Var(R_M) = 0.
    assert "ΣP = 1,0000 · dans la tolérance (± 0,001)" in bandeau
    assert "bandeau-alerte" in bandeau
    assert "Calcul bloqué — 1 contrôle en échec" in bandeau
    # Aucune puce « marché valide » : σ_M et Var(R_M) > 0 ne sont pas affichées.
    assert f"σ_M = {formater_pourcentage(0.1161895)}" not in bandeau
    assert "Var(R_M) &gt; 0" not in bandeau
    assert len(at.get("plotly_chart")) == 0
    assert any("Variance du marché nulle ou négligeable" in p for p in _panneaux_erreur(at))


def test_rf_manquant_bandeau_et_blocage() -> None:
    at = _lancer()
    at.session_state["rf"] = None
    _decaler_revision(at)
    at.run()
    assert at.exception == []
    assert _rf(at).value is None

    bandeau = _bandeau(at)
    assert "ΣP = 1,0000 · dans la tolérance (± 0,001)" in bandeau
    assert "bandeau-alerte" in bandeau
    assert "Calcul bloqué — 1 contrôle en échec" in bandeau
    assert len(at.get("plotly_chart")) == 0
    assert any("Rf" in p and "manquante" in p for p in _panneaux_erreur(at))


def test_rendements_manquants_bloquent_le_calcul() -> None:
    at = _lancer()
    scenarios = list(scenarios_reference())
    scenarios[0] = replace(scenarios[0], r_marche=None)
    scenarios[2] = replace(scenarios[2], r_b=None)
    _injecter_scenarios(at, tuple(scenarios))
    at.run()
    assert at.exception == []

    bandeau = _bandeau(at)
    assert "ΣP = 1,0000 · dans la tolérance (± 0,001)" in bandeau
    assert "Calcul bloqué — 2 contrôles en échec" in bandeau
    assert len(at.get("plotly_chart")) == 0
    panneaux = _panneaux_erreur(at)
    assert any("R_M" in p and "manquante" in p for p in panneaux)
    assert any("R_B" in p and "manquante" in p for p in panneaux)


def test_tableau_vide_bandeau_et_blocage() -> None:
    at = _lancer()
    _injecter_scenarios(at, ())
    at.run()
    assert at.exception == []
    bandeau = _bandeau(at)
    assert "ΣP indisponible — probabilité manquante ou invalide" in bandeau
    assert "Calcul bloqué" in bandeau
    assert len(at.get("plotly_chart")) == 0
    assert any("Aucun scénario" in p for p in _panneaux_erreur(at))
