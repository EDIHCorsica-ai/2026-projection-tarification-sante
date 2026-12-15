"""
Chargement et normalisation des fichiers sources.

Trois types de fichiers :
  - prestations : un fichier par mois de paiement (Excel ou CSV), une ligne
    par agrégat de remboursements ;
  - effectifs   : un fichier par année, un mois par colonne (janvier..décembre) ;
  - table d'options : correspondance code option -> gamme / segment, et
    libellé risque -> famille d'actes.

Les noms de colonnes sont normalisés (minuscules, sans accents, « _ » comme
séparateur) : « Remboursement mutuelle » devient remboursement_mutuelle.
"""

import glob
import re
import unicodedata
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

MOIS_FR = ["janvier", "fevrier", "mars", "avril", "mai", "juin", "juillet",
           "aout", "septembre", "octobre", "novembre", "decembre"]

COLONNES_NUMERIQUES_PRESTATIONS = [
    "annee_paiement", "mois_paiement", "annee_soin", "mois_soin", "age",
    "depense", "remboursement_ro", "remboursement_mutuelle", "nombre_d_actes"]

# Variantes de noms rencontrées dans les extractions -> nom canonique
ALIAS_PRESTATIONS = {
    "nb_actes": "nombre_d_actes",
    "nombre_actes": "nombre_d_actes",
    "rm": "remboursement_mutuelle",
    "ro": "remboursement_ro",
    "famille_d_actes": "libelle_risque",
}

ALIAS_OPTIONS = {"intitule_de_gamme": "intitule_gamme", "gamme": "intitule_gamme"}
ALIAS_FAMILLES = {"famille_d_actes": "famille_actes"}

COLONNES_TEXTE = ["code_option", "qualite", "composition_familiale", "libelle_risque"]


# ----------------------------------------------------------------------------
# Normalisation
# ----------------------------------------------------------------------------

def normaliser_nom_colonne(nom):
    s = unicodedata.normalize("NFD", str(nom).strip().lower())
    s = "".join(c for c in s if unicodedata.category(c) != "Mn")
    s = re.sub(r"[^0-9a-z]+", "_", s)
    return s.strip("_")


def normaliser_colonnes(df, alias=None):
    df = df.copy()
    df.columns = [normaliser_nom_colonne(c) for c in df.columns]
    for ancien, nouveau in (alias or {}).items():
        if ancien in df.columns:
            if nouveau in df.columns:
                warnings.warn(f"colonne '{ancien}' ignorée : '{nouveau}' existe déjà",
                              stacklevel=2)
                df = df.drop(columns=[ancien])
            else:
                df = df.rename(columns={ancien: nouveau})
    return df


def en_numerique(serie):
    """Convertit une colonne en nombres, y compris au format français (1 234,56)."""
    if serie.dtype.kind in "biufc":
        return serie
    x = (serie.astype(str)
              .str.replace(" ", "", regex=False)
              .str.replace("\xa0", "", regex=False)
              .str.replace(" ", "", regex=False)
              .str.replace(",", ".", regex=False))
    return pd.to_numeric(x, errors="coerce")


def normaliser_cle(serie):
    """Clé texte robuste pour les jointures : majuscules, espaces réduits."""
    return (serie.astype(str).str.strip().str.upper()
                 .str.replace(r"\s+", " ", regex=True))


def annee_mois_depuis_nom(nom_fichier):
    """Prestations_2025_09.xlsx -> (2025, 9) ; Effectifs_2025.xlsx -> (2025, None)."""
    m = re.search(r"(20\d{2})[_-](\d{1,2})(?!\d)", nom_fichier)
    if m and 1 <= int(m.group(2)) <= 12:
        return int(m.group(1)), int(m.group(2))
    m = re.search(r"(20\d{2})", nom_fichier)
    return (int(m.group(1)), None) if m else (None, None)


def _lire(fichier, header=0):
    """Lit toutes les feuilles d'un Excel, ou un CSV (séparateur deviné)."""
    fichier = Path(fichier)
    if fichier.suffix.lower() == ".csv":
        sep = ";" if ";" in fichier.open(encoding="utf-8-sig").readline() else ","
        dec = "," if sep == ";" else "."
        return [pd.read_csv(fichier, sep=sep, decimal=dec, header=header,
                            encoding="utf-8-sig")]
    feuilles = pd.read_excel(fichier, sheet_name=None, header=header)
    return [df for df in feuilles.values() if df is not None and not df.empty]


# ----------------------------------------------------------------------------
# Prestations
# ----------------------------------------------------------------------------

def charger_prestations(fichiers):
    morceaux = []
    for fp in fichiers:
        annee_f, mois_f = annee_mois_depuis_nom(Path(fp).name)
        for df in _lire(fp, header=0):
            df = normaliser_colonnes(df, ALIAS_PRESTATIONS)
            if "annee_paiement" in df.columns:  # lignes « Total » éventuelles
                df = df[df["annee_paiement"].astype(str).str.strip().str.lower() != "total"]
            for c in COLONNES_NUMERIQUES_PRESTATIONS:
                if c in df.columns:
                    df[c] = en_numerique(df[c])
            # Repli sur le nom de fichier si l'année ou le mois de paiement manquent
            if "annee_paiement" not in df.columns:
                df["annee_paiement"] = annee_f
            if "mois_paiement" not in df.columns:
                df["mois_paiement"] = mois_f
            df["annee_paiement"] = df["annee_paiement"].fillna(annee_f)
            df["mois_paiement"] = df["mois_paiement"].fillna(mois_f)
            df["fichier_source"] = Path(fp).name
            morceaux.append(df)
    if not morceaux:
        raise ValueError("Aucun fichier de prestations lisible.")

    df = pd.concat(morceaux, ignore_index=True)
    for c in ["depense", "remboursement_ro", "remboursement_mutuelle", "nombre_d_actes"]:
        if c not in df.columns:
            df[c] = 0.0
        df[c] = df[c].fillna(0.0)
    df["reste_a_charge"] = df["depense"] - df["remboursement_ro"] - df["remboursement_mutuelle"]
    for c in COLONNES_TEXTE:
        if c in df.columns:
            df[c] = normaliser_cle(df[c])
    return df


# ----------------------------------------------------------------------------
# Effectifs
# ----------------------------------------------------------------------------

def charger_effectifs(fichiers, header=1):
    """
    header=1 : la première ligne du fichier est un titre, les en-têtes sont
    sur la deuxième. Mettre header=0 si les en-têtes sont en première ligne.
    """
    morceaux = []
    for fp in fichiers:
        annee_f, _ = annee_mois_depuis_nom(Path(fp).name)
        h = 0 if Path(fp).suffix.lower() == ".csv" else header
        for df in _lire(fp, header=h):
            df = normaliser_colonnes(df)
            if "annee" not in df.columns or df["annee"].isna().all():
                df["annee"] = annee_f
            for c in ["annee", "age"] + MOIS_FR:
                if c in df.columns:
                    df[c] = en_numerique(df[c])
                elif c in MOIS_FR:
                    df[c] = np.nan
            morceaux.append(df)
    if not morceaux:
        raise ValueError("Aucun fichier d'effectifs lisible.")
    df = pd.concat(morceaux, ignore_index=True)
    for c in ["code_option", "qualite", "composition_familiale"]:
        if c in df.columns:
            df[c] = normaliser_cle(df[c])
    return df


# ----------------------------------------------------------------------------
# Table d'options
# ----------------------------------------------------------------------------

def charger_table_options(chemin, feuille_options="options", feuille_familles="familles"):
    feuilles = pd.read_excel(chemin, sheet_name=None)
    if feuille_options not in feuilles:
        raise ValueError(f"Feuille '{feuille_options}' introuvable dans {chemin}. "
                         f"Feuilles disponibles : {list(feuilles)}")
    opt = normaliser_colonnes(feuilles[feuille_options], ALIAS_OPTIONS)
    manquantes = {"code_option", "intitule_gamme", "segment"} - set(opt.columns)
    if manquantes:
        raise ValueError(f"Colonnes manquantes dans '{feuille_options}' : {manquantes}")
    opt = opt[["code_option", "intitule_gamme", "segment"]].copy()
    for c in opt.columns:
        opt[c] = normaliser_cle(opt[c])
    opt = opt.drop_duplicates("code_option")

    fam = None
    if feuille_familles in feuilles:
        fam = normaliser_colonnes(feuilles[feuille_familles], ALIAS_FAMILLES)
        if {"libelle_risque", "famille_actes"}.issubset(fam.columns):
            fam = fam[["libelle_risque", "famille_actes"]].dropna(subset=["libelle_risque"])
            for c in fam.columns:
                fam[c] = normaliser_cle(fam[c])
            fam = fam.drop_duplicates("libelle_risque")
        else:
            fam = None
    return {"options": opt, "familles": fam}


def enrichir(df, table, avec_familles=True):
    """Ajoute intitule_gamme et segment (via code_option), et famille_actes."""
    df = df.copy()
    if "code_option" in df.columns:
        m = df[["code_option"]].merge(table["options"], on="code_option", how="left")
        df["intitule_gamme"] = m["intitule_gamme"].fillna("NON_MAPPE").to_numpy()
        df["segment"] = m["segment"].fillna("NON_MAPPE").to_numpy()
    fam = table.get("familles")
    if avec_familles and fam is not None and "libelle_risque" in df.columns:
        m = df[["libelle_risque"]].merge(fam, on="libelle_risque", how="left")
        df["famille_actes"] = m["famille_actes"].fillna("NON_MAPPE").to_numpy()
    return df


# ----------------------------------------------------------------------------
# Point d'entrée
# ----------------------------------------------------------------------------

def charger_donnees(fichiers_prestations, fichiers_effectifs, chemin_table_options,
                    header_effectifs=1):
    """Charge les trois sources et applique la table d'options."""
    table = charger_table_options(chemin_table_options)
    prest = enrichir(charger_prestations(fichiers_prestations), table)
    eff = enrichir(charger_effectifs(fichiers_effectifs, header=header_effectifs),
                   table, avec_familles=False)

    n = len(prest)
    ok = (prest["intitule_gamme"] != "NON_MAPPE").sum()
    rm_tot = prest["remboursement_mutuelle"].sum()
    rm_ok = prest.loc[prest["intitule_gamme"] != "NON_MAPPE", "remboursement_mutuelle"].sum()
    print(f"[chargement] {len(fichiers_prestations)} fichiers prestations ({n:,} lignes), "
          f"{len(fichiers_effectifs)} fichiers effectifs ({len(eff):,} lignes)")
    print(f"[chargement] options reconnues : {100 * ok / max(n, 1):.1f} % des lignes, "
          f"{100 * rm_ok / max(rm_tot, 1):.1f} % du RM")
    return {"prestations": prest, "effectifs": eff, "table_options": table}


def charger_dossier(dossier, motif_prestations="prestations/Prestations_*",
                    motif_effectifs="effectifs/Effectifs_*",
                    table_options="table_options.xlsx", header_effectifs=1):
    """Raccourci : charge un dossier organisé comme celui de simulate_data.py."""
    dossier = Path(dossier)
    fp = sorted(glob.glob(str(dossier / motif_prestations)))
    fe = sorted(glob.glob(str(dossier / motif_effectifs)))
    if not fp:
        raise FileNotFoundError(f"Aucun fichier '{motif_prestations}' dans {dossier}")
    if not fe:
        raise FileNotFoundError(f"Aucun fichier '{motif_effectifs}' dans {dossier}")
    return charger_donnees(fp, fe, dossier / table_options, header_effectifs)
