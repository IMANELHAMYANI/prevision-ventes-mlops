"""J4 : surveillance de la derive (PSI, KS) et regles du cycle hebdomadaire."""
import numpy as np
import pandas as pd

from src import derive
from src.reentrainement import resume

SEUILS = {"psi_attention": 0.10, "psi_alerte": 0.20}


def test_psi_nul_si_meme_distribution():
    rng = np.random.default_rng(0)
    assert derive.psi(rng.normal(size=5000), rng.normal(size=5000)) < 0.02


def test_psi_eleve_si_la_distribution_se_deplace():
    rng = np.random.default_rng(1)
    assert derive.psi(rng.normal(size=5000), rng.normal(1.0, 1, size=5000)) > 0.20


def test_psi_variable_discrete():
    ref = np.array([7] * 95 + [6] * 5)                 # jours d'ouverture : presque toujours 7
    assert derive.psi(ref, ref) < 1e-6
    assert derive.psi(ref, np.array([7] * 50 + [6] * 50)) > 0.20


def test_mesurer_signale_la_variable_en_derive():
    rng = np.random.default_rng(2)
    ref = pd.DataFrame({"stable": rng.normal(size=3000), "deplacee": rng.normal(size=3000)})
    nouv = pd.DataFrame({"stable": rng.normal(size=1000), "deplacee": rng.normal(2, 1, size=1000)})
    r = derive.mesurer(ref, nouv, ["stable", "deplacee", "absente"], SEUILS)
    assert r["en_derive"] == ["deplacee"] and r["alerte"]
    assert {l["variable"] for l in r["variables"]} == {"stable", "deplacee"}   # variable absente ignoree


def test_variables_de_contexte_sans_alerte():
    rng = np.random.default_rng(3)
    ref = pd.DataFrame({"ventes": rng.normal(size=3000), "pluie": rng.normal(size=3000)})
    nouv = pd.DataFrame({"ventes": rng.normal(size=1000), "pluie": rng.normal(3, 1, size=1000)})
    r = derive.mesurer(ref, nouv, ["ventes"], SEUILS, contexte=["pluie"])
    assert not r["alerte"] and r["contexte_en_derive"] == ["pluie"] and r["psi_max"] < 0.1


def test_resume_d_un_cycle_refuse():
    rapport = {"aujourdhui": "2017-06-26", "semaine_nouvelle": "2017-06-19", "statut": "refuse",
               "champion": {"version": "3"}, "nouveau_challenger": {"version": "5"},
               "controle": {"comparaison": True, "challenger": {"version": "4", "commande": {"cout_total_mad": 110},
                                                                "prevision": {"wape": 0.08}},
                            "champion": {"commande": {"cout_total_mad": 100}, "prevision": {"wape": 0.07}},
                            "raisons_refus": ["cout plus eleve"]},
               "derive": {"psi_max": 0.05, "alerte": False}}
    l = resume(rapport)
    assert (l["champion_avant"], l["champion_apres"], l["challenger_compare"], l["nouveau_challenger"]) == ("3", "3", "4", "5")
    assert l["raisons"] == "cout plus eleve"


def test_mesures_d_equite():
    from src.equite import biais, taux_invendus, taux_rupture, wape
    y, p = [100, 100], [90, 120]
    assert wape(y, p) == 0.15 and abs(biais(y, p) - 0.05) < 1e-12
    assert taux_rupture(y, p) == 0.05 and taux_invendus(y, p) == 0.10
