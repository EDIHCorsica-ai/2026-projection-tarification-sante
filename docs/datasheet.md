# Fiche de données — portefeuille santé fictif

Fiche établie selon le modèle « Datasheets for Datasets » (Gebru et al., 2021).

## Motivation

Faire tourner, tester et démontrer l'outil sans aucune donnée réelle, et mesurer l'erreur du chain-ladder, ce qui est impossible sur un portefeuille réel.

## Composition

- `data/prestations/` : 42 fichiers mensuels de paiements (janvier 2023 à juin 2026), une ligne par groupe de prestations (année et mois de paiement et de soin, libellé risque, option, âge, qualité, composition familiale, dépense, remboursements RO et mutuelle, nombre d'actes).
- `data/effectifs/` : un fichier par année (2023 à 2026), effectifs mensuels par option, qualité, âge et composition familiale.
- `data/table_options.xlsx` : cinq options fictives (gammes ESSENTIEL, CONFORT, PREMIUM ; segments INDIVIDUEL, COLLECTIF) et rattachement des libellés risque aux familles d'actes.
- `data/verite_terrain.csv` : remboursement « vrai » par année de soin, connu parce que les données sont simulées.

## Collecte

Aucune : tout est tiré au hasard par [`simulate_data.py`](../simulate_data.py) à partir de paramètres inventés (saisonnalité, hausse des coûts de 3 % et du recours de 1 % par an, délais de règlement par nature de soin, dernière année arrêtée à fin juin, soins antérieurs au premier fichier).

## Données personnelles

Aucune. Les lignes ne décrivent aucune personne ni aucune mutuelle réelle.

## Usages

- Recommandés : démonstration, tests, formation, comparaison de méthodes de provisionnement et de projection.
- Déconseillés : toute conclusion sur un portefeuille réel.

## Régénération

`python simulate_data.py` (options `--debut`, `--fin`, `--seed`, `--sortie`, `--csv`).

## Licence

EUPL-1.2, comme le reste du dépôt.
