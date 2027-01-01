"""Exports et (à venir) imports de l'application MEDAF/CAPM.

API publique d'export (étape 3) :

* :func:`exporter_excel` — classeur ``.xlsx`` à formules actives ;
* :func:`exporter_word` — rapport ``.docx`` modifiable ;
* :func:`exporter_pdf` — rapport exécutif PDF.

Les fonctions sont pures (entrées : ``CAPMResult``, métadonnées, horodatage ;
sortie : ``bytes``) et ne dépendent pas de Streamlit.
"""

from .commun import (
    MENTION_AMMC,
    MENTION_NON_CONSEIL,
    MENTION_REGLEMENTAIRE,
    SOURCE_CAS_REFERENCE,
    SOURCE_SCENARIOS_MANNUELS,
    MetadonneesExport,
    empreinte_hypotheses,
    formater_horodatage,
    formules_reference,
    horodatage_maintenant,
    lignes_source,
    limites_et_avertissements,
    metadonnees_scenarios,
    nom_fichier_export,
    normaliser_horodatage,
    paragraphes_synthese,
)
from .excel import exporter_excel
from .pdf import exporter_pdf
from .word import exporter_word

__all__ = [
    "MENTION_AMMC",
    "MENTION_NON_CONSEIL",
    "MENTION_REGLEMENTAIRE",
    "MetadonneesExport",
    "SOURCE_CAS_REFERENCE",
    "SOURCE_SCENARIOS_MANNUELS",
    "empreinte_hypotheses",
    "exporter_excel",
    "exporter_pdf",
    "exporter_word",
    "formater_horodatage",
    "formules_reference",
    "horodatage_maintenant",
    "lignes_source",
    "limites_et_avertissements",
    "metadonnees_scenarios",
    "nom_fichier_export",
    "normaliser_horodatage",
    "paragraphes_synthese",
]
