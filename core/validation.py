"""Contrôles de validité des entrées du moteur MEDAF.

Toutes les erreurs destinées à l'utilisateur sont levées sous la forme d'une
``ErreurValidationCAPM`` dont l'attribut ``messages`` contient une liste de
messages explicites en français (un par problème détecté).
"""

from __future__ import annotations

import math
from dataclasses import replace
from numbers import Real
from typing import Any, Sequence

from .models import EtatProbabilites, MarcheScenario, Scenario

#: Tolérance sur la somme des probabilités : |ΣP - 1| <= 0,001.
TOLERANCE_SOMME_P = 1e-3

#: Tolérance numérique pour considérer la variance du marché comme nulle.
#: Exprimée en décimal² : 1e-12 correspond à 1e-8 %%², soit un écart-type
#: de marché de 1e-6 (0,0001 %). En dessous, le bêta n'est pas calculable.
TOLERANCE_VARIANCE_MARCHE = 1e-12

#: Marge de comparaison pour les bornes (somme des P, seuils, concordance).
TOLERANCE_NUMERIQUE = 1e-12

#: Tolérance de concordance entre deux tableaux importés séparément (P et R_M).
TOLERANCE_CONCORDANCE_MARCHE = 1e-9

_LIBELLES_CHAMPS = (
    ("probabilite", "P"),
    ("r_marche", "R_M"),
    ("r_a", "R_A"),
    ("r_b", "R_B"),
)


class ErreurValidationCAPM(ValueError):
    """Erreur de validation des données, avec un ou plusieurs messages."""

    def __init__(self, messages: str | Sequence[str]) -> None:
        if isinstance(messages, str):
            messages = [messages]
        self.messages: tuple[str, ...] = tuple(str(m) for m in messages)
        if not self.messages:
            raise ValueError("ErreurValidationCAPM exige au moins un message.")
        super().__init__(" ".join(self.messages))


def est_nombre_fini(valeur: Any) -> bool:
    """Vrai si ``valeur`` est un nombre réel fini (booléens exclus)."""
    return (
        isinstance(valeur, Real)
        and not isinstance(valeur, bool)
        and math.isfinite(float(valeur))
    )


def _etat_valeur(valeur: Any) -> str:
    """Classe une valeur : manquante, non numérique, non finie ou valide."""
    if valeur is None:
        return "manquant"
    if isinstance(valeur, str):
        return "manquant" if valeur.strip() == "" else "non_numerique"
    if isinstance(valeur, bool):
        return "non_numerique"
    if not isinstance(valeur, Real):
        # pd.NA / pd.NaT ne sont pas des Real et ne doivent pas être confondus
        # avec des chaînes : on les reconnaît par leur type sans importer pandas.
        if type(valeur).__name__ in {"NAType", "NaTType"}:
            return "manquant"
        return "non_numerique"
    try:
        valeur_float = float(valeur)
    except (TypeError, ValueError, OverflowError):
        return "non_numerique"
    if math.isnan(valeur_float):
        return "manquant"
    if not math.isfinite(valeur_float):
        return "non_fini"
    return "valide"


def _decrire(valeur: Any) -> str:
    """Représentation lisible et non ambiguë d'une valeur refusée."""
    if isinstance(valeur, str):
        return f"« {valeur} »"
    return f"« {valeur!r} »"


def _message_valeur_invalide(contexte: str, libelle: str, valeur: Any, etat: str) -> str:
    if etat == "manquant":
        return f"{contexte} : la valeur {libelle} est manquante."
    if etat == "non_fini":
        return (
            f"{contexte} : {libelle} doit être un nombre fini "
            f"(valeur reçue : {_decrire(valeur)})."
        )
    return (
        f"{contexte} : {libelle} doit être un nombre "
        f"(valeur reçue : {_decrire(valeur)})."
    )


def etiquette_scenario(rang: int, nom: Any) -> str:
    """Construit un libellé de scénario du type « Scénario 2 « Central » »."""
    nom_texte = "" if nom is None else str(nom).strip()
    if nom_texte:
        return f"Scénario {rang} « {nom_texte} »"
    return f"Scénario {rang}"


def valider_scenarios(
    scenarios: Sequence[Scenario],
    rf: Any,
    *,
    tolerance_somme_p: float = TOLERANCE_SOMME_P,
) -> None:
    """Valide les scénarios et le taux sans risque.

    Lève ``ErreurValidationCAPM`` en listant tous les problèmes détectés :
    valeur manquante ou non numérique, 0 <= P <= 1, |ΣP - 1| <= tolérance.
    La variance du marché n'est pas contrôlée ici mais dans ``calculer_capm``.
    """
    problemes: list[str] = []

    if not isinstance(tolerance_somme_p, Real) or isinstance(tolerance_somme_p, bool):
        raise TypeError("tolerance_somme_p doit être un nombre.")
    if not math.isfinite(float(tolerance_somme_p)) or tolerance_somme_p < 0:
        raise ValueError("tolerance_somme_p doit être un nombre fini positif ou nul.")

    liste = list(scenarios)
    if not liste:
        problemes.append("Aucun scénario renseigné : au moins un scénario est requis.")

    etat_rf = _etat_valeur(rf)
    if etat_rf != "valide":
        problemes.append(
            _message_valeur_invalide("Taux sans risque Rf", "Rf", rf, etat_rf)
        )

    probabilites: list[float] = []
    toutes_p_valides = True

    for rang, scenario in enumerate(liste, start=1):
        contexte = etiquette_scenario(rang, getattr(scenario, "nom", None))
        for attribut, libelle in _LIBELLES_CHAMPS:
            valeur = getattr(scenario, attribut)
            etat = _etat_valeur(valeur)
            if etat != "valide":
                problemes.append(
                    _message_valeur_invalide(contexte, libelle, valeur, etat)
                )
                if attribut == "probabilite":
                    toutes_p_valides = False
                continue
            if attribut == "probabilite":
                p = float(valeur)
                if p < 0.0 or p > 1.0:
                    problemes.append(
                        f"{contexte} : la probabilité P doit être comprise entre 0 et 1 "
                        f"(valeur reçue : {p!r})."
                    )
                    toutes_p_valides = False
                else:
                    probabilites.append(p)

    if liste and toutes_p_valides:
        somme = math.fsum(probabilites)
        ecart = somme - 1.0
        if abs(ecart) > float(tolerance_somme_p) + TOLERANCE_NUMERIQUE:
            problemes.append(
                f"La somme des probabilités vaut {somme:.6f} : elle doit être égale à 1 "
                f"à ± {float(tolerance_somme_p):g} près (écart : {ecart:+.6f}). "
                "Corrigez les pondérations ou utilisez la normalisation."
            )

    if problemes:
        raise ErreurValidationCAPM(problemes)


def _controler_probabilites(
    probabilites: Sequence[Any],
    contextes: Sequence[str],
) -> tuple[float, ...]:
    """Contrôle une liste de probabilités à normaliser et retourne leurs flottants."""
    liste = list(probabilites)
    if not liste:
        raise ErreurValidationCAPM("Aucune probabilité à normaliser.")

    problemes: list[str] = []
    valeurs: list[float] = []
    for contexte, valeur in zip(contextes, liste):
        etat = _etat_valeur(valeur)
        if etat != "valide":
            problemes.append(_message_valeur_invalide(contexte, "P", valeur, etat))
            continue
        p = float(valeur)
        if p < 0.0 or p > 1.0:
            problemes.append(
                f"{contexte} : la probabilité P doit être comprise entre 0 et 1 "
                f"(valeur reçue : {p!r})."
            )
            continue
        valeurs.append(p)

    if not problemes:
        somme = math.fsum(valeurs)
        if somme <= 0.0:
            problemes.append(
                "La somme des probabilités est nulle : la normalisation est impossible "
                "(au moins une probabilité strictement positive est requise)."
            )

    if problemes:
        raise ErreurValidationCAPM(problemes)
    return tuple(valeurs)


def normaliser_probabilites(probabilites: Sequence[Any]) -> tuple[float, ...]:
    """Normalise des probabilités pour que leur somme vaille 1.

    Chaque probabilité doit être un nombre fini dans [0, 1] et la somme doit
    être strictement positive. Les poids sont divisés par leur somme ; aucune
    autre transformation n'est appliquée.
    """
    liste = list(probabilites)
    contextes = [f"Probabilité {rang}" for rang in range(1, len(liste) + 1)]
    valeurs = _controler_probabilites(liste, contextes)
    somme = math.fsum(valeurs)
    return tuple(p / somme for p in valeurs)


def normaliser_scenarios(scenarios: Sequence[Scenario]) -> tuple[Scenario, ...]:
    """Retourne de nouveaux scénarios dont les probabilités sont normalisées.

    Les autres champs (nom, R_M, R_A, R_B) sont conservés à l'identique.
    Les probabilités doivent être des nombres finis dans [0, 1] et leur somme
    doit être strictement positive ; sinon ``ErreurValidationCAPM`` est levée.
    """
    liste = list(scenarios)
    contextes = [
        etiquette_scenario(rang, getattr(scenario, "nom", None))
        for rang, scenario in enumerate(liste, start=1)
    ]
    valeurs = _controler_probabilites(
        [scenario.probabilite for scenario in liste], contextes
    )
    somme = math.fsum(valeurs)
    return tuple(
        replace(scenario, probabilite=p / somme)
        for scenario, p in zip(liste, valeurs)
    )


def analyser_probabilites(
    scenarios: Sequence[Scenario],
    *,
    tolerance_somme_p: float = TOLERANCE_SOMME_P,
) -> EtatProbabilites:
    """Résume l'état des probabilités pour le bandeau de contrôle.

    Ne lève pas d'exception sur les données : retourne un ``EtatProbabilites``
    permettant d'afficher la somme des P, son écart à 1 et les éventuelles
    alertes (bornes, tolérance) même lorsque le calcul est par ailleurs bloqué.
    """
    if (
        isinstance(tolerance_somme_p, bool)
        or not isinstance(tolerance_somme_p, Real)
        or not math.isfinite(float(tolerance_somme_p))
        or tolerance_somme_p < 0
    ):
        raise ValueError("tolerance_somme_p doit être un nombre fini positif ou nul.")

    liste = list(scenarios)
    if not liste:
        return EtatProbabilites(somme=None, ecart=None, bornes_ok=None, somme_ok=None)

    probabilites: list[float] = []
    toutes_numeriques = True
    bornes_ok = True
    for scenario in liste:
        etat = _etat_valeur(scenario.probabilite)
        if etat != "valide":
            toutes_numeriques = False
            continue
        p = float(scenario.probabilite)
        probabilites.append(p)
        if p < 0.0 or p > 1.0:
            bornes_ok = False

    if not toutes_numeriques:
        return EtatProbabilites(
            somme=None,
            ecart=None,
            bornes_ok=False if not bornes_ok else None,
            somme_ok=None,
        )

    somme = math.fsum(probabilites)
    ecart = somme - 1.0
    somme_ok = abs(ecart) <= float(tolerance_somme_p) + TOLERANCE_NUMERIQUE
    return EtatProbabilites(
        somme=somme, ecart=ecart, bornes_ok=bornes_ok, somme_ok=somme_ok
    )


def _controler_ligne_marche(
    ligne: MarcheScenario,
    tableau: str,
    rang: int,
) -> list[str]:
    """Contrôle les champs d'une ligne de marché d'un tableau séparé."""
    problemes: list[str] = []
    contexte = f"{etiquette_scenario(rang, getattr(ligne, 'nom', None))} (tableau {tableau})"
    for attribut, libelle in (("probabilite", "P"), ("r_marche", "R_M")):
        valeur = getattr(ligne, attribut)
        etat = _etat_valeur(valeur)
        if etat != "valide":
            problemes.append(_message_valeur_invalide(contexte, libelle, valeur, etat))
        elif attribut == "probabilite":
            p = float(valeur)
            if p < 0.0 or p > 1.0:
                problemes.append(
                    f"{contexte} : la probabilité P doit être comprise entre 0 et 1 "
                    f"(valeur reçue : {p!r})."
                )
    return problemes


def verifier_concordance_marche(
    table_a: Sequence[MarcheScenario],
    table_b: Sequence[MarcheScenario],
    *,
    tolerance: float = TOLERANCE_CONCORDANCE_MARCHE,
) -> None:
    """Vérifie que deux tableaux séparés (A et B) partagent le même marché.

    Les deux tableaux doivent comporter le même nombre de scénarios, dans le
    même ordre, avec les mêmes libellés, les mêmes probabilités P et les mêmes
    rendements de marché R_M, à ``tolerance`` près (valeur absolue).

    En cas de divergence, ``ErreurValidationCAPM`` est levée avec un message
    explicite par écart constaté ; aucune fusion silencieuse n'est réalisée.
    """
    if not isinstance(tolerance, Real) or isinstance(tolerance, bool):
        raise TypeError("tolerance doit être un nombre.")
    if not math.isfinite(float(tolerance)) or tolerance < 0:
        raise ValueError("tolerance doit être un nombre fini positif ou nul.")

    liste_a = list(table_a)
    liste_b = list(table_b)
    problemes: list[str] = []

    for tableau, liste in (("A", liste_a), ("B", liste_b)):
        for rang, ligne in enumerate(liste, start=1):
            problemes.extend(_controler_ligne_marche(ligne, tableau, rang))

    if len(liste_a) != len(liste_b):
        problemes.append(
            "Les deux tableaux ne contiennent pas le même nombre de scénarios "
            f"(tableau A : {len(liste_a)}, tableau B : {len(liste_b)}). "
            "Le marché doit être identique pour A et B."
        )

    for rang, (ligne_a, ligne_b) in enumerate(zip(liste_a, liste_b), start=1):
        nom_a = str(getattr(ligne_a, "nom", "") or "").strip()
        nom_b = str(getattr(ligne_b, "nom", "") or "").strip()
        if nom_a.casefold() != nom_b.casefold():
            problemes.append(
                f"Scénario {rang} : libellés différents entre les tableaux "
                f"(A : « {nom_a} », B : « {nom_b} »). Alignez les scénarios dans le même ordre."
            )

        for attribut, libelle in (("probabilite", "P"), ("r_marche", "R_M")):
            valeur_a = getattr(ligne_a, attribut)
            valeur_b = getattr(ligne_b, attribut)
            if _etat_valeur(valeur_a) != "valide" or _etat_valeur(valeur_b) != "valide":
                # Déjà signalé par le contrôle champ par champ ci-dessus.
                continue
            a = float(valeur_a)
            b = float(valeur_b)
            if abs(a - b) > float(tolerance) + TOLERANCE_NUMERIQUE:
                problemes.append(
                    f"Scénario {rang} ({nom_a or 'sans nom'}) : {libelle} différent entre "
                    f"les tableaux (A : {a:.10g}, B : {b:.10g}). "
                    "Le marché doit être identique pour A et B."
                )

    if problemes:
        raise ErreurValidationCAPM(problemes)
