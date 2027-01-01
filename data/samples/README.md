# Instantanés « Casablanca » — `data/samples/`

Ces fichiers servent à démontrer le format d'import des scénarios au format
Bourse de Casablanca (libellés en français, probabilité en fraction entre 0 et 1,
taux en décimal : `0,10` = 10 %).

**Aucune donnée de marché réelle n'est fournie ni inventée ici.**

| Fichier | Contenu | Statut |
| --- | --- | --- |
| `casablanca_reference_fictif.csv` | Scénarios du cas de référence pédagogique fictif (`Récession`, `Central`, `Expansion`), au format d'import « marché + A + B » | Jeu fictif explicite, identique à `core/reference.py` |
| `casablanca_modele_import.csv` | En-tête uniquement, prêt à recevoir un export réel fourni par l'utilisateur | Modèle vide |
| `casablanca_tableau_A.csv` | Scénarios marché + titre A (extrait du cas fictif) | Jeu fictif explicite, pour tester la concordance |
| `casablanca_tableau_B.csv` | Scénarios marché + titre B (extrait du cas fictif) | Jeu fictif explicite, pour tester la concordance |

## Limites

- Aucun flux en direct de la Bourse de Casablanca n'est intégré : l'application
  ne réalise aucun scraping et n'invente aucun cours. Pour une analyse sur des
  données réelles, importez votre propre export CSV/Excel ou utilisez l'option
  historique `yfinance` (univers US et Europe uniquement ; la Bourse de
  Casablanca n'est pas couverte par ce flux).
- La liquidité (volumes échangés, séances sans échange) n'est pas évaluée.
- Les probabilités sont des hypothèses subjectives, pas des estimations
  statistiques ; aucun intervalle de confiance n'est produit.
- Outil pédagogique, pas un conseil en investissement. Aucune conformité ni
  approbation de l'AMMC n'est revendiquée ; pour toute information
  réglementaire, consultez `ammc.ma`.
