"""Enchaîne toutes les étapes et rassemble les résultats dans un dictionnaire."""

import pandas as pd

from .exposition import mois_observes_par_annee, table_exposition
from .projections import PORTEFEUILLE, controle_totaux, historique, projeter
from .provisionnement import ultimes
from .statistiques import stats_annuelles, stats_par_axe
from .tarification import CELLULE, K_CREDIBILITE, projeter_tarif, table_tarif

AXES = ["intitule_gamme", "segment", "famille_actes", "composition_familiale"]

# Axes dont les cadences de règlement diffèrent par nature : un chain-ladder
# est estimé pour chaque modalité plutôt qu'un seul pour tout le portefeuille.
AXES_FACTEURS_PROPRES = ["famille_actes"]


def analyser(donnees, axes=AXES, k_credibilite=K_CREDIBILITE, n_taux=3, horizon=2,
             axes_facteurs_propres=AXES_FACTEURS_PROPRES, cellule_tarif=CELLULE,
             verbeux=True):
    """
    Lance toute l'analyse.

    axes          : axes de ventilation des statistiques et des projections
    k_credibilite : constante de Bühlmann du tarificateur
    cellule_tarif : colonnes définissant une cellule tarifaire
    n_taux        : nombre de taux annuels moyennés (méthode Fréquence × Coût)
    horizon       : nombre d'années projetées
    """
    prest, eff = donnees["prestations"], donnees["effectifs"]
    axes = [a for a in axes if a in prest.columns]

    mois = mois_observes_par_annee(prest)
    expo = table_exposition(eff, mois)
    if verbeux:
        print("[exposition] mois de paiement chargés par année : "
              + ", ".join(f"{a}: {n}" for a, n in sorted(mois.items())))

    # --- Statistiques descriptives ---
    stats = {"paiement": stats_annuelles(prest, expo, "paiement"),
             "soin": stats_annuelles(prest, expo, "soin"),
             "par_axe": {a: stats_par_axe(prest, expo, a, "paiement") for a in axes}}

    # --- Provisionnement (vue soin) ---
    ult_global = ultimes(prest)
    if verbeux:
        last = ult_global.iloc[-1]
        print(f"[chain-ladder] date d'arrêté {ult_global.attrs['date_arrete'][0]}-"
              f"{ult_global.attrs['date_arrete'][1]:02d} | soin {int(last['annee_soin'])} : "
              f"payé {last['rm_paye_a_date']:,.0f} € -> ultime {last['rm_ultime']:,.0f} € "
              f"({int(last['mois_soin_survenus'])} mois de soin survenus, "
              f"part saisonnière {last['part_saisonniere']:.3f})")

    # --- Projections ---
    hist_g = historique(prest, expo, axe=None, ult=ult_global)
    proj = {"yoy": {PORTEFEUILLE: projeter(hist_g, "yoy", n_taux, horizon)},
            "freq_cout": {PORTEFEUILLE: projeter(hist_g, "freq_cout", n_taux, horizon)}}
    hist = {PORTEFEUILLE: hist_g}
    for a in axes:
        h = historique(prest, expo, axe=a,
                       facteurs_par_groupe=a in axes_facteurs_propres)
        hist[a] = h
        for m in proj:
            proj[m][a] = projeter(h, m, n_taux, horizon)

    base = int(hist_g["annee_soin"].max())
    if hist_g["annee_soin"].nunique() < 2:
        print("[projection] ATTENTION : une seule année de soin exploitable, aucun taux "
              "d'évolution ne peut être estimé. Les projections sont à taux 0 %.")
    controles = pd.concat(
        [controle_totaux({a: proj[m][a] for a in axes}, proj[m][PORTEFEUILLE], base + 1)
         .assign(methode=m) for m in proj], ignore_index=True)
    if verbeux:
        for m, lib in (("yoy", "YoY"), ("freq_cout", "Fréquence × Coût")):
            p = proj[m][PORTEFEUILLE].iloc[0]
            print(f"[projection {lib}] base {base} : {p['rm_base']:,.0f} € -> "
                  f"{base + 1} : {p[f'rm_{base + 1}']:,.0f} € "
                  f"({p['taux_annuel'] - 1:+.1%} par an)")

    # --- Tarificateur ---
    tarif = None
    if set(cellule_tarif) | {"famille_actes"} <= set(prest.columns):
        tarif = table_tarif(prest, expo, k=k_credibilite, cellule=cellule_tarif)
        tarif["cellules_projetees"] = projeter_tarif(
            tarif, proj["freq_cout"].get("famille_actes"))
        if verbeux:
            print(f"[tarif] {len(tarif['synthese'])} cellules, "
                  f"{len(tarif['synthese_affichee'])} affichées "
                  f"(≥ {tarif['parametres']['seuil_affichage']} années-personnes)")

    return {"exposition": expo, "mois_par_annee": mois, "statistiques": stats,
            "ultimes": ult_global, "historique": hist, "projections": proj,
            "controles": controles, "tarif": tarif, "annee_base": base,
            "donnees": donnees}
