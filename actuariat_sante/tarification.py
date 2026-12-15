"""
Tarificateur : prime pure (RM attendu par personne protégée et par an) par
cellule tarifaire, détaillée par famille d'actes.

La cellule est définie par le paramètre `cellule` (par défaut composition
familiale × segment × gamme). Pour chaque cellule et famille d'actes :
    fréquence brute = actes / années-personnes
    coût moyen brut = RM / actes

Une petite cellule a des fréquences et des coûts erratiques. On les lisse
vers la moyenne du portefeuille avec un poids de crédibilité de Bühlmann :

    Z = années-personnes / (années-personnes + k)
    fréquence lissée = Z × fréquence brute + (1 - Z) × fréquence portefeuille
    (idem pour le coût moyen)

    prime pure = fréquence lissée × coût moyen lissé, sommée sur les familles

k (200 par défaut) est le nombre d'années-personnes pour lequel la cellule
et le portefeuille pèsent autant (Z = 0,5).

La table est calculée en vue année de paiement sur l'exposition en
années-personnes (voir exposition.py), ce qui permet d'inclure une année
incomplète sans biais.
"""

import numpy as np
import pandas as pd

from .exposition import EXPO

K_CREDIBILITE = 200
CELLULE = ("composition_familiale", "segment", "intitule_gamme")


def table_tarif(prest, expo, k=K_CREDIBILITE, cellule=CELLULE, annees=None,
                seuil_affichage=50):
    """
    cellule : colonnes définissant une cellule tarifaire. Elles doivent
        exister à la fois dans les prestations et dans les effectifs
        (composition_familiale, qualite, segment, intitule_gamme, code_option).
    annees  : années de paiement à retenir (toutes par défaut).
    """
    cellule = list(cellule)
    df = prest if annees is None else prest[prest["annee_paiement"].isin(annees)]
    ex = expo if annees is None else expo[expo["annee"].isin(annees)]
    manquantes = [c for c in cellule + ["famille_actes"] if c not in df.columns]
    manquantes += [c for c in cellule if c not in ex.columns and c not in manquantes]
    if manquantes:
        raise ValueError(f"Colonnes manquantes : {manquantes}. "
                         f"La table d'options a-t-elle été chargée ?")

    num = (df.groupby(cellule + ["famille_actes"], dropna=False)
             .agg(actes=("nombre_d_actes", "sum"), rm=("remboursement_mutuelle", "sum"))
             .reset_index())
    py = (ex.groupby(cellule, dropna=False)[EXPO].sum()
            .rename("annees_personnes").reset_index())
    c = num.merge(py, on=cellule, how="left")
    c["annees_personnes"] = c["annees_personnes"].fillna(0.0)

    py_tot = float(ex[EXPO].sum())
    portf = (df.groupby("famille_actes")
               .agg(actes_p=("nombre_d_actes", "sum"), rm_p=("remboursement_mutuelle", "sum"))
               .reset_index())
    portf["frequence_portefeuille"] = portf["actes_p"] / py_tot
    portf["cout_moyen_portefeuille"] = portf["rm_p"] / portf["actes_p"].replace(0, np.nan)
    portf["prime_pure_portefeuille"] = portf["rm_p"] / py_tot
    c = c.merge(portf[["famille_actes", "frequence_portefeuille",
                       "cout_moyen_portefeuille", "prime_pure_portefeuille"]],
                on="famille_actes", how="left")

    pyc = c["annees_personnes"].replace(0, np.nan)
    c["frequence_brute"] = c["actes"] / pyc
    c["cout_moyen_brut"] = c["rm"] / c["actes"].replace(0, np.nan)
    c["Z"] = c["annees_personnes"] / (c["annees_personnes"] + k)
    c["frequence_lissee"] = (c["Z"] * c["frequence_brute"].fillna(0)
                             + (1 - c["Z"]) * c["frequence_portefeuille"])
    c["cout_moyen_lisse"] = (c["Z"] * c["cout_moyen_brut"].fillna(c["cout_moyen_portefeuille"])
                             + (1 - c["Z"]) * c["cout_moyen_portefeuille"])
    c["prime_pure"] = c["frequence_lissee"] * c["cout_moyen_lisse"]

    synthese = (c.groupby(cellule, dropna=False)
                  .agg(annees_personnes=("annees_personnes", "first"),
                       prime_pure=("prime_pure", "sum"),
                       prime_pure_brute=("rm", "sum"),
                       Z_moyen=("Z", "mean"))
                  .reset_index())
    synthese["prime_pure_brute"] = (synthese["prime_pure_brute"]
                                    / synthese["annees_personnes"].replace(0, np.nan))
    synthese = synthese.sort_values("prime_pure", ascending=False).reset_index(drop=True)

    return {
        "cellules": c,
        "synthese": synthese,
        "synthese_affichee": synthese[synthese["annees_personnes"] >= seuil_affichage]
                             .reset_index(drop=True),
        "portefeuille": portf,
        "parametres": {"k": k, "cellule": cellule, "seuil_affichage": seuil_affichage,
                       "annees": sorted(int(a) for a in df["annee_paiement"].unique()),
                       "annees_personnes_totales": py_tot},
    }


def tarifer(tarif, details=False, **profil):
    """
    Prime pure pour un profil, décrit par tout ou partie des colonnes de la
    cellule tarifaire :

        tarifer(tarif, composition_familiale="COUPLE", intitule_gamme="CONFORT")

    Si le profil ne précise pas toutes les colonnes (ici le segment), la
    prime est la moyenne des cellules correspondantes, pondérée par les
    années-personnes. Sans cellule correspondante, la prime du portefeuille
    est renvoyée avec un message.
    """
    cel = tarif["cellules"]
    cellule = tarif["parametres"]["cellule"]
    inconnues = set(profil) - set(cellule)
    if inconnues:
        raise ValueError(f"Critères inconnus : {sorted(inconnues)}. "
                         f"Critères possibles : {cellule}")
    crit = {k: str(v).strip().upper() for k, v in profil.items()}

    sub = cel
    for k, v in crit.items():
        sub = sub[sub[k] == v]
    sub = sub[sub["annees_personnes"] > 0]

    if sub.empty:
        p = tarif["portefeuille"]
        valeurs = {k: sorted(cel[k].unique()) for k in crit}
        res = {"prime_pure": float(p["prime_pure_portefeuille"].sum()),
               "niveau": "portefeuille",
               "message": f"aucune cellule pour {crit}. Valeurs possibles : {valeurs}"}
        d = p.rename(columns={"prime_pure_portefeuille": "prime_pure"})
    else:
        w = sub["annees_personnes"]
        fam = sub["famille_actes"]
        d = pd.DataFrame({
            "frequence_lissee": (sub["frequence_lissee"] * w).groupby(fam).sum()
                                / w.groupby(fam).sum(),
            "cout_moyen_lisse": (sub["cout_moyen_lisse"] * w).groupby(fam).sum()
                                / w.groupby(fam).sum(),
            "Z": (sub["Z"] * w).groupby(fam).sum() / w.groupby(fam).sum(),
            "prime_pure": (sub["prime_pure"] * w).groupby(fam).sum() / w.groupby(fam).sum(),
        }).reset_index()
        n_cel = sub.drop_duplicates(cellule).shape[0]
        py = float(sub.drop_duplicates(cellule)["annees_personnes"].sum())
        res = {"prime_pure": float(d["prime_pure"].sum()),
               "niveau": "cellule exacte" if n_cel == 1 else f"moyenne de {n_cel} cellules",
               "profil": crit, "annees_personnes": py}
    if details:
        cols = [c for c in ["famille_actes", "frequence_lissee", "cout_moyen_lisse",
                            "Z", "prime_pure"] if c in d.columns]
        res["details"] = d[cols].sort_values("prime_pure", ascending=False) \
                                .reset_index(drop=True)
    return res


def projeter_tarif(tarif, projection_familles, horizon=1):
    """
    Applique à chaque famille d'actes ses taux de fréquence et de coût issus
    de la projection Fréquence × Coût (axe famille_actes).
    """
    c = tarif["cellules"].copy()
    if projection_familles is None or projection_familles.empty:
        return c
    t = projection_familles[["famille_actes", "taux_frequence", "taux_cout"]]
    c = c.merge(t, on="famille_actes", how="left")
    c[["taux_frequence", "taux_cout"]] = c[["taux_frequence", "taux_cout"]].fillna(1.0)
    c["frequence_projetee"] = c["frequence_lissee"] * c["taux_frequence"] ** horizon
    c["cout_moyen_projete"] = c["cout_moyen_lisse"] * c["taux_cout"] ** horizon
    c["prime_pure_projetee"] = c["frequence_projetee"] * c["cout_moyen_projete"]
    return c
