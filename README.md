# 05 — Projection et tarification en santé

| | |
|---|---|
| **Prototype d'origine** | Prédicteur et tarificateur des remboursements santé — mutuelle santé en Corse (années 3 et 4 du WP3) |
| **Secteur** | Assurance santé complémentaire |
| **Prestataire** | QAS |
| **Période** | 2025 – 2026 |
| **Forme** | Code exécutable sur données fictives, plus une [fiche d'architecture](docs/fiche-architecture.md) du prototype réel |
| **Licence** | [EUPL-1.2](LICENSE) |

Ce dépôt fait partie du [canon de code public de l'EDIH Corsica.ai](https://github.com/EDIHCorsica-ai/canon) (livrable D3.5). Il publie une version de démonstration de l'outil réalisé dans le cadre du service « Test before invest » (WP3), pour qu'un autre organisme d'assurance santé puisse reproduire la méthode sur ses propres extractions.

Outil de démonstration pour analyser un portefeuille de **complémentaire santé** à partir des extractions habituelles de gestion : prestations mensuelles, effectifs et table des garanties.

Il est livré avec un **générateur de données fictives** : tout fonctionne sans aucune donnée réelle.

## Fonctionnalités

| Module | Ce qu'il fait |
|---|---|
| `chargement` | Lit les fichiers Excel ou CSV et normalise les noms de colonnes (accents, espaces, variantes). Ajoute la gamme, le segment et la famille d'actes à partir de la table d'options. |
| `exposition` | Calcule l'exposition en **années-personnes**. Le RM par personne protégée (RM/PP) reste ainsi un taux annuel quand la dernière année est incomplète. |
| `statistiques` | Dépense, remboursements RO et mutuelle, reste à charge et actes par année, en **vue paiement** et en **vue soin**, ventilés par axe. |
| `provisionnement` | Applique un **chain-ladder** sur un triangle de liquidation à origine mensuelle, estime l'ultime par année de soin (payé + IBNR) et complète les mois de soin pas encore survenus. |
| `projections` | Projette le RM à N+1 et N+2 depuis l'ultime selon deux méthodes : **YoY** et **Fréquence × Coût moyen**. Contrôle aussi les totaux entre axes. |
| `tarification` | Calcule la prime pure par cellule (par défaut composition familiale × segment × gamme), détaillée par famille d'actes, avec **lissage de crédibilité de Bühlmann**. Permet d'interroger un profil et de projeter la table à N+1. |
| `export` | Écrit un classeur Excel avec une feuille par thème. |

## Installation

Python 3.8 ou plus récent.

```bash
pip install -r requirements.txt
```

## Démarrage rapide

Un jeu de données fictif est déjà fourni dans `data/` (paiements de janvier 2023 à juin 2026) :

```bash
python exemple.py         # analyse ./data, affiche les résultats et écrit resultats.xlsx
```

Pour régénérer ce jeu ou en créer un autre, voir « Les données fictives » ci-dessous.

Dans un notebook ou un script :

```python
import actuariat_sante as acs

donnees = acs.charger_dossier("data")
res = acs.analyser(donnees)

res["ultimes"]                                          # ultimes par année de soin
res["projections"]["freq_cout"]["famille_actes"]        # projections par famille d'actes
acs.tarifer(res["tarif"], composition_familiale="FAMILLE",
            intitule_gamme="PREMIUM", details=True)
acs.exporter_excel(res, "resultats.xlsx")
```

## Les données fictives

`simulate_data.py` génère un portefeuille inventé de cinq options (gammes ESSENTIEL, CONFORT et PREMIUM, segments INDIVIDUEL et COLLECTIF). Le simulateur reproduit :

- une saisonnalité des soins, une hausse des coûts (3 % par an) et une hausse du recours (1 % par an) ;
- des délais de règlement, plus longs pour l'hospitalisation et les prothèses ;
- une dernière année incomplète (arrêté à fin juin par défaut) ;
- des soins antérieurs au premier fichier, dont seule la queue de règlement apparaît.

Le fichier `verite_terrain.csv` donne le vrai montant par année de soin. On peut ainsi mesurer l'erreur du chain-ladder, ce qui est impossible sur des données réelles. `exemple.py` affiche cette comparaison.

Options du générateur :

```bash
python simulate_data.py --debut 2022-01 --fin 2025-09 --seed 7 --sortie mes_donnees
python simulate_data.py --csv       # CSV (séparateur ;, décimale ,) au lieu d'Excel
```

## Utiliser vos propres fichiers

Organisez un dossier comme celui du générateur, ou passez les listes de fichiers à `acs.charger_donnees(...)`.

**Prestations** : un fichier par mois de paiement, nommé avec l'année et le mois, par exemple `Prestations_2025_09.xlsx`.

| Colonne attendue | Exemple |
|---|---|
| Année paiement, Mois paiement | 2025, 9 |
| Année soin, Mois soin | 2025, 7 |
| Libellé risque | PHARMACIE |
| Code option | OPT02 |
| Age, Qualité, Composition familiale | 45, ASSURE, COUPLE |
| Dépense, Remboursement RO, Remboursement mutuelle | 120,00 ; 70,00 ; 35,00 |
| Nombre d'actes | 3 |

**Effectifs** : un fichier par année, par exemple `Effectifs_2025.xlsx`, avec les colonnes `Code option`, `Année`, `Qualité`, `Age`, `Composition familiale`, puis une colonne par mois (`janvier` … `décembre`). La première ligne est un titre et les en-têtes sont sur la deuxième. Si les en-têtes sont en première ligne, passez `header_effectifs=0`.

**Table d'options** : un fichier Excel avec deux feuilles :
- `options` : `Code option`, `Intitulé de gamme`, `Segment` ;
- `familles` : `Libellé risque`, `Famille d'actes`.

Les noms de colonnes sont comparés sans tenir compte des majuscules, des accents ni des espaces.

## Méthodes et hypothèses

- **Vue paiement / vue soin.** Un remboursement payé en 2025 peut correspondre à un soin de 2024. La vue paiement suit la trésorerie. La vue soin rattache chaque montant à l'année du soin : c'est la base du provisionnement et des projections.
- **Exposition.** `exposition_pa = effectif moyen × mois observés / 12`. Si la dernière année ne compte que 6 mois, diviser son RM par un effectif sur 12 mois diviserait le RM/PP par deux. La colonne `rm_par_pp_base12` montre cet écart.
- **Chain-ladder.** Les facteurs de développement sont pondérés par les volumes. Ils sont estimés sur tout le portefeuille puis appliqués à chaque groupe, de sorte que la somme des groupes est égale au total. Exception : l'axe famille d'actes a un chain-ladder par famille, car les cadences de règlement y diffèrent par nature. Le RM et le nombre d'actes ont chacun leur triangle.
- **Année de soin incomplète.** Les mois déjà survenus sont développés par chain-ladder. Les mois à venir sont extrapolés selon la part que représentent ces mois dans une année complète (médiane des années complètes).
- **Projections.** Elles partent de la dernière année **développée à son ultime**, à effectifs constants. Pour la méthode Fréquence × Coût, chaque composante évolue selon la moyenne géométrique de ses 3 derniers taux annuels.
- **Tarif.** `Z = années-personnes / (années-personnes + k)`, avec `k = 200` par défaut (paramètre `k_credibilite` de `analyser`). La cellule se choisit avec `cellule_tarif`, par exemple `("composition_familiale", "qualite", "intitule_gamme")`. Un profil partiel renvoie la moyenne des cellules correspondantes, pondérée par les années-personnes.

Limites : il n'y a pas de backtest hors échantillon, pas de tail factor au-delà du dernier délai observé et pas d'intervalle de confiance. Les projections supposent que les tendances passées se prolongent.

## Tests

```bash
pip install pytest
pytest -q
```

Les tests génèrent un petit jeu de données. Ils vérifient l'annualisation, l'écart entre le chain-ladder et la vérité simulée (moins de 3 %), l'additivité des ultimes, la cohérence des projections, le tarificateur et l'export.

## Structure

```
2026-projection-tarification-sante/
├── actuariat_sante/
│   ├── chargement.py
│   ├── exposition.py
│   ├── statistiques.py
│   ├── provisionnement.py
│   ├── projections.py
│   ├── tarification.py
│   ├── analyse.py        # enchaîne toutes les étapes
│   └── export.py
├── data/                 # jeu fictif prêt à l'emploi
│   ├── prestations/      # 42 fichiers mensuels Prestations_AAAA_MM.xlsx
│   ├── effectifs/        # Effectifs_2023.xlsx … Effectifs_2026.xlsx
│   ├── table_options.xlsx
│   └── verite_terrain.csv
├── simulate_data.py      # générateur de données fictives
├── exemple.py
├── tests/
└── requirements.txt
```

## Résultats obtenus sur le prototype réel

Exprimés en valeurs relatives, sans aucune donnée du bénéficiaire. Détail dans la [fiche d'architecture](docs/fiche-architecture.md#indicateurs-suivis) et le livrable D3.4.

| Indicateur | Résultat sur le prototype |
|---|---|
| Remboursements rattachés au référentiel des options | 100 % des montants |
| Contrôle d'exposition | Validé sur 4 exercices sur 4 |
| Écart des projections à la médiane inter-axes | 100 % à moins de 5 %, 23 sur 30 à moins de 3 % |

En année 3, des modèles d'apprentissage (GLM, forêts aléatoires, gradient boosting) ont aussi été comparés pour prédire le coût net annuel par assuré ; le gradient boosting atteignait environ 85 % de variance expliquée et 7 % d'erreur moyenne. Voir la section « Étapes du prototype » de la [fiche d'architecture](docs/fiche-architecture.md#étapes-du-prototype).

Sur les données fictives, les tests mesurent l'écart entre le chain-ladder et la vérité simulée : il reste sous 3 %.

## Ce que ce dépôt ne contient pas

- Aucune donnée du bénéficiaire : prestations, effectifs, montants, tarifs, table réelle des options et des garanties. Le jeu de `data/` est entièrement généré par `simulate_data.py` (voir la [fiche de données](docs/datasheet.md)).
- Aucun paramètre calibré sur le portefeuille réel : coefficients saisonniers, facteurs de développement, poids de crédibilité.
- La régression Ridge, troisième méthode de projection du prototype réel, n'est pas reprise dans cette version de démonstration.

## Financement

This project has received funding from the European Union's Digital Europe Programme under grant agreement No. 101083367. It is also co-financed by the European Union through the European Regional Development Fund (ERDF) and the Collectivité de Corse.

*Funded by the European Union. Views and opinions expressed are however those of the author(s) only and do not necessarily reflect those of the European Union. Neither the European Union nor the granting authority can be held responsible for them.*

## Citer ce dépôt

Voir [`CITATION.cff`](CITATION.cff).

---

## English summary

Demonstration version of a health-insurance claims forecaster and pricer. It loads monthly claims and annual membership extracts, computes person-year exposure, builds payment-year and care-year statistics, develops a monthly-origin chain-ladder triangle to the ultimate, projects claims one and two years ahead (year-on-year and frequency × severity methods), and derives a pure premium per cell with Bühlmann credibility smoothing, exported to Excel. Ships with a generator of entirely fictitious data and a simulated ground truth to measure chain-ladder error. Run `pip install -r requirements.txt && python exemple.py`, tests with `pytest -q`. No data or calibrated parameter of the beneficiary is published.
