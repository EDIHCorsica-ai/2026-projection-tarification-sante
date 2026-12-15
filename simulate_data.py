"""
============================================================================
 Générateur de données FICTIVES pour l'outil de démonstration
============================================================================
 Produit, dans le dossier de sortie (par défaut ./data) :

   prestations/Prestations_AAAA_MM.xlsx  un fichier par mois de paiement
   effectifs/Effectifs_AAAA.xlsx         un fichier par année (effectifs
                                         mensuels, ligne de titre au-dessus
                                         des en-têtes)
   table_options.xlsx                    correspondance options -> gamme /
                                         segment et libellé risque -> famille
   verite_terrain.csv                    RM « vrai » par année de soin, connu
                                         ici parce que les données sont
                                         simulées : sert à vérifier le
                                         chain-ladder

 Toutes les valeurs sont tirées au hasard à partir de paramètres inventés.
 Elles ne décrivent aucune mutuelle réelle.

 Usage :
     python simulate_data.py                      # jeu par défaut
     python simulate_data.py --fin 2026-06 --seed 7 --sortie data
     python simulate_data.py --csv                # CSV au lieu d'Excel
============================================================================
"""

import argparse
from pathlib import Path

import numpy as np
import pandas as pd

MOIS_FR = ["janvier", "fevrier", "mars", "avril", "mai", "juin", "juillet",
           "aout", "septembre", "octobre", "novembre", "decembre"]

# ----------------------------------------------------------------------------
# Paramètres du portefeuille fictif
# ----------------------------------------------------------------------------

OPTIONS = pd.DataFrame(
    [("OPT01", "ESSENTIEL", "INDIVIDUEL"),
     ("OPT02", "CONFORT", "INDIVIDUEL"),
     ("OPT03", "PREMIUM", "INDIVIDUEL"),
     ("OPT04", "ESSENTIEL", "COLLECTIF"),
     ("OPT05", "CONFORT", "COLLECTIF")],
    columns=["Code option", "Intitulé de gamme", "Segment"])

# Multiplicateur du taux de prise en charge mutuelle selon la gamme
NIVEAU_GAMME = {"ESSENTIEL": 0.75, "CONFORT": 1.0, "PREMIUM": 1.25}

# Croissance annuelle des effectifs par option
CROISSANCE_EFFECTIFS = {"OPT01": -0.02, "OPT02": 0.03, "OPT03": 0.05,
                        "OPT04": 0.01, "OPT05": 0.04}

# libellé risque, famille d'actes, code, fréquence annuelle par personne,
# prix moyen d'un acte (€), taux de remboursement RO, taux de prise en charge
# mutuelle du reste (gamme CONFORT), profil de règlement
RISQUES = [
    ("CONSULTATION GENERALISTE", "SOINS COURANTS", 101, 3.5, 30.0, 0.70, 0.90, "rapide"),
    ("CONSULTATION SPECIALISTE", "SOINS COURANTS", 102, 1.4, 55.0, 0.60, 0.80, "rapide"),
    ("PHARMACIE", "PHARMACIE", 201, 7.0, 20.0, 0.65, 0.60, "rapide"),
    ("HOSPITALISATION", "HOSPITALISATION", 301, 0.12, 950.0, 0.80, 0.55, "lent"),
    ("SOINS DENTAIRES", "DENTAIRE", 401, 0.8, 110.0, 0.45, 0.50, "rapide"),
    ("PROTHESE DENTAIRE", "DENTAIRE", 402, 0.08, 750.0, 0.15, 0.45, "lent"),
    ("OPTIQUE", "OPTIQUE", 501, 0.22, 380.0, 0.05, 0.60, "rapide"),
]

# Part du montant d'un mois de soin réglée d mois plus tard (d = 0..8)
PROFILS_REGLEMENT = {
    "rapide": np.array([0.30, 0.32, 0.16, 0.09, 0.05, 0.035, 0.02, 0.015, 0.01]),
    "lent": np.array([0.10, 0.25, 0.20, 0.15, 0.10, 0.08, 0.05, 0.04, 0.03]),
}
DELAI_MAX = 8

# Saisonnalité des soins (creux d'août, pic d'hiver)
SAISON = np.array([1.10, 1.05, 1.05, 1.00, 0.98, 0.97,
                   0.88, 0.75, 1.00, 1.05, 1.07, 1.10])

INFLATION_COUT = 0.03      # hausse annuelle du coût moyen d'un acte
TENDANCE_FREQUENCE = 0.01  # hausse annuelle du recours aux soins

# Âges représentatifs de l'assuré principal selon la composition familiale
AGES_ASSURE = {"ISOLE": [25, 45, 70], "COUPLE": [35, 55, 72],
               "FAMILLE": [32, 40, 48]}


def facteur_age(age):
    """Recours aux soins croissant avec l'âge (forme inventée)."""
    return 0.55 + (np.asarray(age, dtype=float) / 45.0) ** 1.6


def construire_population(rng):
    """Une ligne par (option, composition, qualité, âge) avec un effectif initial."""
    lignes = []
    for opt in OPTIONS["Code option"]:
        collectif = OPTIONS.set_index("Code option").loc[opt, "Segment"] == "COLLECTIF"
        for compo, ages in AGES_ASSURE.items():
            for age in ages:
                if collectif and age >= 70:
                    continue  # peu de retraités dans les contrats collectifs fictifs
                n0 = int(rng.integers(60, 600))
                membres = [("ASSURE", age)]
                if compo in ("COUPLE", "FAMILLE"):
                    membres.append(("CONJOINT", age - 2))
                if compo == "FAMILLE":
                    membres.append(("ENFANT", 9))
                for qualite, a in membres:
                    mult = 1.6 if qualite == "ENFANT" else 1.0  # 1,6 enfant par famille
                    lignes.append({"code_option": opt, "composition_familiale": compo,
                                   "qualite": qualite, "age": a,
                                   "effectif_initial": n0 * mult})
    return pd.DataFrame(lignes)


def effectif_mensuel(pop, annee, mois, annee_debut, rng):
    """Effectif présent un mois donné (tendance + bruit léger)."""
    t = (annee - annee_debut) + (mois - 1) / 12.0
    g = pop["code_option"].map(CROISSANCE_EFFECTIFS).to_numpy()
    bruit = rng.normal(1.0, 0.01, len(pop))
    return np.round(pop["effectif_initial"].to_numpy() * (1 + g) ** t * bruit)


def mois_suivants(annee, mois, n):
    k = annee * 12 + (mois - 1) + n
    return k // 12, k % 12 + 1


def simuler(debut_paiement=(2023, 1), fin=(2026, 6), seed=42):
    rng = np.random.default_rng(seed)
    pop = construire_population(rng)
    annee_debut = debut_paiement[0]

    # Les soins commencent DELAI_MAX mois avant le premier paiement observé :
    # les premiers fichiers contiennent donc la queue de soins antérieurs,
    # comme dans un vrai historique.
    soin_debut = mois_suivants(debut_paiement[0], debut_paiement[1], -DELAI_MAX)

    gamme = pop["code_option"].map(OPTIONS.set_index("Code option")["Intitulé de gamme"])
    niveau = gamme.map(NIVEAU_GAMME).to_numpy()
    fac_age = facteur_age(pop["age"]) * np.where(pop["qualite"] == "ENFANT", 0.6, 1.0)

    effectifs = {}   # (annee, mois) -> array
    lignes = []
    verite = []

    k0 = soin_debut[0] * 12 + soin_debut[1] - 1
    k1 = fin[0] * 12 + fin[1] - 1  # dernier mois de soin = dernier mois de paiement
    for k in range(k0, k1 + 1):
        a_s, m_s = k // 12, k % 12 + 1
        eff = effectif_mensuel(pop, a_s, m_s, annee_debut, rng)
        effectifs[(a_s, m_s)] = eff
        t = (a_s - annee_debut) + (m_s - 1) / 12.0
        expo = eff / 12.0

        for lib, fam, code, freq, prix, t_ro, t_mut, profil in RISQUES:
            lam = expo * freq * fac_age * (1 + TENDANCE_FREQUENCE) ** t * SAISON[m_s - 1]
            n = rng.poisson(lam)
            if n.sum() == 0:
                continue
            cout_acte = prix * (1 + INFLATION_COUT) ** t
            # bruit sur le coût moyen, plus faible quand il y a beaucoup d'actes
            bruit = rng.lognormal(0.0, 0.25 / np.sqrt(np.maximum(n, 1)))
            dep = n * cout_acte * bruit
            ro = t_ro * dep
            rm = np.minimum(t_mut * niveau, 0.98) * (dep - ro)

            verite.append({"annee_soin": a_s, "mois_soin": m_s, "rm_vrai": float(rm.sum())})

            pattern = PROFILS_REGLEMENT[profil]
            actes_par_delai = rng.multinomial(n, pattern)  # (n_lignes, DELAI_MAX+1)
            for d in range(DELAI_MAX + 1):
                a_p, m_p = mois_suivants(a_s, m_s, d)
                if (a_p, m_p) < debut_paiement or (a_p, m_p) > fin:
                    continue
                nd = actes_par_delai[:, d]
                idx = np.nonzero(nd)[0]
                if len(idx) == 0:
                    continue
                part = nd[idx] / n[idx]
                for i, p, a in zip(idx, part, nd[idx]):
                    lignes.append((a_p, m_p, a_s, m_s, code, lib,
                                   pop.at[i, "code_option"], int(pop.at[i, "age"]),
                                   pop.at[i, "qualite"], pop.at[i, "composition_familiale"],
                                   round(dep[i] * p, 2), round(ro[i] * p, 2),
                                   round(rm[i] * p, 2), int(a)))

    prest = pd.DataFrame(lignes, columns=[
        "Année paiement", "Mois paiement", "Année soin", "Mois soin", "Code risque",
        "Libellé risque", "Code option", "Age", "Qualité", "Composition familiale",
        "Dépense", "Remboursement RO", "Remboursement mutuelle", "Nombre d'actes"])

    # Vérité terrain : RM total des mois de soin survenus, par année de soin,
    # et part déjà payée à la date d'arrêté. Les années antérieures au premier
    # fichier ne sont que partiellement simulées : on les écarte.
    v = (pd.DataFrame(verite).query("annee_soin >= @debut_paiement[0]")
           .groupby("annee_soin")
           .agg(rm_vrai_mois_survenus=("rm_vrai", "sum"),
                n_mois_soin_survenus=("mois_soin", "nunique"))
           .reset_index())
    paye = prest.groupby("Année soin")["Remboursement mutuelle"].sum()
    v["rm_paye_a_date"] = v["annee_soin"].map(paye).fillna(0.0)

    # Effectifs annuels au format « un mois par colonne »
    eff_par_annee = {}
    for annee in range(debut_paiement[0], fin[0] + 1):
        df = pop[["code_option", "qualite", "age", "composition_familiale"]].copy()
        df.insert(1, "annee", annee)
        for m, nom in enumerate(MOIS_FR, start=1):
            df[nom] = effectifs.get((annee, m), np.full(len(pop), np.nan))
        df.columns = ["Code option", "Année", "Qualité", "Age",
                      "Composition familiale"] + MOIS_FR
        eff_par_annee[annee] = df

    return prest, eff_par_annee, v


def ecrire(prest, eff_par_annee, verite, sortie, csv=False):
    sortie = Path(sortie)
    (sortie / "prestations").mkdir(parents=True, exist_ok=True)
    (sortie / "effectifs").mkdir(parents=True, exist_ok=True)
    ext = "csv" if csv else "xlsx"

    for (a, m), sub in prest.groupby(["Année paiement", "Mois paiement"]):
        fp = sortie / "prestations" / f"Prestations_{a}_{m:02d}.{ext}"
        if csv:
            sub.to_csv(fp, index=False, sep=";", decimal=",")
        else:
            sub.to_excel(fp, index=False)

    for annee, df in eff_par_annee.items():
        fp = sortie / "effectifs" / f"Effectifs_{annee}.{ext}"
        if csv:
            df.to_csv(fp, index=False, sep=";", decimal=",")
        else:
            # Une ligne de titre au-dessus des en-têtes, comme dans beaucoup
            # d'extractions de gestion : le chargeur lit avec header=1.
            with pd.ExcelWriter(fp) as xw:
                pd.DataFrame([[f"Effectifs mensuels {annee} — données fictives"]]
                             ).to_excel(xw, index=False, header=False, sheet_name="effectifs")
                df.to_excel(xw, index=False, startrow=1, sheet_name="effectifs")

    with pd.ExcelWriter(sortie / "table_options.xlsx") as xw:
        OPTIONS.to_excel(xw, index=False, sheet_name="options")
        fam = pd.DataFrame([(r[0], r[1]) for r in RISQUES],
                           columns=["Libellé risque", "Famille d'actes"])
        fam.to_excel(xw, index=False, sheet_name="familles")

    verite.to_csv(sortie / "verite_terrain.csv", index=False)


def _parse_mois(s):
    a, m = s.split("-")
    return int(a), int(m)


def main():
    p = argparse.ArgumentParser(description="Génère un jeu de données fictif.")
    p.add_argument("--debut", default="2023-01", help="premier mois de paiement (AAAA-MM)")
    p.add_argument("--fin", default="2026-06",
                   help="dernier mois de paiement (AAAA-MM). Une fin en cours d'année "
                        "permet de tester l'annualisation et la complétion de l'année.")
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--sortie", default="data")
    p.add_argument("--csv", action="store_true", help="écrire des CSV (; et ,) au lieu d'Excel")
    args = p.parse_args()

    prest, eff, v = simuler(_parse_mois(args.debut), _parse_mois(args.fin), args.seed)
    ecrire(prest, eff, v, args.sortie, csv=args.csv)
    print(f"{len(prest):,} lignes de prestations, "
          f"{prest.groupby(['Année paiement', 'Mois paiement']).ngroups} fichiers mensuels, "
          f"{len(eff)} fichiers d'effectifs -> {Path(args.sortie).resolve()}")


if __name__ == "__main__":
    main()
