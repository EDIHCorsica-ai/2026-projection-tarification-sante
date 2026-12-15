# 05 — Fiche d'architecture du prototype réel

| | |
|---|---|
| **Prototype d'origine** | Prédicteur et tarificateur des remboursements santé — mutuelle santé en Corse (années 3 et 4 du WP3) |
| **Secteur** | Assurance santé complémentaire |
| **Prestataire** | QAS |
| **Période** | 2025 – 2026 |
| **Forme** | Fiche d'architecture, sans code ni données |
| **Licence** | [EUPL-1.2](LICENSE) |

Cette fiche fait partie du [canon de code public de l'EDIH Corsica.ai](https://github.com/EDIHCorsica-ai/canon) (livrable D3.5). Elle décrit la méthode d'un prototype réalisé dans le cadre du service « Test before invest » (WP3), pour qu'un autre organisme d'assurance santé puisse la reproduire sur ses propres données.

## Problème

Projeter les remboursements d'un portefeuille santé à un et deux ans, sur plusieurs axes, et en déduire une prime pure stable par profil d'assuré, y compris sur les cellules de faible effectif, à partir des fichiers de prestations et d'effectifs que l'organisme produit déjà.

## Étapes du prototype

Le prototype a été construit en deux temps, par le même prestataire :

- **Année 3 (2024 – 2025) — modélisation exploratoire.** Sur des données de remboursement pseudonymisées avant transmission, trois familles de modèles ont été comparées pour estimer le coût net annuel par assuré : GLM (Poisson / Gamma), forêts aléatoires et gradient boosting. Le gradient boosting a donné les meilleurs résultats intermédiaires : environ 85 % de variance expliquée et une erreur moyenne de 7 % (livrable D3.3).
- **Année 4 (2025 – 2026) — outil livré.** Le prototype final, décrit ci-dessous, privilégie des méthodes actuarielles explicables et contrôlables par les équipes de la mutuelle : exposition en années-personnes, chain-ladder, trois méthodes de projection (fréquence × coût moyen, régression Ridge, tendance annuelle) et tarification par crédibilité.

## Chaîne de traitement

```mermaid
flowchart LR
    A[Fichiers mensuels<br/>de prestations] --> C[Chargement<br/>et normalisation]
    B[Fichiers annuels<br/>d'effectifs] --> C
    C --> D[Enrichissement<br/>option, gamme, segment,<br/>famille d'actes]
    D --> E[Exposition<br/>années-personnes]
    E --> F[Prédicteur<br/>projections à 1 et 2 ans]
    E --> G[Tarificateur<br/>prime pure par cellule]
    F & G --> H[Contrôles<br/>exposition, cohérence]
    H --> I[Rapport Excel<br/>11 feuilles]
```

## Modules

| Module | Rôle | Méthode |
|---|---|---|
| **Chargement** | Lire les fichiers mensuels de prestations et annuels d'effectifs | Détection de l'année et du mois dans le nom de fichier ; ajout incrémental d'un nouveau fichier sans tout recharger |
| **Normalisation** | Harmoniser colonnes, formats numériques et libellés | Table de correspondance des colonnes |
| **Enrichissement** | Rattacher chaque prestation à son option, sa gamme, son segment et sa famille d'actes | Table de correspondance des options |
| **Exposition** | Calculer les effectifs en années-personnes, mois par mois et par groupe | Indicateurs par personne protégée exacts, même sur une année incomplète |
| **Prédicteur** | Projeter les remboursements à un et deux ans, global et sur cinq axes (gamme, segment, famille d'actes, option, composition familiale) | Deux vues : année de paiement (comptable) et année de soin (actuarielle). Année en cours : coefficients saisonniers (vue paiement) ou chain-ladder sur un triangle de liquidation mensuel (vue soin). Trois méthodes : fréquence × coût moyen, régression Ridge, tendance annuelle. Indicateur de volatilité de l'historique |
| **Tarificateur** | Prime pure par composition familiale × segment × famille d'actes | Fréquence et coût moyen par cellule, lissés par crédibilité vers la moyenne du portefeuille ; même exposition que le prédicteur ; projection du tarif à l'année suivante |
| **Contrôles** | Garantir la cohérence | Contrôle d'exposition, cohérence des totaux entre axes, vues et méthodes |
| **Export** | Rapport régénérable | Classeur Excel de 11 feuilles commentées, avec graphiques |

## Format de sortie

| Feuille | Contenu |
|---|---|
| SOMMAIRE | Liste des feuilles et légende des indicateurs de volatilité |
| AXE_GLOBAL | Statistiques annuelles du portefeuille dans les deux vues |
| AXE_GAMME, AXE_SEGMENT, AXE_FAMILLE, AXE_OPTION, AXE_COMPOFAM | Historique, répartition, estimation de l'année en cours, projections par les trois méthodes |
| SYNTHESE_TOTAL | Trajectoire du portefeuille : réalisé, estimé, projections, reste à venir |
| PRED_COMPARATIF | Projections à un an par méthode |
| CONTROLE | Résultats des contrôles |
| TARIFICATEUR | Paramètres, prime par cellule, détail par famille d'actes, tarif projeté |

## Indicateurs suivis

Exprimés en valeurs relatives uniquement :

| Indicateur | Résultat sur le prototype |
|---|---|
| Remboursements rattachés au référentiel des options | 100 % des montants |
| Contrôle d'exposition | Validé sur 4 exercices sur 4 |
| Écart des projections à la médiane inter-axes | 100 % à moins de 5 %, 23 sur 30 à moins de 3 % |
| Écart entre les trois méthodes | < 4 % en vue paiement, < 5 % en vue soin |

## Ce que ce dépôt ne contient pas

- Le code du pipeline livré au bénéficiaire : la version de démonstration publiée à la racine de ce dépôt en reprend la méthode sur des données fictives.
- Aucune donnée : prestations, effectifs, montants, tarifs, table des options et des garanties.
- Aucun paramètre calibré : coefficients saisonniers, facteurs de développement, coefficients de régression, poids de crédibilité.

## Financement

This project has received funding from the European Union's Digital Europe Programme under grant agreement No. 101083367. It is also co-financed by the European Union through the European Regional Development Fund (ERDF) and the Collectivité de Corse.

*Funded by the European Union. Views and opinions expressed are however those of the author(s) only and do not necessarily reflect those of the European Union. Neither the European Union nor the granting authority can be held responsible for them.*

---

## English summary

Architecture sheet of a health-insurance claims forecaster and pricer. Monthly claims and annual membership files are loaded, normalised, enriched with product mapping and turned into person-year exposure. The forecaster projects claims one and two years ahead on five axes, in payment-year and care-year views (seasonal coefficients, monthly chain-ladder), with three methods (frequency × severity, Ridge regression, year-on-year trend). The pricer derives a pure premium per family composition × segment × care family, with credibility smoothing. Automatic exposure and consistency checks; 11-sheet Excel report. No code, data or calibrated parameter is published.
