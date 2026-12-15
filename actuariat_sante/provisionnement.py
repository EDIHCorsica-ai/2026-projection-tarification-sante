"""
Estimation de l'ultime par année de soin : chain-ladder sur un triangle de
liquidation à origine MENSUELLE.

  Origine       = (annee_soin, mois_soin)
  Développement = délai de règlement en mois (mois de paiement - mois de soin)

L'origine mensuelle rend la méthode applicable en cours d'exercice : un soin
de janvier et un soin de juin n'ont pas la même ancienneté à la date
d'arrêté, ce qu'une origine annuelle ne sait pas représenter.

Deux étapes :
  1. chain-ladder : développe chaque mois de soin déjà survenu jusqu'à son
     ultime (capte la queue de règlement) ;
  2. complétion : si la dernière année de soin est incomplète (mois à venir),
     on l'extrapole avec la part que représentent en moyenne les mois
     survenus dans une année complète.

Les années de soin antérieures au premier exercice de paiement chargé sont
exclues : on n'en observe que la queue de règlement.
"""

import numpy as np
import pandas as pd

RM = "remboursement_mutuelle"


def construire_triangle(prest, valeur=RM):
    """Triangle cumulé : une ligne par (annee_soin, mois_soin, delai_mois)."""
    df = prest.dropna(subset=["annee_soin", "mois_soin", "annee_paiement",
                              "mois_paiement"]).copy()
    premier = int(df["annee_paiement"].min())
    df = df[df["annee_soin"] >= premier]
    df["delai_mois"] = ((df["annee_paiement"] - df["annee_soin"]) * 12
                        + (df["mois_paiement"] - df["mois_soin"])).astype(int)
    df = df[df["delai_mois"] >= 0]

    tri = (df.groupby(["annee_soin", "mois_soin", "delai_mois"])[valeur].sum()
             .rename("paye").reset_index().sort_values(["annee_soin", "mois_soin",
                                                        "delai_mois"]))
    tri["paye_cumule"] = tri.groupby(["annee_soin", "mois_soin"])["paye"].cumsum()
    dernier = df.sort_values(["annee_paiement", "mois_paiement"]).iloc[-1]
    tri.attrs["date_arrete"] = (int(dernier["annee_paiement"]), int(dernier["mois_paiement"]))
    return tri


def chain_ladder(tri, min_origines=3):
    """
    Facteurs de passage pondérés par les volumes et CDF par mois de soin.

    Retourne un DataFrame par origine :
        annee_soin | mois_soin | anciennete | paye_a_date | cdf | ultime
    et les facteurs dans .attrs["facteurs"].
    """
    a_ar, m_ar = tri.attrs["date_arrete"]
    piv = tri.pivot_table(index=["annee_soin", "mois_soin"], columns="delai_mois",
                          values="paye_cumule", aggfunc="sum").sort_index()
    d_max = int(piv.columns.max())
    piv = piv.reindex(columns=range(0, d_max + 1)).ffill(axis=1)
    anc = pd.Series({i: (a_ar - i[0]) * 12 + (m_ar - i[1]) for i in piv.index})

    # Facteur f(d) = somme des cumulés à d+1 / somme à d, sur les origines
    # assez anciennes pour avoir été observées à d+1.
    facteurs = {}
    for d in range(d_max):
        mures = anc.index[anc >= d + 1]
        sub = piv.loc[mures, [d, d + 1]].dropna()
        if len(sub) < min_origines or sub[d].sum() <= 0:
            facteurs[d] = 1.0
            continue
        f = sub[d + 1].sum() / sub[d].sum()
        facteurs[d] = float(f) if np.isfinite(f) and f >= 1.0 else 1.0

    def cdf_depuis(d):
        return float(np.prod([facteurs[k] for k in range(d, d_max)])) if d < d_max else 1.0

    lignes = []
    for idx in piv.index:
        a = int(anc[idx])
        if a < 0:
            continue
        d = min(a, d_max)
        paye = float(piv.loc[idx, d])
        c = cdf_depuis(d)
        lignes.append({"annee_soin": int(idx[0]), "mois_soin": int(idx[1]),
                       "anciennete": a, "paye_a_date": paye, "cdf": c,
                       "ultime": paye * c})
    out = pd.DataFrame(lignes)
    out.attrs["facteurs"] = facteurs
    out.attrs["date_arrete"] = (a_ar, m_ar)
    return out


def part_saisonniere(ult_mensuels):
    """
    Part de l'ultime annuel portée par les mois de soin déjà survenus de la
    dernière année, mesurée sur les années complètes (médiane).
    Retourne (annee_cible, dernier_mois, part).
    """
    cible = int(ult_mensuels["annee_soin"].max())
    m_max = int(ult_mensuels.loc[ult_mensuels["annee_soin"] == cible, "mois_soin"].max())
    if m_max >= 12:
        return cible, m_max, 1.0
    parts = []
    for a, sub in ult_mensuels[ult_mensuels["annee_soin"] < cible].groupby("annee_soin"):
        if sub["mois_soin"].nunique() < 12:
            continue
        tot = sub["ultime"].sum()
        if tot > 0:
            parts.append(sub.loc[sub["mois_soin"] <= m_max, "ultime"].sum() / tot)
    p = float(np.median(parts)) if parts else m_max / 12.0
    return cible, m_max, float(np.clip(p, 0.05, 1.0))


def ultimes(prest, axe=None, facteurs_par_groupe=False):
    """
    Ultime par année de soin (et par modalité d'axe si axe est donné), pour
    le RM et pour le nombre d'actes.

    Les CDF sont estimés une fois, sur le portefeuille entier (volume
    suffisant), puis appliqués mois de soin par mois de soin à chaque groupe.
    L'opération étant linéaire, la somme des ultimes par groupe est égale à
    l'ultime global. Le RM et les actes ont chacun leur triangle : les actes
    coûteux (hospitalisation, prothèses) se règlent plus lentement que les
    autres, si bien que leurs cadences de règlement diffèrent.

    facteurs_par_groupe=True : un chain-ladder distinct par modalité de
    l'axe. Utile quand les cadences de règlement diffèrent par nature (axe
    famille_actes : une hospitalisation se règle plus lentement qu'une
    consultation) et que chaque groupe a assez de volume. La somme des
    groupes n'est alors plus exactement égale à l'ultime global.

    Colonnes : annee_soin [, axe], mois_soin_survenus, rm_paye_a_date,
    rm_ultime_mois_survenus, part_saisonniere, rm_ultime, rm_ibnr,
    cdf_annuel, actes_paye_a_date, actes_ultime.
    """
    if axe and facteurs_par_groupe:
        premier = prest["annee_paiement"].min()
        morceaux = []
        for g, sub in prest.groupby(axe, dropna=False):
            # même premier exercice pour tous les groupes
            sub = sub[sub["annee_paiement"] >= premier]
            u = ultimes(sub, axe=None)
            u.insert(1, axe, g)
            morceaux.append(u)
        out = pd.concat(morceaux, ignore_index=True)
        out.attrs["facteurs_par_groupe"] = True
        return out

    premier = int(prest["annee_paiement"].min())
    df = prest.dropna(subset=["annee_soin", "mois_soin"])
    df = df[df["annee_soin"] >= premier]
    cles = ["annee_soin", "mois_soin"] + ([axe] if axe else [])
    g = df.groupby(cles, dropna=False)[[RM, "nombre_d_actes"]].sum().reset_index()

    meta = {}
    for col, pref in ((RM, "rm"), ("nombre_d_actes", "actes")):
        ult_m = chain_ladder(construire_triangle(prest, valeur=col))
        cible, m_max, part = part_saisonniere(ult_m)
        cdf = ult_m.set_index(["annee_soin", "mois_soin"])["cdf"]
        g[f"cdf_{pref}"] = [cdf.get((int(a), int(m)), np.nan)
                            for a, m in zip(g["annee_soin"], g["mois_soin"])]
        g[f"{pref}_dev"] = g[col] * g[f"cdf_{pref}"]
        meta[pref] = {"ult_m": ult_m, "cible": cible, "m_max": m_max, "part": part}
    g = g.dropna(subset=["cdf_rm"])

    cles_a = ["annee_soin"] + ([axe] if axe else [])
    out = (g.groupby(cles_a, dropna=False)
             .agg(mois_soin_survenus=("mois_soin", "nunique"),
                  rm_paye_a_date=(RM, "sum"),
                  rm_ultime_mois_survenus=("rm_dev", "sum"),
                  actes_paye_a_date=("nombre_d_actes", "sum"),
                  actes_dev=("actes_dev", "sum"))
             .reset_index())
    out["annee_soin"] = out["annee_soin"].astype(int)
    cible = meta["rm"]["cible"]
    out["part_saisonniere"] = np.where(out["annee_soin"] == cible, meta["rm"]["part"], 1.0)
    part_actes = np.where(out["annee_soin"] == cible, meta["actes"]["part"], 1.0)
    out["rm_ultime"] = out["rm_ultime_mois_survenus"] / out["part_saisonniere"]
    out["rm_ibnr"] = out["rm_ultime"] - out["rm_paye_a_date"]
    out["cdf_annuel"] = out["rm_ultime"] / out["rm_paye_a_date"].replace(0, np.nan)
    out["actes_ultime"] = out["actes_dev"] / part_actes
    out = out.drop(columns="actes_dev")

    u = meta["rm"]["ult_m"]
    out.attrs.update({"facteurs": u.attrs["facteurs"],
                      "facteurs_actes": meta["actes"]["ult_m"].attrs["facteurs"],
                      "date_arrete": u.attrs["date_arrete"],
                      "annee_cible": cible, "dernier_mois_soin": meta["rm"]["m_max"],
                      "part_saisonniere": meta["rm"]["part"], "ultimes_mensuels": u})
    return out
