"""
Projections N+1 et N+2 du RM, en vue année de soin, à partir des ULTIMES.

Projeter depuis le réalisé partiel de la dernière année (6 mois payés sur
12, par exemple) ferait croire à une chute de la sinistralité. On part donc
de l'historique développé par provisionnement.ultimes(), rapporté à
l'exposition d'une année pleine.

Deux méthodes :

  YoY            : RM/PP(N+1) = RM/PP(N) × [RM/PP(N) / RM/PP(N-1)]
                   Simple, mais très sensible à une année atypique.

  Fréquence×Coût : RM/PP = fréquence (actes par année-personne)
                           × coût moyen (RM par acte)
                   Chaque composante évolue au rythme de la moyenne
                   géométrique de ses 3 derniers taux annuels. Plus stable,
                   et dit si la hausse vient du recours aux soins ou du prix.

Hypothèse commune : effectifs constants au niveau de la dernière année.
"""

import numpy as np
import pandas as pd

from .exposition import exposition_par
from .provisionnement import ultimes

PORTEFEUILLE = "PORTEFEUILLE"


def historique(prest, expo, axe=None, ult=None, facteurs_par_groupe=False):
    """
    Historique annuel développé par groupe :
        annee_soin, groupe, rm, actes, exposition, rm_par_pp, frequence, cout_moyen

    L'exposition est celle d'une année pleine (effectif moyen) car le RM est
    un ultime d'année pleine. Pour un axe sans effectif propre (famille
    d'actes), l'exposition globale est utilisée et exposition_source = "global".
    facteurs_par_groupe : voir provisionnement.ultimes.
    """
    if ult is None:
        ult = ultimes(prest, axe=axe, facteurs_par_groupe=facteurs_par_groupe)
    h = ult[["annee_soin"] + ([axe] if axe else [])
            + ["rm_ultime", "actes_ultime"]].copy()
    h = h.rename(columns={"rm_ultime": "rm", "actes_ultime": "actes"})
    groupe = axe or "groupe"
    if axe is None:
        h[groupe] = PORTEFEUILLE

    e, ventilee = exposition_par(expo, axe)
    e = e.rename(columns={"annee": "annee_soin", "effectif_moyen": "exposition"})
    cles = ["annee_soin", axe] if (axe and ventilee) else ["annee_soin"]
    h = h.merge(e[cles + ["exposition"]], on=cles, how="left")
    h["exposition_source"] = "groupe" if (axe and ventilee) else (
        "global" if axe else "portefeuille")

    den = h["exposition"].replace(0, np.nan)
    h["rm_par_pp"] = h["rm"] / den
    h["frequence"] = h["actes"] / den
    h["cout_moyen"] = h["rm"] / h["actes"].replace(0, np.nan)
    h.attrs["groupe"] = groupe
    return h.sort_values([groupe, "annee_soin"]).reset_index(drop=True)


def _taux_moyen(serie, n_taux):
    """Moyenne géométrique des n_taux derniers taux d'évolution annuels."""
    s = serie.dropna()
    taux = (s / s.shift(1)).replace([np.inf, -np.inf], np.nan).dropna()
    taux = taux[taux > 0].iloc[-n_taux:]
    return float(np.exp(np.log(taux).mean())) if len(taux) else np.nan


def projeter(hist, methode="freq_cout", n_taux=3, horizon=2):
    """
    Projette chaque groupe de l'historique sur `horizon` années.

    Colonnes de sortie : groupe, annee_base, rm_base, rm_par_pp_base,
    taux_annuel (taux du RM/PP), [taux_frequence, taux_cout,
    part_hausse_frequence], puis rm_par_pp_AAAA et rm_AAAA par année projetée.
    """
    groupe = hist.attrs.get("groupe", "groupe")
    base = int(hist["annee_soin"].max())
    lignes = []
    for g, sub in hist.groupby(groupe, dropna=False):
        sub = sub.set_index("annee_soin").sort_index()
        if base not in sub.index:
            continue
        b = sub.loc[base]
        ligne = {groupe: g, "annee_base": base, "rm_base": b["rm"],
                 "exposition_base": b["exposition"], "rm_par_pp_base": b["rm_par_pp"]}

        if methode == "yoy":
            prev = sub["rm_par_pp"].get(base - 1, np.nan)
            t = b["rm_par_pp"] / prev if prev and prev > 0 else np.nan
            t = 1.0 if not np.isfinite(t) else t
            ligne["taux_annuel"] = t
        elif methode == "freq_cout":
            tf = _taux_moyen(sub["frequence"], n_taux)
            tc = _taux_moyen(sub["cout_moyen"], n_taux)
            tf = 1.0 if not np.isfinite(tf) else tf
            tc = 1.0 if not np.isfinite(tc) else tc
            t = tf * tc
            ligne.update({"taux_frequence": tf, "taux_cout": tc, "taux_annuel": t,
                          # part de la hausse du RM/PP due au recours aux soins
                          "part_hausse_frequence": (np.log(tf) / np.log(t)
                                                    if t > 0 and abs(np.log(t)) > 1e-12
                                                    else np.nan)})
        else:
            raise ValueError("methode doit valoir 'yoy' ou 'freq_cout'")

        for k in range(1, horizon + 1):
            rmpp = b["rm_par_pp"] * t ** k
            ligne[f"rm_par_pp_{base + k}"] = rmpp
            ligne[f"rm_{base + k}"] = rmpp * b["exposition"]
        lignes.append(ligne)

    out = pd.DataFrame(lignes)
    return out.sort_values("rm_base", ascending=False).reset_index(drop=True) \
        if not out.empty else out


def controle_totaux(projections_par_axe, projection_globale, annee, tolerance=0.01):
    """
    Compare, pour une année projetée, la somme des projections par groupe à
    la projection du portefeuille entier.

    Un écart n'est pas une erreur : chaque groupe a son propre taux, et la
    somme de croissances différentes n'est pas la croissance de la somme
    (effet de structure). Le contrôle sert à repérer un axe qui s'écarte
    fortement, souvent parce que ses groupes sont trop petits.
    """
    col = f"rm_{annee}"
    ref = float(projection_globale[col].sum())
    lignes = []
    for axe, proj in projections_par_axe.items():
        if proj is None or proj.empty or col not in proj.columns:
            continue
        v = float(proj[col].sum())
        ecart = v / ref - 1.0 if ref else np.nan
        lignes.append({"axe": axe, "annee": annee, "somme_par_groupe": v,
                       "projection_portefeuille": ref, "ecart_relatif": ecart,
                       "statut": "OK" if abs(ecart) <= tolerance else "A_REGARDER"})
    return pd.DataFrame(lignes)
