"""Onglet « Import/Export » — exports Excel, Word et PDF traçables.

Les trois fichiers sont générés à partir du même ``CAPMResult`` que l'écran,
avec un horodatage et des métadonnées communs, puis mis en cache dans
``st.session_state`` pour un couple (empreinte des hypothèses, version). Toute
modification des hypothèses invalide le lot ; un calcul bloqué masque les
boutons de téléchargement.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

import streamlit as st

from app.state import ContexteSimulation
from app.ui import (
    html_carte_export,
    html_meta_export,
    html_panneau_erreurs,
    html_rappel_exports,
    html_section_titre,
)
from core import CAPMResult, VERSION_APPLICATION
from io_handlers import (
    MetadonneesExport,
    empreinte_hypotheses,
    exporter_excel,
    exporter_pdf,
    exporter_word,
    formater_horodatage,
    horodatage_maintenant,
    metadonnees_scenarios,
    nom_fichier_export,
    normaliser_horodatage,
)

CLE_CACHE_EXPORTS = "exports_capm"

MIME_XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
MIME_DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
MIME_PDF = "application/pdf"


# ---------------------------------------------------------------------------
# Génération et cache du lot d'exports (testables sans interface)
# ---------------------------------------------------------------------------


def construire_lot_exports(
    resultat: CAPMResult,
    *,
    metadonnees: MetadonneesExport | None = None,
    horodatage: datetime | None = None,
) -> dict[str, Any]:
    """Génère les trois exports avec un horodatage et des métadonnées communs."""
    if not isinstance(resultat, CAPMResult):
        raise TypeError("resultat doit être un CAPMResult.")
    date_generation = normaliser_horodatage(horodatage)
    if metadonnees is None:
        metadonnees = metadonnees_scenarios(resultat)
    if not isinstance(metadonnees, MetadonneesExport):
        raise TypeError("metadonnees doit être un MetadonneesExport ou None.")
    return {
        "version": VERSION_APPLICATION,
        "empreinte": empreinte_hypotheses(resultat),
        "horodatage": date_generation,
        "metadonnees": metadonnees,
        "excel": exporter_excel(resultat, metadonnees=metadonnees, horodatage=date_generation),
        "word": exporter_word(resultat, metadonnees=metadonnees, horodatage=date_generation),
        "pdf": exporter_pdf(resultat, metadonnees=metadonnees, horodatage=date_generation),
    }


def obtenir_lot_exports(
    resultat: CAPMResult,
    etat: Any | None = None,
    *,
    metadonnees: MetadonneesExport | None = None,
) -> dict[str, Any]:
    """Retourne le lot en cache pour ce résultat, sinon le génère une seule fois.

    Le cache est indexé par l'empreinte SHA-256 des hypothèses, la version de
    l'application et les métadonnées de source : changer Rf, un scénario, la
    provenance importée ou l'unité d'affichage régénère les trois fichiers avec
    un nouvel horodatage commun.
    """
    etat = st.session_state if etat is None else etat
    empreinte = empreinte_hypotheses(resultat)
    metadonnees_effectives = (
        metadonnees_scenarios(resultat) if metadonnees is None else metadonnees
    )
    lot = etat.get(CLE_CACHE_EXPORTS)
    if (
        isinstance(lot, dict)
        and lot.get("version") == VERSION_APPLICATION
        and lot.get("empreinte") == empreinte
        and lot.get("metadonnees") == metadonnees_effectives
    ):
        return lot
    lot = construire_lot_exports(
        resultat,
        metadonnees=metadonnees_effectives,
        horodatage=horodatage_maintenant(),
    )
    etat[CLE_CACHE_EXPORTS] = lot
    return lot


def invalider_lot_exports(etat: Any | None = None) -> None:
    """Supprime le lot en cache (utilisé lorsque le calcul est bloqué)."""
    etat = st.session_state if etat is None else etat
    etat.pop(CLE_CACHE_EXPORTS, None)


# ---------------------------------------------------------------------------
# Rendu Streamlit
# ---------------------------------------------------------------------------


def rendre_onglet_export(ctx: ContexteSimulation) -> None:
    """Affiche les trois exports disponibles pour le contexte courant."""
    st.html(
        html_section_titre(
            "Étape 3 · Diffusion",
            "Import / Export",
            "Téléchargez les mêmes résultats que ceux affichés à l'écran dans trois "
            "formats complémentaires : un classeur Excel à formules actives, un rapport "
            "Word modifiable et un rapport exécutif PDF prêt à diffuser. Les fichiers "
            "partagent le même horodatage, la même empreinte SHA-256 et les mêmes "
            "mentions que l'application.",
        )
    )

    if ctx.resultat is None:
        invalider_lot_exports()
        st.html(
            html_panneau_erreurs(
                ctx.erreurs,
                titre="Exports indisponibles — le calcul est bloqué",
            )
        )
        st.html(
            '<div class="panneau-info">Corrigez les contrôles dans l\'onglet '
            "« Scénarios A vs B » : dès que les hypothèses sont valides, les trois "
            "exports sont régénérés et les boutons de téléchargement réapparaissent.</div>"
        )
        return

    resultat = ctx.resultat
    from app.vues.analyse import metadonnees_courantes

    lot = obtenir_lot_exports(resultat, metadonnees=metadonnees_courantes(resultat))
    date_generation: datetime = lot["horodatage"]
    metadonnees: MetadonneesExport = lot["metadonnees"]

    st.html(
        html_meta_export(
            formater_horodatage(date_generation),
            metadonnees.source,
            lot["empreinte"],
            VERSION_APPLICATION,
        )
    )

    colonne_excel, colonne_word, colonne_pdf = st.columns(3, gap="medium")

    with colonne_excel:
        with st.container(border=True):
            st.html(
                html_carte_export(
                    "XLSX",
                    "Formules actives",
                    "Excel — classeur à formules actives",
                    "Quatre onglets reliés par des formules : modifiez les cellules "
                    "jaunes des hypothèses et les résultats se recalculent à l'ouverture.",
                    (
                        "Hypotheses_A_B, Resultats_CAPM, Sensibilite, Audit",
                        "Formules SUMPRODUCT, SQRT et IF opérationnelles",
                        "Grille de sensibilité Rf × prime et échelle de couleurs",
                        "Empreinte SHA-256, paramètres et limites dans l'audit",
                    ),
                )
            )
            st.download_button(
                "Télécharger Excel (.xlsx)",
                data=lot["excel"],
                file_name=nom_fichier_export("xlsx", date_generation),
                mime=MIME_XLSX,
                key="telecharger_excel",
                type="primary",
                width="stretch",
                help=(
                    "Classeur .xlsx avec formules actives. Nécessite un tableur "
                    "(Excel, LibreOffice Calc) pour le recalcul automatique."
                ),
            )

    with colonne_word:
        with st.container(border=True):
            st.html(
                html_carte_export(
                    "DOCX",
                    "Rapport modifiable",
                    "Word — rapport modifiable",
                    "Rapport pédagogique complet à personnaliser avant diffusion : textes, "
                    "tableaux et images restent modifiables, sans aucune protection.",
                    (
                        "Synthèse exécutive, hypothèses, résultats et formules",
                        "SML et barres attendu vs requis intégrées en images",
                        "Limites, mentions réglementaires et traçabilité",
                        "Aucune protection : texte, tableaux et images modifiables",
                    ),
                )
            )
            st.download_button(
                "Télécharger Word (.docx)",
                data=lot["word"],
                file_name=nom_fichier_export("docx", date_generation),
                mime=MIME_DOCX,
                key="telecharger_word",
                width="stretch",
                help=(
                    "Document .docx natif, modifiable dans Word, LibreOffice Writer "
                    "ou Google Docs."
                ),
            )

    with colonne_pdf:
        with st.container(border=True):
            st.html(
                html_carte_export(
                    "PDF",
                    "Rapport exécutif",
                    "PDF — rapport exécutif",
                    "Rapport A4 prêt à diffuser : indicateurs clés, synthèse, tableaux, "
                    "graphiques et avertissements, avec en-tête et pagination sur chaque page.",
                    (
                        "KPIs A et B, synthèse déterministe et tableaux chiffrés",
                        "Graphiques SML et attendu vs requis intégrés",
                        "Limites, mention non-conseil et ammc.ma sur chaque page",
                        "Sources, version et empreinte SHA-256 en fin de rapport",
                    ),
                )
            )
            st.download_button(
                "Télécharger PDF (.pdf)",
                data=lot["pdf"],
                file_name=nom_fichier_export("pdf", date_generation),
                mime=MIME_PDF,
                key="telecharger_pdf",
                width="stretch",
                help="Rapport exécutif A4 prêt à imprimer ou à joindre à un dossier.",
            )

    st.html(html_rappel_exports(resultat))
