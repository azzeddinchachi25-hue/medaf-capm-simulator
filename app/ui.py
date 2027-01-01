"""Styles et composants HTML de l'interface (aucune logique de calcul)."""

from __future__ import annotations

from html import escape
from typing import Sequence

from core import (
    CAPMResult,
    Diagnostic,
    MetriquesActif,
    formater_beta,
    formater_nombre,
    formater_points,
    formater_pourcentage,
    formater_probabilite,
    formater_sharpe,
)
from core.version import VERSION_APPLICATION
from app.charts import COULEUR_A, COULEUR_B, COULEUR_MARCHE, COULEUR_RF
from app.state import ContexteSimulation

FEUILLE_DE_STYLE = """
<style>
:root {
  --ink: #0f172a;
  --muted: #64748b;
  --line: #e2e8f0;
  --bg: #f4f6fb;
  --card: #ffffff;
  --a: #2563eb;
  --b: #d97706;
  --ok: #0b7a53;
  --bad: #b42318;
  --warn: #b45309;
}
html, body, [class*="css"] {
  font-family: "Inter", "Segoe UI", system-ui, -apple-system, sans-serif;
}
.stApp {
  background:
    radial-gradient(1100px 460px at 8% -8%, #e3edff 0%, rgba(227,237,255,0) 62%),
    radial-gradient(900px 420px at 100% 0%, #fff3df 0%, rgba(255,243,223,0) 58%),
    var(--bg);
  color: var(--ink);
}
.block-container {
  max-width: 1220px;
  padding-top: 4.2rem;
  padding-bottom: 2.5rem;
}
#MainMenu { visibility: hidden; }
[data-testid="stToolbar"] { display: none; }
[data-testid="stDecoration"] { display: none; }
header[data-testid="stHeader"] {
  background: rgba(244, 246, 251, 0.82);
  backdrop-filter: blur(8px);
}
[data-testid="stSidebar"] {
  background: #ffffff;
  border-right: 1px solid var(--line);
}
[data-testid="stSidebar"] .block-container { padding-top: 1.2rem; }
.hero {
  background: linear-gradient(135deg, #0f172a 0%, #172554 55%, #1e3a8a 100%);
  color: #ffffff;
  border-radius: 22px;
  padding: 26px 30px 24px;
  margin-bottom: 14px;
  position: relative;
  overflow: hidden;
  box-shadow: 0 18px 40px rgba(15, 23, 42, 0.18);
}
.hero::after {
  content: "";
  position: absolute;
  right: -70px;
  top: -90px;
  width: 280px;
  height: 280px;
  border-radius: 50%;
  background: radial-gradient(circle, rgba(245, 158, 11, 0.45) 0%, rgba(245, 158, 11, 0) 68%);
  pointer-events: none;
}
.hero-top { display: flex; gap: 8px; flex-wrap: wrap; margin-bottom: 12px; }
.hero .pastille {
  display: inline-flex;
  align-items: center;
  padding: 4px 11px;
  border-radius: 999px;
  font-size: 0.73rem;
  font-weight: 700;
  letter-spacing: 0.04em;
  background: rgba(255, 255, 255, 0.10);
  border: 1px solid rgba(255, 255, 255, 0.22);
  color: #e2e8f0;
}
.hero .pastille-forte { background: #f59e0b; color: #1f2937; border-color: #f59e0b; }
.hero h1 {
  color: #ffffff;
  font-size: clamp(1.6rem, 2.6vw, 2.15rem);
  line-height: 1.15;
  margin: 0 0 8px 0;
  font-weight: 800;
  letter-spacing: -0.02em;
}
.hero h1 .a { color: #93c5fd; }
.hero h1 .b { color: #fbbf24; }
.hero p { color: #cbd5e1; margin: 0; font-size: 0.97rem; max-width: 840px; line-height: 1.5; }
.section-titre { margin: 2px 0 0 0; }
.section-titre .surtitre {
  color: #2563eb;
  font-size: 0.72rem;
  font-weight: 800;
  letter-spacing: 0.1em;
  text-transform: uppercase;
  margin-bottom: 4px;
}
.section-titre h2, .section-titre h3 {
  font-size: 1.3rem;
  font-weight: 800;
  margin: 0 0 4px 0;
  color: var(--ink);
  letter-spacing: -0.01em;
  padding: 0;
}
.section-titre h3 { font-size: 1.12rem; }
.section-titre p { color: var(--muted); margin: 0; font-size: 0.92rem; line-height: 1.5; }
.stTabs [data-baseweb="tab-list"] { gap: 6px; border-bottom: 1px solid var(--line); }
.stTabs [data-baseweb="tab"] {
  height: 46px;
  padding: 0 18px;
  border-radius: 12px 12px 0 0;
  font-weight: 650;
  color: #475569;
  background: transparent;
}
.stTabs [data-baseweb="tab"]:hover { color: #1d4ed8; background: rgba(37, 99, 235, 0.05); }
.stTabs [aria-selected="true"] { color: #1d4ed8 !important; background: rgba(37, 99, 235, 0.08) !important; }
.stTabs [data-baseweb="tab-highlight"] { background-color: #2563eb; height: 3px; }
.stTabs [data-baseweb="tab-border"] { display: none; }
.stButton > button { border-radius: 10px; font-weight: 650; }
.stButton > button[kind="primary"] { background: #1d4ed8; border-color: #1d4ed8; }
.stButton > button[kind="primary"]:hover { background: #1e40af; border-color: #1e40af; }
[data-testid="stVerticalBlockBorderWrapper"] {
  background: var(--card);
  border: 1px solid var(--line);
  border-radius: 16px;
  padding: 14px 16px;
  box-shadow: 0 8px 24px rgba(15, 23, 42, 0.04);
}
[data-testid="stPlotlyChart"] {
  background: var(--card);
  border: 1px solid var(--line);
  border-radius: 16px;
  padding: 8px 8px 2px 8px;
  box-shadow: 0 10px 28px rgba(15, 23, 42, 0.05);
}
.legende-graphique {
  color: var(--muted);
  font-size: 0.82rem;
  line-height: 1.5;
  margin: 6px 4px 0 4px;
}
.legende-graphique code {
  background: #f1f5f9;
  border-radius: 6px;
  padding: 1px 5px;
  color: #334155;
  font-size: 0.8rem;
}
.note-unite { color: var(--muted); font-size: 0.84rem; line-height: 1.45; text-align: right; }
.note-unite strong { color: #334155; }
.carte {
  background: var(--card);
  border: 1px solid var(--line);
  border-radius: 16px;
  padding: 18px 20px;
  box-shadow: 0 8px 24px rgba(15, 23, 42, 0.045);
  height: 100%;
}
.carte-a { border-top: 4px solid var(--a); }
.carte-b { border-top: 4px solid var(--b); }
.carte-entete { display: flex; align-items: center; justify-content: space-between; gap: 10px; }
.titre-actif { display: flex; align-items: center; gap: 9px; font-weight: 800; font-size: 1.05rem; }
.point-actif { width: 10px; height: 10px; border-radius: 50%; display: inline-block; flex: 0 0 auto; }
.badge {
  display: inline-flex;
  align-items: center;
  padding: 4px 11px;
  border-radius: 999px;
  font-size: 0.76rem;
  font-weight: 750;
  border: 1px solid transparent;
  white-space: nowrap;
}
.badge-sous_evalue { background: #e7f6ee; color: #0b6b45; border-color: #b7e4cd; }
.badge-sur_evalue { background: #fdecec; color: #a41f1f; border-color: #f5c2c2; }
.badge-equilibre { background: #fff5db; color: #7a5200; border-color: #f3d999; }
.kpi-grille { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 10px; margin: 12px 0 10px; }
.kpi { background: #f8fafc; border: 1px solid #edf1f7; border-radius: 12px; padding: 10px 12px; min-width: 0; }
.kpi-label {
  font-size: 0.69rem;
  text-transform: uppercase;
  letter-spacing: 0.07em;
  color: var(--muted);
  font-weight: 750;
  margin-bottom: 3px;
  white-space: nowrap;
}
.kpi-valeur {
  font-size: 1.38rem;
  font-weight: 800;
  color: var(--ink);
  line-height: 1.2;
  font-variant-numeric: tabular-nums;
  letter-spacing: -0.01em;
}
.kpi-note { font-size: 0.73rem; color: var(--muted); margin-top: 2px; }
.kpi-alpha-sous_evalue { background: #f0faf5; border-color: #b7e4cd; }
.kpi-alpha-sous_evalue .kpi-valeur { color: #0b7a53; }
.kpi-alpha-sur_evalue { background: #fef4f4; border-color: #f5c2c2; }
.kpi-alpha-sur_evalue .kpi-valeur { color: #b42318; }
.kpi-alpha-equilibre { background: #fffaf0; border-color: #f3d999; }
.kpi-alpha-equilibre .kpi-valeur { color: #7a5200; }
.carte-pied {
  display: flex;
  flex-wrap: wrap;
  gap: 6px 14px;
  color: var(--muted);
  font-size: 0.83rem;
  border-top: 1px dashed var(--line);
  padding-top: 10px;
  margin-top: 2px;
}
.carte-pied strong { color: #334155; font-weight: 700; }
.ecarts { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 12px; margin-top: 2px; }
.ecart {
  background: var(--card);
  border: 1px solid var(--line);
  border-radius: 14px;
  padding: 12px 16px;
  display: flex;
  flex-direction: column;
  gap: 2px;
  box-shadow: 0 6px 18px rgba(15, 23, 42, 0.035);
}
.ecart-label {
  color: var(--muted);
  font-size: 0.73rem;
  font-weight: 750;
  text-transform: uppercase;
  letter-spacing: 0.06em;
}
.ecart-valeur { font-size: 1.3rem; font-weight: 800; font-variant-numeric: tabular-nums; color: var(--ink); }
.ecart-note { font-size: 0.8rem; color: var(--muted); }
.tableau-carte {
  background: var(--card);
  border: 1px solid var(--line);
  border-radius: 16px;
  padding: 16px 20px 8px;
  box-shadow: 0 8px 24px rgba(15, 23, 42, 0.04);
}
.tableau-entete { display: flex; justify-content: space-between; align-items: baseline; gap: 10px; flex-wrap: wrap; margin-bottom: 6px; }
.tableau-entete h4 { margin: 0; font-size: 1rem; font-weight: 800; color: var(--ink); padding: 0; }
.tableau-note { color: var(--muted); font-size: 0.8rem; }
table.tableau-detail { width: 100%; border-collapse: collapse; font-variant-numeric: tabular-nums; }
table.tableau-detail th {
  text-align: right;
  font-size: 0.72rem;
  color: var(--muted);
  text-transform: uppercase;
  letter-spacing: 0.06em;
  font-weight: 750;
  padding: 8px 10px;
  border-bottom: 1px solid var(--line);
  white-space: nowrap;
}
table.tableau-detail th:first-child, table.tableau-detail td:first-child { text-align: left; }
table.tableau-detail td {
  padding: 9px 10px;
  text-align: right;
  border-bottom: 1px solid #f1f5f9;
  font-size: 0.92rem;
  color: #334155;
}
table.tableau-detail tr:last-child td { border-bottom: none; }
table.tableau-detail td:first-child { color: #475569; font-weight: 600; }
table.tableau-detail td.valeur-forte { font-weight: 750; color: var(--ink); }
.texte-sous_evalue { color: #0b7a53; font-weight: 750; }
.texte-sur_evalue { color: #b42318; font-weight: 750; }
.texte-equilibre { color: #7a5200; font-weight: 750; }
.bandeau-controle {
  display: flex;
  align-items: center;
  gap: 8px 14px;
  flex-wrap: wrap;
  background: var(--card);
  border: 1px solid var(--line);
  border-left: 5px solid #cbd5e1;
  border-radius: 14px;
  padding: 10px 16px;
  margin: 2px 0 6px;
  box-shadow: 0 6px 18px rgba(15, 23, 42, 0.04);
}
.bandeau-controle.bandeau-ok { border-left-color: #0b7a53; }
.bandeau-controle.bandeau-alerte { border-left-color: #b42318; background: #fffafa; }
.bandeau-titre {
  font-size: 0.7rem;
  font-weight: 800;
  text-transform: uppercase;
  letter-spacing: 0.09em;
  color: var(--muted);
  white-space: nowrap;
}
.bandeau-chips { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; }
.chip {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  padding: 4px 11px;
  border-radius: 999px;
  font-size: 0.8rem;
  font-weight: 650;
  border: 1px solid transparent;
  line-height: 1.35;
}
.chip-ok { background: #e9f7f0; color: #0b6b45; border-color: #b7e4cd; }
.chip-alerte { background: #fdecec; color: #a41f1f; border-color: #f5c2c2; font-weight: 750; }
.chip-neutre { background: #f1f5f9; color: #475569; border-color: #e2e8f0; }
.chip-info { background: #eef4ff; color: #1e40af; border-color: #c7d7fe; }
.contexte-marche { display: flex; flex-wrap: wrap; align-items: center; gap: 8px 12px; margin: 2px 0; }
.panneau-erreur {
  background: #fff7f7;
  border: 1px solid #f5c2c2;
  border-left: 5px solid #b42318;
  border-radius: 14px;
  padding: 14px 18px;
}
.panneau-erreur .titre { color: #8f1d1d; font-weight: 800; font-size: 0.95rem; margin-bottom: 6px; }
.panneau-erreur ul { margin: 0; padding-left: 18px; color: #7f1d1d; font-size: 0.9rem; line-height: 1.55; }
.panneau-info {
  background: #f8fafc;
  border: 1px dashed #cbd5e1;
  border-radius: 14px;
  padding: 14px 18px;
  color: #475569;
  font-size: 0.9rem;
  line-height: 1.5;
}
.carte-lecture { padding: 18px 20px; }
.carte-lecture h4 { margin: 0 0 4px 0; font-size: 1rem; font-weight: 800; color: var(--ink); padding: 0; }
.carte-lecture .sous-titre { color: var(--muted); font-size: 0.82rem; margin-bottom: 8px; }
.ligne-lecture { display: flex; gap: 10px; padding: 9px 0; border-bottom: 1px dashed var(--line); align-items: flex-start; }
.ligne-lecture:last-child { border-bottom: none; padding-bottom: 0; }
.puce { width: 10px; height: 10px; border-radius: 50%; margin-top: 5px; flex: 0 0 auto; }
.ligne-lecture .contenu { font-size: 0.86rem; line-height: 1.5; color: #334155; }
.ligne-lecture .contenu strong { color: var(--ink); }
.ligne-lecture .detail { display: block; color: var(--muted); font-size: 0.79rem; margin-top: 2px; }
.marque { font-size: 1.15rem; font-weight: 800; letter-spacing: 0.06em; color: var(--ink); }
.marque span { color: var(--a); }
.marque-sous { color: var(--muted); font-size: 0.8rem; margin-top: 2px; margin-bottom: 6px; }
.avertissement {
  background: #f8fafc;
  border: 1px solid var(--line);
  border-left: 4px solid #f59e0b;
  border-radius: 12px;
  padding: 12px 13px;
  font-size: 0.8rem;
  line-height: 1.5;
  color: #475569;
}
.avertissement strong { color: var(--ink); }
.avertissement a, .pied a { color: #1d4ed8; text-decoration: none; }
.avertissement a:hover, .pied a:hover { text-decoration: underline; }
.pied {
  margin-top: 26px;
  padding-top: 14px;
  border-top: 1px solid var(--line);
  color: var(--muted);
  font-size: 0.78rem;
  line-height: 1.55;
  display: flex;
  justify-content: space-between;
  gap: 8px 18px;
  flex-wrap: wrap;
}
/* Onglet Import / Export */
.contenu-export { display: flex; flex-direction: column; gap: 7px; }
.export-entete { display: flex; align-items: center; justify-content: space-between; gap: 8px; flex-wrap: wrap; }
.export-badge {
  display: inline-flex;
  align-items: center;
  padding: 3px 10px;
  border-radius: 8px;
  font-size: 0.73rem;
  font-weight: 800;
  letter-spacing: 0.06em;
  border: 1px solid transparent;
}
.export-badge-xlsx { background: #e7f6ee; color: #0b6b45; border-color: #b7e4cd; }
.export-badge-docx { background: #eef4ff; color: #1e40af; border-color: #c7d7fe; }
.export-badge-pdf { background: #fdecec; color: #a41f1f; border-color: #f5c2c2; }
.export-format {
  font-size: 0.72rem;
  font-weight: 750;
  color: var(--muted);
  text-transform: uppercase;
  letter-spacing: 0.06em;
}
.contenu-export h4 { margin: 0; font-size: 1.04rem; font-weight: 800; color: var(--ink); padding: 0; line-height: 1.3; }
.contenu-export p { margin: 0; color: var(--muted); font-size: 0.87rem; line-height: 1.5; }
.liste-export { margin: 1px 0 4px; padding-left: 18px; color: #334155; font-size: 0.82rem; line-height: 1.55; }
.liste-export li { margin: 1px 0; }
.bandeau-export {
  background: var(--card);
  border: 1px solid var(--line);
  border-left: 5px solid #2563eb;
  border-radius: 14px;
  padding: 11px 16px;
  margin: 12px 0 10px;
  box-shadow: 0 6px 18px rgba(15, 23, 42, 0.04);
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px 12px;
}
.export-meta-source { font-size: 0.82rem; color: #334155; line-height: 1.45; }
.export-meta-source strong { color: var(--ink); }
.export-empreinte { flex-basis: 100%; font-size: 0.76rem; color: var(--muted); line-height: 1.4; }
.export-empreinte code {
  background: #f1f5f9;
  border-radius: 6px;
  padding: 1px 6px;
  color: #334155;
  font-size: 0.74rem;
}
.export-rappel {
  background: #f8fafc;
  border: 1px dashed #cbd5e1;
  border-radius: 14px;
  padding: 12px 16px;
  color: #475569;
  font-size: 0.85rem;
  line-height: 1.55;
  margin-top: 4px;
}
.export-rappel strong { color: var(--ink); }
.defilement-tableau { overflow-x: auto; margin-top: 8px; }
.grille-table { border-collapse: separate; border-spacing: 3px; width: 100%; font-size: 0.82rem; }
.grille-table th, .grille-table td {
  padding: 7px 10px;
  border: 1px solid var(--line);
  border-radius: 7px;
  text-align: center;
  white-space: nowrap;
}
.grille-table thead th, .grille-table tbody th {
  background: #f1f5f9;
  color: var(--ink);
  font-weight: 700;
}
.grille-table tbody td { color: #1e293b; font-weight: 600; }
.journal-trace .grille-table tbody th { text-align: left; white-space: normal; width: 24%; }
.journal-trace .grille-table tbody td { text-align: left; white-space: normal; font-weight: 500; }
.grille-sensibilite strong, .journal-trace > strong { color: var(--ink); font-size: 0.95rem; }
@media (max-width: 820px) {
  .hero { padding: 22px 20px; }
  .ecarts { grid-template-columns: 1fr; }
  .kpi-valeur { font-size: 1.2rem; }
  .note-unite { text-align: left; }
  .carte { padding: 16px; }
}
</style>
"""


def injecter_styles() -> None:
    """Injecte la feuille de style globale (une seule fois par rendu)."""
    import streamlit as st

    st.html(FEUILLE_DE_STYLE)


def _html_sur(texte: object) -> str:
    return escape(str(texte), quote=True)


# ---------------------------------------------------------------------------
# Structure de page
# ---------------------------------------------------------------------------


def html_entete() -> str:
    return (
        '<div class="hero">'
        '<div class="hero-top">'
        '<span class="pastille pastille-forte">Mode scénarios</span>'
        '<span class="pastille">MEDAF / CAPM</span>'
        '<span class="pastille">Outil pédagogique — pas un conseil en investissement</span>'
        "</div>"
        '<h1>Comparer deux titres, <span class="a">A</span> et <span class="b">B</span>, '
        "au regard du MEDAF</h1>"
        "<p>Probabilités de scénarios, rendements attendus, bêta, alpha de Jensen et "
        "droite de marché (SML) : un même marché, deux titres, des chiffres traçables.</p>"
        "</div>"
    )


def html_marque_sidebar() -> str:
    return (
        '<div class="marque">MEDAF<span>·</span>CAPM</div>'
        '<div class="marque-sous">Simulateur pédagogique A vs B</div>'
    )


def html_avertissement_sidebar() -> str:
    return (
        '<div class="avertissement">'
        "<strong>Outil pédagogique.</strong> Les résultats reposent uniquement sur les "
        "hypothèses que vous saisissez et ne constituent pas un conseil en investissement. "
        "<strong>Probabilités :</strong> pondérations subjectives, non estimées "
        "statistiquement (aucun intervalle de confiance, aucune renormalisation "
        "automatique). <strong>Liquidité :</strong> non évaluée (aucune donnée de "
        "volume ni de séance sans échange). "
        "Aucune conformité ni approbation de l'AMMC n'est revendiquée ; pour toute "
        'information réglementaire, consultez <a href="https://www.ammc.ma" '
        'target="_blank" rel="noopener noreferrer">ammc.ma</a>.'
        "</div>"
    )


def html_pied_de_page() -> str:
    return (
        '<div class="pied">'
        f"<span>MEDAF / CAPM — version {_html_sur(VERSION_APPLICATION)} · calculs déterministes, "
        "aucune donnée de marché n'est inventée.</span>"
        "<span>Outil pédagogique, pas un conseil en investissement · "
        '<a href="https://www.ammc.ma" target="_blank" rel="noopener noreferrer">ammc.ma</a></span>'
        "</div>"
    )


def html_section_titre(
    surtitre: str,
    titre: str,
    description: str = "",
    *,
    niveau: int = 2,
) -> str:
    balise = "h2" if niveau == 2 else "h3"
    description_html = f"<p>{_html_sur(description)}</p>" if description else ""
    return (
        '<div class="section-titre">'
        f'<div class="surtitre">{_html_sur(surtitre)}</div>'
        f"<{balise}>{_html_sur(titre)}</{balise}>"
        f"{description_html}"
        "</div>"
    )


def html_note_unite(unite: str) -> str:
    if unite == "pct":
        contenu = (
            "Taux saisis en <strong>points de pourcentage</strong> : 5 signifie 5 %. "
            "Unité modifiable dans la barre latérale."
        )
    else:
        contenu = (
            "Taux saisis en <strong>décimal</strong> : 0,05 signifie 5 %. "
            "Unité modifiable dans la barre latérale."
        )
    return (
        f'<div class="note-unite">{contenu} '
        "P reste une fraction entre 0 et 1 ; somme contrôlée à ± 0,001.</div>"
    )


# ---------------------------------------------------------------------------
# Bandeau de contrôle, erreurs, badges
# ---------------------------------------------------------------------------


def _chip(classe: str, texte: str) -> str:
    return f'<span class="chip chip-{classe}">{_html_sur(texte)}</span>'


def html_bandeau_controle(ctx: ContexteSimulation) -> str:
    """Bandeau de contrôle : alertes ΣP, bornes, état du calcul, Rf, marché."""
    etat = ctx.etat_probabilites
    chips: list[str] = []

    if etat.somme is None:
        chips.append(_chip("neutre", "ΣP indisponible — probabilité manquante ou invalide"))
        if etat.bornes_ok is False:
            chips.append(_chip("alerte", "Probabilité P hors de [0, 1]"))
    else:
        texte_somme = f"ΣP = {formater_probabilite(etat.somme)}"
        ecart_texte = (
            formater_nombre(etat.ecart, 4, signe=True) if etat.ecart is not None else "n.d."
        )
        if etat.bornes_ok is False:
            if etat.somme_ok:
                chips.append(_chip("alerte", f"{texte_somme} · probabilité P hors de [0, 1]"))
            else:
                chips.append(
                    _chip("alerte", f"{texte_somme} · P hors de [0, 1] et somme hors tolérance")
                )
        elif etat.somme_ok:
            chips.append(_chip("ok", f"{texte_somme} · dans la tolérance (± 0,001)"))
        if etat.somme_ok is False and etat.bornes_ok is not False:
            chips.append(
                _chip(
                    "alerte",
                    f"Alerte ΣP : {texte_somme} · écart {ecart_texte} "
                    "(tolérance ± 0,001) — normalisez ou corrigez les poids",
                )
            )
        elif etat.somme_ok is False and etat.bornes_ok is False:
            chips.append(
                _chip(
                    "alerte",
                    f"Alerte ΣP : écart {ecart_texte} (tolérance ± 0,001)",
                )
            )

    if ctx.resultat is not None:
        resultat = ctx.resultat
        chips.append(_chip("ok", "Contrôles validés — calcul effectué"))
        chips.append(_chip("ok", f"Rf = {formater_pourcentage(resultat.rf)}"))
        chips.append(
            _chip(
                "ok",
                f"σ_M = {formater_pourcentage(resultat.marche.ecart_type)} · Var(R_M) > 0",
            )
        )
    else:
        nombre = len(ctx.erreurs)
        chips.append(
            _chip(
                "alerte",
                f"Calcul bloqué — {nombre} contrôle{'s' if nombre > 1 else ''} en échec",
            )
        )

    classe = "bandeau-ok" if ctx.resultat is not None else "bandeau-alerte"
    return (
        f'<div class="bandeau-controle {classe}" role="status">'
        '<span class="bandeau-titre">Bandeau de contrôle</span>'
        f'<div class="bandeau-chips">{"".join(chips)}</div>'
        "</div>"
    )


def html_panneau_erreurs(
    erreurs: Sequence[str],
    titre: str = "Calcul bloqué — contrôles à corriger",
) -> str:
    items = "".join(f"<li>{_html_sur(message)}</li>" for message in erreurs)
    return (
        '<div class="panneau-erreur" role="alert">'
        f'<div class="titre">{_html_sur(titre)}</div>'
        f"<ul>{items}</ul>"
        "</div>"
    )


def html_badge(diagnostic: Diagnostic) -> str:
    return (
        f'<span class="badge badge-{diagnostic.value}">'
        f"{_html_sur(diagnostic.libelle)}</span>"
    )


# ---------------------------------------------------------------------------
# Comparatif A vs B
# ---------------------------------------------------------------------------


def html_carte_actif(actif: MetriquesActif) -> str:
    couleur = COULEUR_A if actif.cle == "A" else COULEUR_B
    classe_alpha = f"kpi kpi-alpha-{actif.diagnostic.value}"
    sharpe = formater_sharpe(actif.sharpe)
    return (
        f'<div class="carte carte-{actif.cle.lower()}">'
        '<div class="carte-entete">'
        f'<div class="titre-actif"><span class="point-actif" style="background:{couleur}"></span>'
        f"{_html_sur(actif.libelle)}</div>"
        f"{html_badge(actif.diagnostic)}"
        "</div>"
        '<div class="kpi-grille">'
        '<div class="kpi"><div class="kpi-label">E(R) attendu</div>'
        f'<div class="kpi-valeur">{formater_pourcentage(actif.rendement_attendu)}</div></div>'
        '<div class="kpi"><div class="kpi-label">Bêta (β)</div>'
        f'<div class="kpi-valeur">{formater_beta(actif.beta)}</div></div>'
        '<div class="kpi"><div class="kpi-label">Rendement requis</div>'
        f'<div class="kpi-valeur">{formater_pourcentage(actif.rendement_requis)}</div></div>'
        f'<div class="{classe_alpha}"><div class="kpi-label">Alpha de Jensen</div>'
        f'<div class="kpi-valeur">{formater_points(actif.alpha)}</div>'
        '<div class="kpi-note">E(R) − rendement requis</div></div>'
        "</div>"
        '<div class="carte-pied">'
        f"<span>Volatilité σ : <strong>{formater_pourcentage(actif.ecart_type)}</strong></span>"
        f"<span>Ratio de Sharpe : <strong>{sharpe}</strong></span>"
        "</div>"
        "</div>"
    )


def _note_ecart(valeur: float | None, seuil: float = 1e-12) -> str:
    if valeur is None:
        return "Non défini (écart-type nul pour au moins un titre)"
    if abs(valeur) <= seuil:
        return "Valeurs identiques"
    return "En faveur de A" if valeur > 0 else "En faveur de B"


def html_ecarts(resultat: CAPMResult) -> str:
    ecart_beta = resultat.ecart_beta
    if abs(ecart_beta) <= 1e-12:
        note_beta = "Sensibilité identique au marché"
    elif ecart_beta > 0:
        note_beta = "A est plus sensible au marché que B"
    else:
        note_beta = "B est plus sensible au marché que A"

    ecart_sharpe = resultat.ecart_sharpe
    valeur_sharpe = (
        formater_nombre(ecart_sharpe, 3, signe=True) if ecart_sharpe is not None else "n.d."
    )
    return (
        '<div class="ecarts">'
        '<div class="ecart"><span class="ecart-label">Écart de bêta (A − B)</span>'
        f'<span class="ecart-valeur">{formater_beta(ecart_beta, signe=True)}</span>'
        f'<span class="ecart-note">{note_beta}</span></div>'
        '<div class="ecart"><span class="ecart-label">Écart d\'alpha (A − B)</span>'
        f'<span class="ecart-valeur">{formater_points(resultat.ecart_alpha)}</span>'
        f'<span class="ecart-note">{_note_ecart(resultat.ecart_alpha)}</span></div>'
        '<div class="ecart"><span class="ecart-label">Écart de Sharpe (A − B)</span>'
        f'<span class="ecart-valeur">{valeur_sharpe}</span>'
        f'<span class="ecart-note">{_note_ecart(ecart_sharpe)}</span></div>'
        "</div>"
    )


def html_tableau_detail(resultat: CAPMResult) -> str:
    a, b = resultat.titre_a, resultat.titre_b
    classe_a = f"texte-{a.diagnostic.value}"
    classe_b = f"texte-{b.diagnostic.value}"

    lignes = [
        (
            "Rendement attendu E(R)",
            formater_pourcentage(a.rendement_attendu),
            formater_pourcentage(b.rendement_attendu),
            formater_points(a.rendement_attendu - b.rendement_attendu),
        ),
        (
            "Volatilité σ(R)",
            formater_pourcentage(a.ecart_type),
            formater_pourcentage(b.ecart_type),
            "—",
        ),
        (
            "Bêta (β)",
            formater_beta(a.beta),
            formater_beta(b.beta),
            formater_beta(resultat.ecart_beta, signe=True),
        ),
        (
            "Rendement requis (MEDAF)",
            formater_pourcentage(a.rendement_requis),
            formater_pourcentage(b.rendement_requis),
            formater_points(a.rendement_requis - b.rendement_requis),
        ),
        (
            "Alpha de Jensen (E(R) − requis)",
            f'<span class="{classe_a}">{formater_points(a.alpha)}</span>',
            f'<span class="{classe_b}">{formater_points(b.alpha)}</span>',
            f'<span class="valeur-forte">{formater_points(resultat.ecart_alpha)}</span>',
        ),
        (
            "Ratio de Sharpe",
            formater_sharpe(a.sharpe),
            formater_sharpe(b.sharpe),
            (
                formater_nombre(resultat.ecart_sharpe, 3, signe=True)
                if resultat.ecart_sharpe is not None
                else "n.d."
            ),
        ),
    ]
    corps = "".join(
        f"<tr><td>{_html_sur(libelle)}</td><td>{col_a}</td><td>{col_b}</td>"
        f"<td>{col_ecart}</td></tr>"
        for libelle, col_a, col_b, col_ecart in lignes
    )
    corps += (
        "<tr><td>Diagnostic</td>"
        f"<td>{html_badge(a.diagnostic)}</td>"
        f"<td>{html_badge(b.diagnostic)}</td>"
        "<td>—</td></tr>"
    )
    return (
        '<div class="tableau-carte">'
        '<div class="tableau-entete">'
        "<h4>Détail des calculs</h4>"
        '<span class="tableau-note">Taux en % ; α et écarts de taux en points de '
        "pourcentage (pt). Écart défini comme A − B.</span>"
        "</div>"
        '<table class="tableau-detail">'
        "<thead><tr><th>Indicateur</th><th>Titre A</th><th>Titre B</th>"
        "<th>Écart (A − B)</th></tr></thead>"
        f"<tbody>{corps}</tbody>"
        "</table>"
        "</div>"
    )


# ---------------------------------------------------------------------------
# Onglet Graphiques & SML
# ---------------------------------------------------------------------------


def html_contexte_marche(resultat: CAPMResult) -> str:
    chips = [
        _chip("info", f"Rf = {formater_pourcentage(resultat.rf)}"),
        _chip("info", f"E(R_M) = {formater_pourcentage(resultat.marche.rendement_attendu)}"),
        _chip("info", f"Prime de marché = {formater_points(resultat.marche.prime_marche)}"),
        _chip("info", f"σ_M = {formater_pourcentage(resultat.marche.ecart_type)}"),
        _chip("info", f"ΣP = {formater_probabilite(resultat.somme_probabilites)}"),
    ]
    return (
        '<div class="contexte-marche">'
        '<span class="bandeau-titre">Marché</span>'
        f'<div class="bandeau-chips">{"".join(chips)}</div>'
        "</div>"
    )


def html_points_cles(resultat: CAPMResult) -> str:
    lignes: list[str] = []

    lignes.append(
        '<div class="ligne-lecture">'
        f'<span class="puce" style="background:{COULEUR_RF}"></span>'
        "<div class=\"contenu\"><strong>Taux sans risque Rf</strong> — β = 0 ; "
        f"rendement = {formater_pourcentage(resultat.rf)}."
        '<span class="detail">Point de départ de la droite SML : un titre de bêta nul '
        "exigerait seulement Rf.</span></div></div>"
    )

    lignes.append(
        '<div class="ligne-lecture">'
        f'<span class="puce" style="background:{COULEUR_MARCHE}"></span>'
        '<div class="contenu"><strong>Marché M</strong> — β = 1 ; '
        f"E(R_M) = {formater_pourcentage(resultat.marche.rendement_attendu)} ; "
        f"prime de marché = {formater_points(resultat.marche.prime_marche)}."
        '<span class="detail">La pente de la SML est la prime de marché : elle rémunère '
        "chaque unité de bêta.</span></div></div>"
    )

    for actif in resultat.actifs:
        couleur = COULEUR_A if actif.cle == "A" else COULEUR_B
        if actif.diagnostic is Diagnostic.SOUS_EVALUE:
            position = "au-dessus de la droite SML"
            conclusion = "titre sous-évalué"
        elif actif.diagnostic is Diagnostic.SUR_EVALUE:
            position = "sous la droite SML"
            conclusion = "titre surévalué"
        else:
            position = "à proximité de la droite SML"
            conclusion = "proche de l'équilibre"
        lignes.append(
            '<div class="ligne-lecture">'
            f'<span class="puce" style="background:{couleur}"></span>'
            f'<div class="contenu"><strong>{_html_sur(actif.libelle)}</strong> — β = '
            f"{formater_beta(actif.beta)} ; {position} : E(R) = "
            f"{formater_pourcentage(actif.rendement_attendu)} pour un requis de "
            f"{formater_pourcentage(actif.rendement_requis)}, soit α = "
            f'<span class="texte-{actif.diagnostic.value}">{formater_points(actif.alpha)}</span> '
            f"→ {conclusion}."
            '<span class="detail">Le point plein matérialise E(R) ; le cercle ouvert, de la '
            "couleur du diagnostic, marque le rendement requis au même bêta. Le segment "
            "pointillé mesure l'alpha.</span></div></div>"
        )

    return (
        '<div class="carte carte-lecture">'
        "<h4>Lecture de la SML</h4>"
        '<div class="sous-titre">Ce que montrent Rf, M, A et B sur la droite de marché.</div>'
        f'{"".join(lignes)}'
        "</div>"
    )


def html_info_sml() -> str:
    return (
        '<div class="panneau-info">'
        "<strong>Comment lire le graphique ?</strong> La droite SML donne le rendement "
        "requis par le MEDAF pour chaque niveau de bêta : Requis = Rf + β × (E(R_M) − Rf). "
        "Un titre situé au-dessus de la droite (α &gt; 0) offre un rendement attendu "
        "supérieur à son rendement requis ; en dessous (α &lt; 0), l'inverse. "
        "L'écart vertical au point de même bêta est l'alpha de Jensen."
        "</div>"
    )


# ---------------------------------------------------------------------------
# Onglet Import / Export (étape 3 : exports)
# ---------------------------------------------------------------------------


def html_carte_export(
    code: str,
    format_libelle: str,
    titre: str,
    description: str,
    points: Sequence[str],
) -> str:
    """Contenu HTML d'une carte d'export (affiché dans un conteneur Streamlit)."""
    code_propre = _html_sur(code)
    items = "".join(f"<li>{_html_sur(point)}</li>" for point in points)
    return (
        '<div class="contenu-export">'
        '<div class="export-entete">'
        f'<span class="export-badge export-badge-{code_propre.lower()}">{code_propre}</span>'
        f'<span class="export-format">{_html_sur(format_libelle)}</span>'
        "</div>"
        f"<h4>{_html_sur(titre)}</h4>"
        f"<p>{_html_sur(description)}</p>"
        f'<ul class="liste-export">{items}</ul>'
        "</div>"
    )


def html_meta_export(
    horodatage_iso: str,
    source: str,
    empreinte: str,
    version: str,
) -> str:
    """Bandeau de traçabilité affiché au-dessus des trois cartes d'export."""
    empreinte_courte = (
        f"{empreinte[:16]}…{empreinte[-8:]}" if len(empreinte) > 28 else empreinte
    )
    return (
        '<div class="bandeau-export" role="status">'
        f'{_chip("info", f"Version {version}")}'
        f'{_chip("ok", f"Exports générés le {horodatage_iso}")}'
        f'<span class="export-meta-source">Source : <strong>{_html_sur(source)}</strong></span>'
        '<div class="export-empreinte">Empreinte SHA-256 des hypothèses : '
        f'<code title="{_html_sur(empreinte)}">{_html_sur(empreinte_courte)}</code>'
        " — identique dans les trois fichiers et recalculée à chaque modification des "
        "hypothèses.</div>"
        "</div>"
    )


def html_rappel_exports(resultat: CAPMResult) -> str:
    """Rappel des chiffres partagés et de la portée des exports."""
    a, b = resultat.titre_a, resultat.titre_b
    return (
        '<div class="export-rappel">'
        "<strong>Mêmes chiffres à l'écran et dans les fichiers.</strong> Les trois exports "
        f"reprennent notamment α<sub>A</sub> = {_html_sur(formater_points(a.alpha))} "
        f"({_html_sur(a.diagnostic.libelle.lower())}) et α<sub>B</sub> = "
        f"{_html_sur(formater_points(b.alpha))} ({_html_sur(b.diagnostic.libelle.lower())}), "
        "le marché (Rf, E(R_M), prime, σ_M), les formules appliquées, les limites et la mention "
        "« outil pédagogique — pas un conseil en investissement ». Aucune conformité ni "
        "approbation de l'AMMC n'est revendiquée ; consultez "
        '<a href="https://www.ammc.ma" target="_blank" rel="noopener noreferrer">ammc.ma</a>.'
        "</div>"
    )
