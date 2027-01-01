"""Onglet « Import marchés » : CSV/Excel, concordance A/B, yfinance et instantanés.

Aucune donnée de marché n'est inventée : les fichiers sont lus tels quels, les
valeurs non numériques sont conservées pour que le moteur les signale, et
l'historique yfinance n'est utilisé que si le téléchargement réussit réellement.
La traçabilité (source, date, empreinte SHA-256 du fichier, devise,
retraitements) est enregistrée dans l'état de session pour les exports.
"""

from __future__ import annotations

import hashlib
import math
import unicodedata
from datetime import datetime
from io import BytesIO
from pathlib import Path
from typing import Any

import pandas as pd
import streamlit as st

from app.state import ContexteSimulation
from app.ui import html_panneau_erreurs, html_section_titre
from core import (
    ErreurValidationCAPM,
    MarcheScenario,
    Scenario,
    calculer_capm,
    est_nombre_fini,
    verifier_concordance_marche,
)
from io_handlers.commun import MetadonneesExport, formater_horodatage

CLE_METADONNEES_IMPORT = "metadonnees_import"
CLE_SCENARIOS_IMPORT = "scenarios_import"
REPERTOIRE_SAMPLES = Path(__file__).resolve().parents[2] / "data" / "samples"

UNITES_TAUX_IMPORT = ("pct", "dec")
UNITES_P_IMPORT = ("fraction", "pct")
LIBELLES_UNITE_TAUX_IMPORT = {
    "pct": "Taux en points de pourcentage (10 = 10 %)",
    "dec": "Taux en décimal (0,10 = 10 %)",
}
LIBELLES_UNITE_P_IMPORT = {
    "fraction": "P en fraction (0,30 = 30 %)",
    "pct": "P en points de pourcentage (30 = 30 %)",
}

MARCHES_YFINANCE = {
    "^GSPC": "S&P 500 — États-Unis (USD)",
    "^NDX": "Nasdaq 100 — États-Unis (USD)",
    "^STOXX50E": "EURO STOXX 50 — Europe (EUR)",
    "^FCHI": "CAC 40 — France (EUR)",
    "^FTSE": "FTSE 100 — Royaume-Uni (GBP)",
}

INSTANTANES_CASABLANCA: tuple[dict[str, Any], ...] = (
    {
        "fichier": "casablanca_reference_fictif.csv",
        "libelle": "Scénarios fictifs au format Casablanca (cas de référence)",
        "source": (
            "Instantané pédagogique fictif au format Bourse de Casablanca "
            "(scénarios du cas de référence, aucune donnée de marché réelle)"
        ),
        "date_extraction": None,
        "devise": "MAD (hypothèses fictives)",
        "retraitements": ("Aucun retraitement",),
        "unite_taux": "dec",
        "unite_p": "fraction",
    },
    {
        "fichier": "casablanca_tableau_A.csv",
        "libelle": "Tableau marché + A (concordance, jeu fictif)",
        "source": (
            "Instantané pédagogique fictif au format Bourse de Casablanca "
            "(tableau A, aucune donnée de marché réelle)"
        ),
        "date_extraction": None,
        "devise": "MAD (hypothèses fictives)",
        "retraitements": ("Aucun retraitement",),
        "unite_taux": "dec",
        "unite_p": "fraction",
    },
    {
        "fichier": "casablanca_tableau_B.csv",
        "libelle": "Tableau marché + B (concordance, jeu fictif)",
        "source": (
            "Instantané pédagogique fictif au format Bourse de Casablanca "
            "(tableau B, aucune donnée de marché réelle)"
        ),
        "date_extraction": None,
        "devise": "MAD (hypothèses fictives)",
        "retraitements": ("Aucun retraitement",),
        "unite_taux": "dec",
        "unite_p": "fraction",
    },
    {
        "fichier": "casablanca_modele_import.csv",
        "libelle": "Modèle vide pour un export réel (en-tête uniquement)",
        "source": "Modèle d'import vierge — aucune donnée",
        "date_extraction": None,
        "devise": None,
        "retraitements": ("Aucun retraitement",),
        "unite_taux": "dec",
        "unite_p": "fraction",
    },
)

_ALIAS_COLONNES: dict[str, tuple[str, ...]] = {
    "nom": (
        "nom", "scenario", "nomduscenario", "nomscenario", "libelle",
        "libelleduscenario", "etat", "date",
    ),
    "probabilite": ("probabilite", "p", "poids", "prob", "weight"),
    "r_marche": (
        "r_marche", "rm", "marche", "rendementmarche", "tauxmarche",
        "masi", "indice", "sp500", "stoxx50e", "cac40", "ftse",
    ),
    "r_a": ("r_a", "ra", "a", "titre_a", "actif_a", "rendement_a", "rendementa"),
    "r_b": ("r_b", "rb", "b", "titre_b", "actif_b", "rendement_b", "rendementb"),
}


# ---------------------------------------------------------------------------
# Fonctions pures (testables sans Streamlit)
# ---------------------------------------------------------------------------


def _normaliser_nom_colonne(texte: object) -> str:
    brut = unicodedata.normalize("NFKD", str(texte))
    sans_accents = "".join(caractere for caractere in brut if not unicodedata.combining(caractere))
    return "".join(caractere for caractere in sans_accents.lower() if caractere.isalnum())


def detecter_colonnes(df: pd.DataFrame) -> dict[str, str | None]:
    """Détecte les colonnes utiles par alias de noms, sans deviner de valeurs."""
    index: dict[str, str] = {}
    for colonne in df.columns:
        nom = _normaliser_nom_colonne(colonne)
        index.setdefault(nom, str(colonne))
        # Les en-têtes « R_M (%) » se normalisent en « rmpct » : on indexe
        # également la racine sans le suffixe d'unité.
        if nom.endswith("pct"):
            index.setdefault(nom[:-3], str(colonne))
    resultat: dict[str, str | None] = {}
    for cle, alias in _ALIAS_COLONNES.items():
        trouvee: str | None = None
        for element in alias:
            normalise = _normaliser_nom_colonne(element)
            if normalise in index:
                trouvee = index[normalise]
                break
        resultat[cle] = trouvee
    return resultat


def _convertir_nombre(valeur: Any, diviseur: float) -> Any:
    """Convertit une cellule en nombre fini ; conserve les valeurs non numériques."""
    if valeur is None or isinstance(valeur, bool):
        return valeur
    if isinstance(valeur, str):
        propre = valeur.strip().replace("\xa0", "").replace(" ", "")
        if not propre:
            return None
        if propre.endswith("%"):
            propre = propre[:-1]
            diviseur = 100.0
        propre = propre.replace(",", ".")
        try:
            nombre = float(propre)
        except ValueError:
            return valeur
    elif est_nombre_fini(valeur):
        nombre = float(valeur)
    else:
        return valeur
    if not math.isfinite(nombre):
        return valeur
    return nombre / diviseur


def convertir_serie(serie: pd.Series, unite: str) -> list[Any]:
    """Convertit une colonne de taux ou de probabilités selon l'unité choisie."""
    if unite not in ("pct", "dec", "fraction"):
        raise ValueError(f"Unité inconnue : {unite!r}.")
    diviseur = 100.0 if unite == "pct" else 1.0
    return [_convertir_nombre(valeur, diviseur) for valeur in serie.tolist()]


def lire_tableau_import(octets: bytes, nom_fichier: str) -> pd.DataFrame:
    """Lit un fichier CSV ou Excel (xlsx/xls) fourni par l'utilisateur."""
    if not isinstance(octets, (bytes, bytearray)) or not octets:
        raise ErreurValidationCAPM("Le fichier importé est vide.")
    extension = Path(nom_fichier).suffix.lower()
    flux = BytesIO(bytes(octets))
    try:
        if extension == ".csv":
            df = pd.read_csv(flux, sep=None, engine="python")
        elif extension in (".xlsx", ".xls"):
            df = pd.read_excel(flux)
        else:
            raise ErreurValidationCAPM(
                f"Format non pris en charge : « {extension or 'sans extension'} » "
                "(attendu : .csv, .xlsx ou .xls)."
            )
    except ErreurValidationCAPM:
        raise
    except Exception as exc:  # lecture défaillante : message explicite, aucune donnée inventée
        raise ErreurValidationCAPM(
            f"Impossible de lire « {nom_fichier} » : {exc}. "
            "Vérifiez le format et le contenu du fichier."
        ) from exc
    df.columns = [str(colonne).strip() for colonne in df.columns]
    if df.empty:
        raise ErreurValidationCAPM(f"Le fichier « {nom_fichier} » ne contient aucune ligne.")
    return df


def empreinte_octets(octets: bytes) -> str:
    """Empreinte SHA-256 d'un fichier importé, pour l'audit des exports."""
    return hashlib.sha256(bytes(octets)).hexdigest()


def construire_scenarios(
    df: pd.DataFrame,
    mapping: dict[str, str | None],
    unite_taux: str,
    unite_p: str,
    *,
    cle_rendement: str = "r_a",
    cle_rendement_secondaire: str = "r_b",
) -> tuple[Scenario, ...]:
    """Construit les scénarios en décimal à partir d'un tableau et de son mapping.

    Les colonnes absentes produisent ``None`` afin que le moteur signale une
    valeur manquante ; aucune valeur par défaut n'est substituée.
    """
    colonnes = list(df.columns)
    for cle in ("nom", "probabilite", "r_marche", cle_rendement, cle_rendement_secondaire):
        mapping_valeur = mapping.get(cle)
        if mapping_valeur is not None and mapping_valeur not in colonnes:
            raise ErreurValidationCAPM(
                f"Colonne « {mapping_valeur} » introuvable dans le fichier importé."
            )

    colonne_nom = mapping.get("nom")
    noms = (
        ["" if pd.isna(v) else str(v).strip() for v in df[colonne_nom].tolist()]
        if colonne_nom is not None
        else [f"Scénario {rang}" for rang in range(1, len(df) + 1)]
    )
    probabilites = (
        convertir_serie(df[mapping["probabilite"]], unite_p)
        if mapping.get("probabilite") is not None
        else [None] * len(df)
    )
    r_marche = (
        convertir_serie(df[mapping["r_marche"]], unite_taux)
        if mapping.get("r_marche") is not None
        else [None] * len(df)
    )
    r_a = (
        convertir_serie(df[mapping[cle_rendement]], unite_taux)
        if mapping.get(cle_rendement) is not None
        else [None] * len(df)
    )
    r_b = (
        convertir_serie(df[mapping[cle_rendement_secondaire]], unite_taux)
        if mapping.get(cle_rendement_secondaire) is not None
        else [None] * len(df)
    )
    return tuple(
        Scenario(nom=nom, probabilite=p, r_marche=rm, r_a=ra, r_b=rb)
        for nom, p, rm, ra, rb in zip(noms, probabilites, r_marche, r_a, r_b)
    )


def lire_marche_separe(
    df: pd.DataFrame,
    mapping: dict[str, str | None],
    unite_taux: str,
    unite_p: str,
    *,
    cle_rendement: str,
) -> tuple[tuple[MarcheScenario, ...], list[Any]]:
    """Extrait (P, R_M, nom) et la colonne d'un titre d'un tableau séparé."""
    colonne_nom = mapping.get("nom")
    noms = (
        ["" if pd.isna(v) else str(v).strip() for v in df[colonne_nom].tolist()]
        if colonne_nom is not None
        else [f"Scénario {rang}" for rang in range(1, len(df) + 1)]
    )
    probabilites = (
        convertir_serie(df[mapping["probabilite"]], unite_p)
        if mapping.get("probabilite") is not None
        else [None] * len(df)
    )
    r_marche = (
        convertir_serie(df[mapping["r_marche"]], unite_taux)
        if mapping.get("r_marche") is not None
        else [None] * len(df)
    )
    marche = tuple(
        MarcheScenario(nom=nom, probabilite=p, r_marche=rm)
        for nom, p, rm in zip(noms, probabilites, r_marche)
    )
    rendements = (
        convertir_serie(df[mapping[cle_rendement]], unite_taux)
        if mapping.get(cle_rendement) is not None
        else [None] * len(df)
    )
    return marche, rendements


def fusionner_tableaux_concordants(
    df_a: pd.DataFrame,
    df_b: pd.DataFrame,
    mapping_a: dict[str, str | None],
    mapping_b: dict[str, str | None],
    unite_taux: str,
    unite_p: str,
) -> tuple[Scenario, ...]:
    """Vérifie la concordance du marché entre deux tableaux puis les fusionne."""
    marche_a, r_a = lire_marche_separe(
        df_a, mapping_a, unite_taux, unite_p, cle_rendement="r_a"
    )
    marche_b, r_b = lire_marche_separe(
        df_b, mapping_b, unite_taux, unite_p, cle_rendement="r_b"
    )
    verifier_concordance_marche(marche_a, marche_b)
    return tuple(
        Scenario(
            nom=ligne.nom,
            probabilite=ligne.probabilite,
            r_marche=ligne.r_marche,
            r_a=ra,
            r_b=rb,
        )
        for ligne, ra, rb in zip(marche_a, r_a, r_b)
    )


def charger_historique_yfinance(
    marche: str,
    titre_a: str,
    titre_b: str,
    periode: str,
    *,
    rf: float | None = None,
) -> tuple[tuple[Scenario, ...], MetadonneesExport]:
    """Télécharge des cours réels via yfinance et construit une simulation historique.

    Les rendements simples sont calculés sur les prix de clôture ajustés aux
    dates communes ; les probabilités égales (1/N) sont une convention de
    simulation historique explicitement documentée, pas des probabilités
    estimées. Aucune donnée de repli n'est inventée en cas d'échec du flux.
    """
    tickers = [marche.strip().upper(), titre_a.strip().upper(), titre_b.strip().upper()]
    if any(not ticker for ticker in tickers):
        raise ErreurValidationCAPM(
            "Historique yfinance : renseignez les trois symboles (marché, titre A, titre B)."
        )
    if len(set(tickers)) != 3:
        raise ErreurValidationCAPM(
            "Historique yfinance : les trois symboles doivent être distincts."
        )
    try:
        import yfinance as yf  # import différé pour ne pas ralentir le démarrage

        brut = yf.download(
            tickers,
            period=periode,
            auto_adjust=True,
            progress=False,
            threads=False,
        )
    except Exception as exc:
        raise ErreurValidationCAPM(
            f"Téléchargement yfinance impossible : {exc}. "
            "Aucune donnée de repli n'est générée ; vérifiez la connexion et les symboles."
        ) from exc
    if brut is None or brut.empty:
        raise ErreurValidationCAPM(
            "yfinance n'a retourné aucune donnée pour ces symboles et cette période. "
            "Aucune donnée de repli n'est générée."
        )

    try:
        if isinstance(brut.columns, pd.MultiIndex):
            niveau_prix = (
                "Close" if "Close" in brut.columns.get_level_values(0) else "Adj Close"
            )
            fermeture = brut[niveau_prix]
        else:
            fermeture = brut[["Close"]]
        fermeture = fermeture[tickers].dropna().sort_index()
    except (KeyError, TypeError) as exc:
        raise ErreurValidationCAPM(
            f"Colonnes de cours inattendues dans la réponse yfinance : {exc}."
        ) from exc

    if len(fermeture) < 3:
        raise ErreurValidationCAPM(
            f"Historique insuffisant : {len(fermeture)} dates communes "
            "(au moins 3 cours sont nécessaires pour obtenir 2 rendements)."
        )
    rendements = fermeture.pct_change(fill_method=None).dropna()
    if len(rendements) < 2:
        raise ErreurValidationCAPM("Historique insuffisant pour calculer des rendements.")
    poids = 1.0 / len(rendements)
    scenarios = tuple(
        Scenario(
            nom=str(date.strftime("%Y-%m-%d")),
            probabilite=poids,
            r_marche=float(ligne[marche]),
            r_a=float(ligne[titre_a]),
            r_b=float(ligne[titre_b]),
        )
        for date, ligne in rendements.iterrows()
    )
    if rf is not None:
        try:
            calculer_capm(scenarios, rf)
        except ErreurValidationCAPM as exc:
            raise ErreurValidationCAPM(
                "L'historique téléchargé ne permet pas le calcul MEDAF : "
                + " ".join(exc.messages)
            ) from exc
    date_extraction = formater_horodatage(datetime.now().astimezone())
    metadonnees = MetadonneesExport(
        source=(
            f"yfinance — {marche}, {titre_a}, {titre_b} "
            f"(période {periode}, {len(scenarios)} rendements simples, P = 1/N)"
        ),
        date_extraction=date_extraction,
        devise="Devise native des symboles yfinance (aucune conversion de change)",
        retraitements=(
            "Prix de clôture ajustés, dates communes aux trois séries",
            "Rendements simples (P_t / P_{t−1} − 1)",
            "Probabilités égales 1/N (convention de simulation historique)",
        ),
    )
    return scenarios, metadonnees


def lister_instantanes() -> tuple[dict[str, Any], ...]:
    """Retourne les instantanés Casablanca effectivement présents dans data/samples/."""
    return tuple(
        instantane
        for instantane in INSTANTANES_CASABLANCA
        if (REPERTOIRE_SAMPLES / instantane["fichier"]).is_file()
    )


def charger_instantane(instantane: dict[str, Any]) -> tuple[tuple[Scenario, ...], MetadonneesExport]:
    """Lit un instantané Casablanca et retourne scénarios et métadonnées."""
    chemin = REPERTOIRE_SAMPLES / instantane["fichier"]
    if not chemin.is_file():
        raise ErreurValidationCAPM(f"Instantané introuvable : « {instantane['fichier']} ».")
    octets = chemin.read_bytes()
    df = lire_tableau_import(octets, chemin.name)
    mapping = detecter_colonnes(df)
    scenarios = construire_scenarios(
        df, mapping, instantane["unite_taux"], instantane["unite_p"]
    )
    metadonnees = MetadonneesExport(
        source=instantane["source"],
        date_extraction=instantane["date_extraction"],
        empreinte_fichier=empreinte_octets(octets),
        devise=instantane["devise"],
        retraitements=instantane["retraitements"],
    )
    return scenarios, metadonnees


# ---------------------------------------------------------------------------
# Application à l'état de session
# ---------------------------------------------------------------------------


def appliquer_import(
    scenarios: tuple[Scenario, ...],
    metadonnees: MetadonneesExport,
    message: str,
    *,
    rf: Any | None = None,
) -> None:
    """Charge un jeu de scénarios dans le simulateur et trace sa provenance."""
    st.session_state["scenarios"] = scenarios
    st.session_state[CLE_METADONNEES_IMPORT] = metadonnees
    st.session_state[CLE_SCENARIOS_IMPORT] = scenarios
    if rf is not None:
        st.session_state["rf"] = rf
    st.session_state["revision"] = int(st.session_state["revision"]) + 1
    st.session_state["flash"] = ("success", message)


def _erreur_import(exc: ErreurValidationCAPM | Exception, titre: str) -> None:
    messages = exc.messages if isinstance(exc, ErreurValidationCAPM) else (str(exc),)
    st.html(html_panneau_erreurs(messages, titre=titre))


def _options_colonnes(df: pd.DataFrame) -> list[str]:
    return ["— absente —"] + [
        str(colonne) for colonne in df.columns if str(colonne).strip()
    ]


def _selecteur_colonne(
    df: pd.DataFrame,
    cle: str,
    libelle: str,
    defaut: str | None,
    cle_widget: str,
    aide: str,
) -> str | None:
    options = _options_colonnes(df)
    index = options.index(defaut) if defaut in options else 0
    choix = st.selectbox(libelle, options=options, index=index, key=cle_widget, help=aide)
    return None if choix.startswith("—") else choix


# ---------------------------------------------------------------------------
# Rendu Streamlit
# ---------------------------------------------------------------------------


def rendre_onglet_import(ctx: ContexteSimulation) -> None:
    """Affiche les quatre sources d'import et applique les scénarios choisis."""
    st.html(
        html_section_titre(
            "Étape 1bis · Données",
            "Import marchés",
            "Importez vos propres scénarios CSV/Excel, vérifiez la concordance de deux "
            "tableaux séparés, chargez un historique réel via yfinance (US / Europe) "
            "ou essayez un instantané pédagogique au format Casablanca. Aucun scraping, "
            "aucune donnée inventée, aucune renormalisation silencieuse.",
        )
    )

    # --- 1. Fichier CSV / Excel ------------------------------------------------
    with st.expander("1. Fichier CSV ou Excel (marché + titre A + titre B)", expanded=True):
        fichier = st.file_uploader(
            "Fichier de scénarios (.csv, .xlsx, .xls)",
            type=["csv", "xlsx", "xls"],
            key="imp_fichier",
            help=(
                "Colonnes attendues : nom, probabilite (fraction 0–1), "
                "r_marche, r_a, r_b. Les libellés usuels sont détectés automatiquement."
            ),
        )
        col_u1, col_u2 = st.columns(2)
        with col_u1:
            unite_taux = st.selectbox(
                "Unité des taux du fichier",
                options=list(UNITES_TAUX_IMPORT),
                format_func=lambda code: LIBELLES_UNITE_TAUX_IMPORT[code],
                key="imp_unite_taux",
            )
        with col_u2:
            unite_p = st.selectbox(
                "Unité des probabilités du fichier",
                options=list(UNITES_P_IMPORT),
                format_func=lambda code: LIBELLES_UNITE_P_IMPORT[code],
                key="imp_unite_p",
            )

        df_import: pd.DataFrame | None = None
        mapping: dict[str, str | None] = {}
        if fichier is not None:
            try:
                df_import = lire_tableau_import(fichier.getvalue(), fichier.name)
                mapping = detecter_colonnes(df_import)
                st.caption(
                    f"Fichier « {fichier.name} » : {len(df_import)} ligne(s), "
                    f"{len(df_import.columns)} colonne(s) — empreinte SHA-256 "
                    f"`{empreinte_octets(fichier.getvalue())[:16]}…`."
                )
                st.dataframe(df_import.head(12), hide_index=True, width="stretch")
            except ErreurValidationCAPM as exc:
                _erreur_import(exc, "Lecture du fichier impossible")

        if df_import is not None:
            m1, m2, m3 = st.columns(3)
            with m1:
                mapping["nom"] = _selecteur_colonne(
                    df_import, "nom", "Colonne « nom »", mapping["nom"],
                    "imp_col_nom", "Libellé facultatif du scénario.",
                )
                mapping["probabilite"] = _selecteur_colonne(
                    df_import, "probabilite", "Colonne « P »", mapping["probabilite"],
                    "imp_col_p", "Probabilité, dans [0, 1] après conversion.",
                )
            with m2:
                mapping["r_marche"] = _selecteur_colonne(
                    df_import, "r_marche", "Colonne « R_M »", mapping["r_marche"],
                    "imp_col_marche", "Rendement du marché, commun à A et B.",
                )
            with m3:
                mapping["r_a"] = _selecteur_colonne(
                    df_import, "r_a", "Colonne « R_A »", mapping["r_a"],
                    "imp_col_a", "Rendement du titre A.",
                )
                mapping["r_b"] = _selecteur_colonne(
                    df_import, "r_b", "Colonne « R_B »", mapping["r_b"],
                    "imp_col_b", "Rendement du titre B.",
                )
            st.session_state["imp_octets"] = fichier.getvalue()
            st.session_state["imp_nom"] = fichier.name
            st.session_state["imp_mapping"] = mapping

        st.button(
            "Appliquer les scénarios importés",
            key="imp_appliquer",
            disabled=df_import is None,
            type="primary",
            width="stretch",
            on_click=_callback_appliquer_fichier,
            help="Valide les scénarios avec le moteur MEDAF avant de les charger.",
        )

    # --- 2. Concordance de deux tableaux séparés -------------------------------
    with st.expander("2. Concordance de deux tableaux séparés (A et B)"):
        st.caption(
            "Lorsque A et B proviennent de deux fichiers distincts, le marché "
            "(nom, P, R_M) doit être rigoureusement identique : aucune fusion silencieuse."
        )
        fichier_a = st.file_uploader(
            "Tableau A (nom, P, R_M, R_A)",
            type=["csv", "xlsx", "xls"],
            key="conc_fichier_a",
        )
        fichier_b = st.file_uploader(
            "Tableau B (nom, P, R_M, R_B)",
            type=["csv", "xlsx", "xls"],
            key="conc_fichier_b",
        )
        if fichier_a is not None and fichier_b is not None:
            try:
                df_a = lire_tableau_import(fichier_a.getvalue(), fichier_a.name)
                df_b = lire_tableau_import(fichier_b.getvalue(), fichier_b.name)
                map_a = detecter_colonnes(df_a)
                map_b = detecter_colonnes(df_b)
                st.session_state["conc_df_a"] = df_a
                st.session_state["conc_df_b"] = df_b
                st.session_state["conc_map_a"] = map_a
                st.session_state["conc_map_b"] = map_b
                st.session_state["conc_noms"] = (fichier_a.name, fichier_b.name)
                st.caption(
                    f"Tableau A : {len(df_a)} ligne(s) · Tableau B : {len(df_b)} ligne(s). "
                    "Colonnes détectées : "
                    + ", ".join(f"{k}={v or 'absente'}" for k, v in map_a.items())
                )
            except ErreurValidationCAPM as exc:
                _erreur_import(exc, "Lecture des tableaux impossible")
        st.button(
            "Vérifier la concordance A/B",
            key="conc_verifier",
            disabled=fichier_a is None or fichier_b is None,
            width="stretch",
            on_click=_callback_concordance,
            help="Contrôle nom, P et R_M sur chaque scénario puis charge si concordant.",
        )

    # --- 3. Historique yfinance (US / Europe) ----------------------------------
    with st.expander("3. Historique réel via yfinance (univers US / Europe)"):
        st.caption(
            "Téléchargement de cours réels (Yahoo Finance) : marchés US et Europe "
            "uniquement. La Bourse de Casablanca n'est pas couverte par ce flux. "
            "Les probabilités égales 1/N sont une convention de simulation "
            "historique, pas une estimation statistique."
        )
        y_col1, y_col2 = st.columns(2)
        with y_col1:
            marche = st.selectbox(
                "Indice de marché",
                options=list(MARCHES_YFINANCE),
                format_func=lambda code: MARCHES_YFINANCE[code],
                key="yf_marche",
            )
            periode = st.selectbox(
                "Période",
                options=("1y", "2y", "5y"),
                key="yf_periode",
            )
        with y_col2:
            titre_a = st.text_input("Symbole du titre A", value="AAPL", key="yf_a")
            titre_b = st.text_input("Symbole du titre B", value="MSFT", key="yf_b")
        st.session_state["yf_parametres"] = (marche, titre_a, titre_b, periode)
        st.button(
            "Charger l'historique yfinance",
            key="yf_charger",
            width="stretch",
            on_click=_callback_yfinance,
            help="Télécharge les cours, calcule les rendements simples et charge les scénarios.",
        )

    # --- 4. Instantanés Casablanca ---------------------------------------------
    with st.expander("4. Instantanés Casablanca (data/samples/)"):
        instantanes = lister_instantanes()
        st.caption(
            "Fichiers d'exemple au format Bourse de Casablanca. Les jeux fournis "
            "sont explicitement fictifs (cas de référence) ou vides : aucune donnée "
            "de marché réelle n'est inventée ni scrapée."
        )
        choix = st.selectbox(
            "Instantané à charger",
            options=[item["fichier"] for item in instantanes],
            format_func=lambda nom: next(
                item["libelle"] for item in instantanes if item["fichier"] == nom
            ),
            key="snap_choix",
        )
        st.button(
            "Appliquer l'instantané Casablanca",
            key="snap_appliquer",
            disabled=not instantanes,
            width="stretch",
            on_click=_callback_instantane,
        )


# ---------------------------------------------------------------------------
# Callbacks (exécutés avant le rerun complet de l'application)
# ---------------------------------------------------------------------------


def _callback_appliquer_fichier() -> None:
    etat = st.session_state
    try:
        octets = etat["imp_octets"]
        df = lire_tableau_import(octets, etat["imp_nom"])
        scenarios = construire_scenarios(
            df,
            etat["imp_mapping"],
            etat["imp_unite_taux"],
            etat["imp_unite_p"],
        )
        calculer_capm(scenarios, etat["rf"])
        metadonnees = MetadonneesExport(
            source=f"Fichier importé « {etat['imp_nom']} » (scénarios utilisateur)",
            date_extraction=formater_horodatage(datetime.now().astimezone()),
            empreinte_fichier=empreinte_octets(octets),
            retraitements=(
                f"Conversion des taux depuis « {etat['imp_unite_taux']} » vers le décimal",
                f"Conversion des P depuis « {etat['imp_unite_p']} » vers la fraction",
                "Aucune renormalisation automatique",
            ),
        )
        appliquer_import(
            scenarios,
            metadonnees,
            f"{len(scenarios)} scénario(s) chargés depuis « {etat['imp_nom']} ».",
        )
    except (KeyError, ErreurValidationCAPM) as exc:
        etat["flash"] = (
            "error",
            "Import impossible : " + " ".join(
                exc.messages if isinstance(exc, ErreurValidationCAPM) else (str(exc),)
            ),
            "Import impossible",
        )


def _callback_concordance() -> None:
    etat = st.session_state
    try:
        scenarios = fusionner_tableaux_concordants(
            etat["conc_df_a"],
            etat["conc_df_b"],
            etat["conc_map_a"],
            etat["conc_map_b"],
            etat["imp_unite_taux"],
            etat["imp_unite_p"],
        )
        calculer_capm(scenarios, etat["rf"])
        nom_a, nom_b = etat["conc_noms"]
        metadonnees = MetadonneesExport(
            source=f"Tableaux concordants « {nom_a} » + « {nom_b} »",
            date_extraction=formater_horodatage(datetime.now().astimezone()),
            empreinte_fichier=empreinte_octets(
                etat["conc_df_a"].to_csv(index=False).encode("utf-8")
                + etat["conc_df_b"].to_csv(index=False).encode("utf-8")
            ),
            retraitements=(
                "Concordance vérifiée sur nom, P et R_M",
                "Fusion des colonnes R_A et R_B sur un marché commun",
                "Aucune renormalisation automatique",
            ),
        )
        appliquer_import(
            scenarios,
            metadonnees,
            f"Concordance validée : {len(scenarios)} scénario(s) fusionnés.",
        )
    except (KeyError, ErreurValidationCAPM) as exc:
        etat["flash"] = (
            "error",
            "Concordance refusée : " + " ".join(
                exc.messages if isinstance(exc, ErreurValidationCAPM) else (str(exc),)
            ),
            "Concordance refusée",
        )


def _callback_yfinance() -> None:
    etat = st.session_state
    try:
        marche, titre_a, titre_b, periode = etat["yf_parametres"]
        scenarios, metadonnees = charger_historique_yfinance(
            marche, titre_a, titre_b, periode, rf=etat["rf"]
        )
        appliquer_import(
            scenarios,
            metadonnees,
            f"Historique yfinance chargé : {len(scenarios)} rendements "
            f"({marche}, {titre_a}, {titre_b}, période {periode}).",
        )
    except (KeyError, ErreurValidationCAPM) as exc:
        etat["flash"] = (
            "error",
            "Historique non chargé : " + " ".join(
                exc.messages if isinstance(exc, ErreurValidationCAPM) else (str(exc),)
            ),
            "Historique yfinance indisponible",
        )


def _callback_instantane() -> None:
    etat = st.session_state
    try:
        instantane = next(
            item for item in lister_instantanes() if item["fichier"] == etat["snap_choix"]
        )
        scenarios, metadonnees = charger_instantane(instantane)
        appliquer_import(
            scenarios,
            metadonnees,
            f"Instantané « {instantane['fichier']} » chargé ({len(scenarios)} scénario(s)).",
        )
    except (KeyError, StopIteration, ErreurValidationCAPM) as exc:
        etat["flash"] = (
            "error",
            "Instantané non chargé : " + " ".join(
                exc.messages if isinstance(exc, ErreurValidationCAPM) else (str(exc),)
            ),
            "Instantané non chargé",
        )
