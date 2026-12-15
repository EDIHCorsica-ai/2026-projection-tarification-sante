"""
Statistiques descriptives, en vue « année de paiement » et « année de soin ».

  Vue paiement : les montants sont rattachés à l'année où ils ont été réglés
                 (logique de trésorerie).
  Vue soin     : rattachés à l'année où le soin a eu lieu (logique actuarielle).
                 La dernière année de soin n'est pas encore entièrement réglée :
                 le module provisionnement en estime l'ultime.
"""

import numpy as np
import pandas as pd

from .exposition import EXPO, exposition_par

MESURES = {"depense": "depense", "remboursement_ro": "ro",
           "remboursement_mutuelle": "rm", "reste_a_charge": "rac",
           "nombre_d_actes": "nb_actes"}


def _annees_soin_exploitables(prest):
    premier = int(prest["annee_paiement"].min())
    return prest[prest["annee_soin"] >= premier], premier


def stats_annuelles(prest, expo, vue="paiement"):
    """
    Totaux par année et RM/PP.

    rm_par_pp       : RM / exposition_pa -> taux annuel, valable même pour une
                      année incomplète (vue paiement).
    rm_par_pp_base12: RM / effectif moyen, l'ancien calcul, pour comparaison.
    """
    col = "annee_paiement" if vue == "paiement" else "annee_soin"
    src = prest
    if vue == "soin":
        src, premier = _annees_soin_exploitables(prest.dropna(subset=["annee_soin"]))
    out = (src.groupby(col)[list(MESURES)].sum().rename(columns=MESURES)
              .reset_index().rename(columns={col: "annee"}))
    out["annee"] = out["annee"].astype(int)

    e, _ = exposition_par(expo)
    out = out.merge(e[["annee", "effectif_moyen", EXPO, "n_mois_observes"]],
                    on="annee", how="left")
    if vue == "paiement":
        out["rm_par_pp"] = out["rm"] / out[EXPO].replace(0, np.nan)
        out["rm_par_pp_base12"] = out["rm"] / out["effectif_moyen"].replace(0, np.nan)
    else:
        # En vue soin, le RM de la dernière année est encore incomplet : le
        # RM/PP brut n'est pas interprétable, voir provisionnement.ultimes().
        out["rm_par_pp_brut"] = out["rm"] / out["effectif_moyen"].replace(0, np.nan)
    return out


def stats_par_axe(prest, expo, axe, vue="paiement"):
    """
    Tableau croisé année × modalité de l'axe pour le RM et le RM/PP.

    Retourne {"rm": pivot, "rm_par_pp": pivot, "exposition_ventilee": bool}.
    Le TOTAL du pivot RM/PP est recalculé comme somme(RM) / somme(exposition)
    et non comme somme des ratios.
    """
    col = "annee_paiement" if vue == "paiement" else "annee_soin"
    src = prest if vue == "paiement" else _annees_soin_exploitables(
        prest.dropna(subset=["annee_soin"]))[0]
    rm = (src.groupby([col, axe], dropna=False)["remboursement_mutuelle"].sum()
             .reset_index().rename(columns={col: "annee", "remboursement_mutuelle": "rm"}))
    rm["annee"] = rm["annee"].astype(int)

    e, ventilee = exposition_par(expo, axe)
    cles = ["annee", axe] if ventilee and axe in e.columns else ["annee"]
    m = rm.merge(e[cles + [EXPO]], on=cles, how="left")
    m["rm_par_pp"] = m["rm"] / m[EXPO].replace(0, np.nan)

    piv_rm = m.pivot_table(index="annee", columns=axe, values="rm", aggfunc="sum")
    piv_rm["TOTAL"] = piv_rm.sum(axis=1)
    piv_pp = m.pivot_table(index="annee", columns=axe, values="rm_par_pp", aggfunc="sum")
    tot = rm.groupby("annee")["rm"].sum() / exposition_par(expo)[0].set_index("annee")[EXPO]
    piv_pp["TOTAL"] = tot.reindex(piv_pp.index)
    return {"rm": piv_rm.reset_index(), "rm_par_pp": piv_pp.reset_index(),
            "exposition_ventilee": ventilee}
