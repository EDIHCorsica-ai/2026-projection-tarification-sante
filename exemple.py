"""
Exemple complet sur les données fictives.

    python simulate_data.py     # crée ./data (une seule fois)
    python exemple.py           # analyse ./data et écrit resultats.xlsx
"""

from pathlib import Path

import pandas as pd

import actuariat_sante as acs

pd.set_option("display.width", 160)
pd.set_option("display.max_columns", 12)
pd.set_option("display.float_format", lambda v: f"{v:,.2f}")

DOSSIER = Path("data")
if not DOSSIER.exists():
    raise SystemExit("Dossier ./data introuvable : lancez d'abord  python simulate_data.py")

# 1. Chargement -------------------------------------------------------------
donnees = acs.charger_dossier(DOSSIER)

# 2. Analyse complète -------------------------------------------------------
res = acs.analyser(donnees)
base = res["annee_base"]

# 3. Quelques résultats -----------------------------------------------------
print("\n=== RM par personne protégée, vue paiement ===")
print("(rm_par_pp_base12 = ancien calcul : sous-estime l'année incomplète)")
print(res["statistiques"]["paiement"][["annee", "rm", "n_mois_observes",
                                       "rm_par_pp", "rm_par_pp_base12"]])

print("\n=== Ultimes par année de soin (chain-ladder) ===")
u = res["ultimes"][["annee_soin", "mois_soin_survenus", "rm_paye_a_date",
                    "rm_ibnr", "rm_ultime"]]
print(u)

# Les données étant simulées, on connaît le vrai montant : on peut vérifier
# la qualité de l'estimation (impossible sur des données réelles).
verite = DOSSIER / "verite_terrain.csv"
if verite.exists():
    v = pd.read_csv(verite)
    m = res["ultimes"].merge(v, on="annee_soin", suffixes=("", "_v"))
    m["ecart_estimation"] = (m["rm_ultime_mois_survenus"]
                             / m["rm_vrai_mois_survenus"] - 1).map("{:+.2%}".format)
    print("\n=== Contrôle par rapport à la vérité simulée (mois de soin survenus) ===")
    print(m[["annee_soin", "rm_ultime_mois_survenus", "rm_vrai_mois_survenus",
             "ecart_estimation"]])

print(f"\n=== Projections {base + 1}-{base + 2} par famille d'actes "
      f"(Fréquence × Coût) ===")
p = res["projections"]["freq_cout"]["famille_actes"]
print(p[["famille_actes", "rm_base", "taux_frequence", "taux_cout",
         f"rm_{base + 1}", f"rm_{base + 2}"]])

# 4. Tarificateur -----------------------------------------------------------
print("\n=== Prime pure pour un couple en gamme CONFORT ===")
t = acs.tarifer(res["tarif"], composition_familiale="COUPLE",
               intitule_gamme="CONFORT", details=True)
print(f"{t['prime_pure']:,.2f} € par personne et par an ({t['niveau']})")
print(t["details"])

print("\n=== Synthèse du tarif par cellule ===")
print(res["tarif"]["synthese_affichee"])

# 5. Export -----------------------------------------------------------------
acs.exporter_excel(res, "resultats.xlsx")
