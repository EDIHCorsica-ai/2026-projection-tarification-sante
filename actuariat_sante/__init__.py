"""
actuariat_sante — outil de démonstration pour l'analyse d'un portefeuille de
complémentaire santé : exposition, statistiques, provisionnement
(chain-ladder), projections et tarification.

Utilisation minimale :

    import actuariat_sante as acs
    donnees = acs.charger_dossier("data")
    res = acs.analyser(donnees)
    acs.exporter_excel(res, "resultats.xlsx")
    acs.tarifer(res["tarif"], composition_familiale="COUPLE", intitule_gamme="CONFORT")
"""

from .analyse import analyser
from .chargement import charger_donnees, charger_dossier
from .export import exporter_excel
from .projections import historique, projeter
from .provisionnement import ultimes
from .tarification import table_tarif, tarifer

__all__ = ["charger_donnees", "charger_dossier", "analyser", "exporter_excel",
           "tarifer", "table_tarif", "ultimes", "historique", "projeter"]
__version__ = "0.1.0"
