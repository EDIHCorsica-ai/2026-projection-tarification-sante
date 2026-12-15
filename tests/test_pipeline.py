"""
Tests de bout en bout sur un petit jeu simulé.   Lancer :  pytest -q
"""

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

RACINE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE))

import actuariat_sante as acs  # noqa: E402
import simulate_data as sim  # noqa: E402


@pytest.fixture(scope="module")
def resultats(tmp_path_factory):
    dossier = tmp_path_factory.mktemp("data")
    prest, eff, verite = sim.simuler((2023, 1), (2026, 6), seed=1)
    sim.ecrire(prest, eff, verite, dossier, csv=True)  # CSV : plus rapide
    donnees = acs.charger_dossier(dossier)
    return acs.analyser(donnees, verbeux=False), verite, dossier


def test_exposition_annualise_annee_incomplete(resultats):
    res, _, _ = resultats
    s = res["statistiques"]["paiement"].set_index("annee")
    assert s.loc[2026, "n_mois_observes"] == 6
    # Le RM/PP annualisé de l'année incomplète reste du même ordre que l'année
    # précédente ; l'ancien calcul le divisait environ par deux.
    assert 0.9 < s.loc[2026, "rm_par_pp"] / s.loc[2025, "rm_par_pp"] < 1.2
    assert s.loc[2026, "rm_par_pp_base12"] < 0.6 * s.loc[2026, "rm_par_pp"]
    assert np.isclose(s.loc[2025, "rm_par_pp"], s.loc[2025, "rm_par_pp_base12"])


def test_chain_ladder_proche_de_la_verite(resultats):
    res, verite, _ = resultats
    m = res["ultimes"].merge(verite, on="annee_soin")
    ecart = m["rm_ultime_mois_survenus"] / m["rm_vrai_mois_survenus"] - 1
    assert (ecart.abs() < 0.03).all(), ecart.tolist()


def test_ultimes_par_groupe_somment_au_global(resultats):
    res, _, dossier = resultats
    prest = res["donnees"]["prestations"]
    g = acs.ultimes(prest, axe="segment").groupby("annee_soin")["rm_ultime"].sum()
    tot = res["ultimes"].set_index("annee_soin")["rm_ultime"]
    assert np.allclose(g.sort_index(), tot.sort_index(), rtol=1e-9)


def test_projections_coherentes(resultats):
    res, _, _ = resultats
    base = res["annee_base"]
    for methode in ("yoy", "freq_cout"):
        p = res["projections"][methode]["PORTEFEUILLE"].iloc[0]
        # croissance simulée d'environ 4 % par an
        assert 1.0 < p["taux_annuel"] < 1.08
        assert p[f"rm_{base + 2}"] > p[f"rm_{base + 1}"] > p["rm_base"]
    assert (res["controles"]["ecart_relatif"].abs() < 0.03).all()


def test_tarificateur(resultats):
    res, _, _ = resultats
    t = res["tarif"]
    assert t["cellules"]["Z"].between(0, 1).all()
    exacte = acs.tarifer(t, composition_familiale="COUPLE", segment="INDIVIDUEL",
                         intitule_gamme="PREMIUM")
    assert exacte["niveau"] == "cellule exacte" and exacte["prime_pure"] > 0
    basse = acs.tarifer(t, composition_familiale="COUPLE", segment="INDIVIDUEL",
                        intitule_gamme="ESSENTIEL")
    assert basse["prime_pure"] < exacte["prime_pure"]  # garanties moindres
    moyenne = acs.tarifer(t, composition_familiale="COUPLE", intitule_gamme="CONFORT")
    assert moyenne["niveau"].startswith("moyenne de")
    assert acs.tarifer(t, intitule_gamme="INCONNUE")["niveau"] == "portefeuille"
    with pytest.raises(ValueError):
        acs.tarifer(t, couleur="BLEU")


def test_export_excel(resultats, tmp_path):
    res, _, _ = resultats
    fp = acs.exporter_excel(res, tmp_path / "r.xlsx")
    feuilles = pd.ExcelFile(fp).sheet_names
    assert feuilles[0] == "SOMMAIRE"
    assert {"STATISTIQUES", "PROVISIONNEMENT", "PROJECTIONS", "TARIF"} <= set(feuilles)
