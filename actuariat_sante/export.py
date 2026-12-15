"""Export des résultats dans un classeur Excel lisible (une feuille par thème)."""

from pathlib import Path

import numpy as np
import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from .projections import PORTEFEUILLE

BLEU = "305496"


def _titre(ws, ligne, texte, largeur=8):
    c = ws.cell(row=ligne, column=1, value=texte)
    c.font = Font(bold=True, color="FFFFFF", size=12)
    c.fill = PatternFill("solid", start_color=BLEU)
    ws.merge_cells(start_row=ligne, start_column=1, end_row=ligne, end_column=largeur)
    return ligne + 2


def _sous_titre(ws, ligne, texte):
    c = ws.cell(row=ligne, column=1, value=texte)
    c.font = Font(bold=True, color=BLEU, size=11)
    return ligne + 1


def _note(ws, ligne, texte):
    ws.cell(row=ligne, column=1, value=texte).font = Font(italic=True, size=9,
                                                          color="7F7F7F")
    return ligne + 1


def _tableau(ws, ligne, df):
    if df is None or df.empty:
        ws.cell(row=ligne, column=1, value="(aucune donnée)").font = Font(italic=True)
        return ligne + 2
    for j, col in enumerate(df.columns, start=1):
        c = ws.cell(row=ligne, column=j, value=str(col))
        c.font = Font(bold=True)
        c.fill = PatternFill("solid", start_color="D9E1F2")
        c.alignment = Alignment(horizontal="center", wrap_text=True)
    for i, row in enumerate(df.itertuples(index=False), start=ligne + 1):
        for j, v in enumerate(row, start=1):
            if isinstance(v, (np.integer,)):
                v = int(v)
            elif isinstance(v, (np.floating, float)):
                v = None if not np.isfinite(v) else float(v)
            elif v is pd.NA or v is None:
                v = None
            elif not isinstance(v, (int, str, bool)):
                v = str(v)
            c = ws.cell(row=i, column=j, value=v)
            if isinstance(v, float):
                c.number_format = "0.000" if abs(v) < 10 else "#,##0"
    return ligne + len(df) + 2


def _largeurs(ws, n=30, largeur=16):
    for i in range(1, n + 1):
        ws.column_dimensions[get_column_letter(i)].width = largeur
    ws.freeze_panes = "A3"


def exporter_excel(res, chemin="resultats.xlsx"):
    wb = Workbook()
    wb.remove(wb.active)
    sommaire = []
    base = res["annee_base"]

    # --- STATISTIQUES ---
    ws = wb.create_sheet("STATISTIQUES")
    l = _titre(ws, 1, "Statistiques annuelles")
    l = _sous_titre(ws, l, "Vue année de paiement")
    l = _note(ws, l, "rm_par_pp = RM / exposition en années-personnes : taux annuel, "
                     "comparable même pour une année incomplète. rm_par_pp_base12 = "
                     "ancien calcul (RM / effectif moyen), pour comparaison.")
    l = _tableau(ws, l, res["statistiques"]["paiement"])
    l = _sous_titre(ws, l, "Vue année de soin (montants payés à date)")
    l = _note(ws, l, "La dernière année de soin n'est pas entièrement réglée : "
                     "voir la feuille PROVISIONNEMENT pour l'ultime.")
    l = _tableau(ws, l, res["statistiques"]["soin"])
    for axe, d in res["statistiques"]["par_axe"].items():
        l = _sous_titre(ws, l, f"RM par année de paiement et {axe}")
        l = _tableau(ws, l, d["rm"])
        l = _sous_titre(ws, l, f"RM/PP annualisé par année de paiement et {axe}")
        if not d["exposition_ventilee"]:
            l = _note(ws, l, "Pas d'effectif par modalité : RM de la modalité rapporté "
                             "à l'exposition de tout le portefeuille.")
        l = _tableau(ws, l, d["rm_par_pp"])
    _largeurs(ws)
    sommaire.append(("STATISTIQUES", "Totaux annuels (2 vues), RM/PP annualisé, "
                                     "ventilations par axe"))

    # --- PROVISIONNEMENT ---
    ws = wb.create_sheet("PROVISIONNEMENT")
    u = res["ultimes"]
    a_ar, m_ar = u.attrs["date_arrete"]
    l = _titre(ws, 1, f"Ultimes par année de soin — chain-ladder mensuel "
                      f"(arrêté {a_ar}-{m_ar:02d})")
    l = _note(ws, l, "rm_ultime_mois_survenus : mois de soin déjà survenus, développés par "
                     "chain-ladder. part_saisonniere : part de l'année représentée par ces "
                     "mois (années complètes). rm_ultime = ultime des mois survenus / part.")
    l = _tableau(ws, l, u)
    l = _sous_titre(ws, l, "Facteurs de passage (délai d -> d+1, en mois)")
    f = pd.DataFrame({"delai_mois": list(u.attrs["facteurs"]),
                      "facteur": list(u.attrs["facteurs"].values())})
    l = _tableau(ws, l, f)
    _largeurs(ws)
    sommaire.append(("PROVISIONNEMENT", "Payé, IBNR et ultime par année de soin, "
                                        "facteurs de développement"))

    # --- PROJECTIONS ---
    ws = wb.create_sheet("PROJECTIONS")
    l = _titre(ws, 1, f"Projections {base + 1} et {base + 2} — base {base} développée")
    l = _note(ws, l, "Vue année de soin, à effectifs constants. Fréquence × Coût : "
                     "taux = moyenne géométrique des 3 derniers taux annuels.")
    for m, lib in (("freq_cout", "Fréquence × Coût moyen"), ("yoy", "YoY sur RM/PP")):
        for axe, p in res["projections"][m].items():
            titre = "portefeuille entier" if axe == PORTEFEUILLE else f"par {axe}"
            l = _sous_titre(ws, l, f"{lib} — {titre}")
            l = _tableau(ws, l, p)
    l = _sous_titre(ws, l, f"Contrôle : somme des projections par groupe vs portefeuille "
                           f"({base + 1})")
    l = _note(ws, l, "Un écart traduit un effet de structure (chaque groupe a son taux), "
                     "pas une erreur. Un écart fort signale des groupes trop petits.")
    l = _tableau(ws, l, res["controles"])
    l = _sous_titre(ws, l, "Historique développé — portefeuille")
    l = _tableau(ws, l, res["historique"][PORTEFEUILLE])
    _largeurs(ws)
    sommaire.append(("PROJECTIONS", "N+1 / N+2 par Fréquence × Coût et YoY, par axe, "
                                    "contrôle des totaux"))

    # --- TARIF ---
    t = res.get("tarif")
    if t:
        ws = wb.create_sheet("TARIF")
        p = t["parametres"]
        l = _titre(ws, 1, "Tarificateur — Fréquence × Coût avec crédibilité de Bühlmann")
        l = _note(ws, l, f"Z = années-personnes / (années-personnes + {p['k']}). "
                         f"Prime pure = fréquence lissée × coût moyen lissé, sommée sur les "
                         f"familles d'actes. Années : {p['annees']}.")
        l = _sous_titre(ws, l, f"Synthèse par cellule (≥ {p['seuil_affichage']} "
                               f"années-personnes)")
        l = _tableau(ws, l, t["synthese_affichee"])
        l = _sous_titre(ws, l, "Détail cellule × famille d'actes")
        l = _tableau(ws, l, t["cellules"])
        if "cellules_projetees" in t:
            l = _sous_titre(ws, l, "Détail projeté à N+1")
            l = _tableau(ws, l, t["cellules_projetees"])
        _largeurs(ws)
        sommaire.append(("TARIF", "Prime pure par cellule (" + " × ".join(p["cellule"])
                                  + "), détail par famille d'actes, version projetée"))

    # --- EXPOSITION ---
    ws = wb.create_sheet("EXPOSITION")
    l = _titre(ws, 1, "Exposition par année")
    e = (res["exposition"].groupby("annee")
           .agg(effectif_moyen=("effectif_moyen", "sum"),
                exposition_pa=("exposition_pa", "sum"),
                n_mois_observes=("n_mois_observes", "max")).reset_index())
    l = _tableau(ws, l, e)
    _largeurs(ws)
    sommaire.append(("EXPOSITION", "Effectif moyen, années-personnes et mois chargés"))

    # --- SOMMAIRE ---
    ws = wb.create_sheet("SOMMAIRE", 0)
    ws.append(["Feuille", "Contenu"])
    for c in ws[1]:
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", start_color=BLEU)
    for r in sommaire:
        ws.append(list(r))
    ws.column_dimensions["A"].width = 20
    ws.column_dimensions["B"].width = 90

    chemin = Path(chemin)
    wb.save(chemin)
    print(f"[export] {len(wb.sheetnames)} feuilles -> {chemin}")
    return chemin
