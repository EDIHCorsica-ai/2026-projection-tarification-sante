"""
Exposition en années-personnes.

Problème traité : si la dernière année ne compte que 6 mois de prestations,
diviser le RM de ces 6 mois par l'effectif moyen sur 12 mois sous-estime le
RM par personne protégée (RM/PP) de moitié.

On calcule donc deux grandeurs par année :
  effectif_moyen : effectif moyen sur les mois observés (≈ exposition d'une
                   année pleine) ;
  exposition_pa  : effectif_moyen × n_mois_observés / 12, en années-personnes.

RM observé / exposition_pa est un taux ANNUEL, comparable d'une année à
l'autre même quand la dernière est incomplète. Pour une année pleine, les
deux grandeurs sont égales.
"""

import warnings

import numpy as np
import pandas as pd

from .chargement import MOIS_FR

EXPO = "exposition_pa"
AXES_EFFECTIFS = ["code_option", "qualite", "age", "composition_familiale",
                  "intitule_gamme", "segment"]


def mois_observes_par_annee(prest):
    """{annee_paiement: nombre de mois de paiement chargés}."""
    sub = prest[["annee_paiement", "mois_paiement"]].dropna()
    return {int(a): int(n) for a, n in sub.groupby("annee_paiement")["mois_paiement"]
            .nunique().items()}


def table_exposition(eff, mois_par_annee):
    """
    Une ligne par (annee, option, qualité, âge, composition, gamme, segment)
    avec effectif_moyen, exposition_pa et n_mois_observes.
    """
    df = eff.copy()

    def n_mois(a):
        if pd.isna(a):
            return 12
        return int(np.clip(mois_par_annee.get(int(a), 12), 1, 12))

    df["n_mois_observes"] = df["annee"].map(n_mois)
    mat = df[MOIS_FR].to_numpy(dtype=float)
    masque = np.arange(12)[None, :] < df["n_mois_observes"].to_numpy()[:, None]
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", category=RuntimeWarning)
        df["effectif_moyen"] = np.nanmean(np.where(masque, mat, np.nan), axis=1)
    df["effectif_moyen"] = df["effectif_moyen"].fillna(0.0)
    df[EXPO] = df["effectif_moyen"] * df["n_mois_observes"] / 12.0

    cles = ["annee"] + [c for c in AXES_EFFECTIFS if c in df.columns]
    return (df.groupby(cles, dropna=False)
              .agg(effectif_moyen=("effectif_moyen", "sum"),
                   exposition_pa=(EXPO, "sum"),
                   n_mois_observes=("n_mois_observes", "max"))
              .reset_index())


def exposition_par(expo, axe=None):
    """
    Exposition par année (et par axe si l'axe existe côté effectifs).

    Retourne (DataFrame, ventilee). ventilee vaut False quand l'axe n'existe
    pas côté effectifs (cas de famille_actes : une famille d'actes n'a pas
    d'effectif propre). On renvoie alors l'exposition globale, et l'appelant
    doit le signaler.
    """
    if axe is not None and axe in expo.columns:
        cles, ventilee = ["annee", axe], True
    else:
        cles, ventilee = ["annee"], axe is None
    out = (expo.groupby(cles, dropna=False)
               .agg(effectif_moyen=("effectif_moyen", "sum"),
                    exposition_pa=(EXPO, "sum"),
                    n_mois_observes=("n_mois_observes", "max"))
               .reset_index())
    return out, ventilee
