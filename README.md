# MEDAF / CAPM — Simulateur pédagogique A vs B

Application **Streamlit** (Python) de comparaison de deux titres au regard du
modèle d'évaluation des actifs financiers (MEDAF / CAPM), à partir de scénarios
et de probabilités subjectives. Un seul marché commun, deux titres A et B, des
résultats déterministes et traçables jusqu'aux exports.

> ⚠️ **Outil pédagogique — pas un conseil en investissement.** Aucune conformité
> ni approbation de l'AMMC n'est revendiquée ; pour toute information
> réglementaire, consultez [ammc.ma](https://www.ammc.ma). Les probabilités sont
> des hypothèses subjectives (non estimées statistiquement, sans intervalle de
> confiance ni renormalisation automatique) et la liquidité n'est pas évaluée
> (aucune donnée de volume ni de séance sans échange).

## Stack

Python 3.11+ (syntaxe compatible ; dépendances épinglées validées sur Python
3.15.0), Streamlit, pandas, numpy, scipy, statsmodels, Plotly, openpyxl, xlrd,
python-docx, reportlab, Pillow, pypdf, yfinance, pytest.

> **Remarque Python :** `numpy 2.6` et `scipy 1.18` exigent Python ≥ 3.12. Sur
> un environnement Python 3.11, ajustez ces deux versions à des compatibles 3.11
> avant installation.

## Démarrage

```bash
py -m venv .venv
.venv\Scripts\activate        # Windows
pip install -r requirements.txt
streamlit run app/streamlit_app.py
```

L'application est accessible sur `http://localhost:8501`. Le point d'entrée
ajoute automatiquement la racine du projet à `sys.path` : le lancement fonctionne
depuis n'importe quel répertoire courant.

## Onglets

1. **Scénarios A vs B** — tableau éditable (`nom`, `P`, `R_M`, `R_A`, `R_B`),
   unité des taux réglable dans la barre latérale (points de pourcentage ou
   décimal), contrôles bloquants, boutons « Normaliser les probabilités » et
   « Recharger le cas de référence », comparatif A vs B et détail des calculs.
2. **Import marchés** — import CSV / Excel (`.csv`, `.xlsx`, `.xls`) avec
   détection des colonnes et choix d'unité, vérification de concordance de deux
   tableaux séparés (nom, `P`, `R_M`), historique réel via **yfinance** (univers
   US / Europe ; la Bourse de Casablanca n'est pas couverte), et instantanés au
   format Casablanca dans `data/samples/` (jeux explicitement fictifs ou
   modèles vides : aucune donnée de marché inventée ni scrapée).
3. **Graphiques & SML** — droite de marché (SML) et barres attendu vs requis.
4. **Analyse & Transparence** — grille de sensibilité locale `Rf × prime`
   (bornes et pas configurables, maximum 25 valeurs par axe), Monte Carlo
   déterministe à **10 000 tirages** et graine fixe (rééchantillonnage selon P),
   journal complet de traçabilité et avertissements.
5. **Import/Export** — trois fichiers générés depuis le même `CAPMResult`, avec
   horodatage, source et empreinte SHA-256 communs :
   - **Excel `.xlsx`** : 4 onglets (`Hypotheses_A_B`, `Resultats_CAPM`,
     `Sensibilité`, `Audit`), formules actives (`SUMPRODUCT`, `SQRT`, `IF`),
     format d'alpha `'+0.00" pt";-0.00" pt";0.00" pt"`, grille de sensibilité
     dynamique et validation des `P` dans `[0, 1]` ;
   - **Word `.docx`** : rapport modifiable (textes, tableaux et images) ;
   - **PDF `.pdf`** : rapport exécutif A4, horodatage aligné, mentions de
     transparence sur chaque page.

Un calcul bloqué masque les boutons de téléchargement et invalide le lot en
cache. Toute modification d'hypothèse ou de source régénère les trois fichiers.

## Convention d'unités et contrôles

- Interne (moteur `core/`) : taux en **décimal** (`0.05` = 5 %), `P` en
  **fraction** (`0.30` = 30 %), écarts d'alpha en décimal (`0.001` = 0,10 pt).
  Les conversions depuis/vers l'affichage sont explicites (`app/state.py`).
- `0 ≤ P ≤ 1` et `|ΣP − 1| ≤ 0,001` ; bouton « Normaliser » (refusé si une P est
  invalide ou si ΣP = 0).
- `Var(R_M) > 1e-12` : blocage si la variance du marché est nulle (bêta non
  défini). Aucune renormalisation silencieuse.

## Formules

| Grandeur | Expression |
| --- | --- |
| Rendement attendu | `E(R) = Σ P · R` |
| Variance (sans correction n−1) | `Var(R) = Σ P · (R − E(R))²` |
| Covariance | `Cov(R_i, R_M) = Σ P · (R_i − E(R_i)) · (R_M − E(R_M))` |
| Bêta | `β_i = Cov(R_i, R_M) / Var(R_M)` |
| Rendement requis | `Requis_i = Rf + β_i · (E(R_M) − Rf)` |
| Alpha de Jensen | `α_i = E(R_i) − Requis_i` |
| Ratio de Sharpe | `(E(R_i) − Rf) / σ_i` (non défini si `σ_i = 0`) |
| Diagnostic | `α > +0,10 pt` → sous-évalué ; `α < −0,10 pt` → surévalué ; sinon proche de l'équilibre |
| Sensibilité locale | `Requis_i = Rf + β_i × prime`, `α_i = E(R_i) − Requis_i` |

## Jeu de référence (fictif)

`Rf = 5 %` ; `Récession (P = 0,30 : R_M = −5 %, R_A = −12 %, R_B = +2 %)`,
`Central (P = 0,40 : +10 %, +12 %, +9 %)`,
`Expansion (P = 0,30 : +25 %, +36 %, +16 %)`.
Résultats stables : marché `E(R_M) = 10 %`, `σ_M = 11,62 %` ;
A `β = 1,600`, requis `13 %`, `α = −1,00 pt` (surévalué), `Sharpe = 0,377` ;
B `β = 0,467`, requis `7,33 %`, `α = +1,67 pt` (sous-évalué), `Sharpe = 0,738`.

## Tests

```bash
py -m pytest -q
```

La suite couvre le moteur pur (validation, normalisation, concordance,
sensibilité), les exports (formules Excel, Word, PDF et horodatage) et
l'interface via `streamlit.testing.v1.AppTest`, sans navigateur ni réseau.

## Déploiement

Ce dépôt est **autonome et isolé** : il contient uniquement la plateforme
MEDAF/CAPM (`app/`, `core/`, `io_handlers/`, `data/samples/`, `tests/`) et son
propre cycle de déploiement, sans dépendance au site Next.js FinanceAnalyse.

**Streamlit Community Cloud** : connecter ce dépôt sur
[share.streamlit.io](https://share.streamlit.io), *Main file* =
`app/streamlit_app.py`, Python 3.12/3.13, `requirements.txt` détecté
automatiquement → une URL publique dédiée au simulateur.

**Render / Railway** (Runtime Python 3.12+, `runtime.txt` fourni) :

```bash
pip install -r requirements.txt
streamlit run app/streamlit_app.py --server.port $PORT --server.address 0.0.0.0
```

Aucune variable d'environnement ni clé secrète n'est requise pour le calcul ;
l'option yfinance utilise un accès public à Yahoo Finance (sans clé API) et
peut échouer selon la disponibilité du réseau ou du fournisseur, sans jamais
substituer de données fictives.

## Limites connues

- Aucun flux en direct de la Bourse de Casablanca ; les instantanés fournis sont
  fictifs ou vides, et yfinance couvre uniquement les univers US / Europe.
- Les exports `.xls` hérités restent lisibles en entrée (`xlrd`), mais les
  fichiers produits sont au format `.xlsx`.
- Aucune inférence statistique (pas d'intervalle de confiance, de R² ni de test
  de significativité) ; la simulation Monte Carlo illustre uniquement la
  variabilité d'échantillonnage des hypothèses saisies.
