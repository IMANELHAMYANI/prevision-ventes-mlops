"""Evalue la regle actuelle de l'enseigne : commander la moyenne des 4 dernieres semaines.

C'est la reference que tout modele doit battre. Deux versions :
  - regle_actuelle : la regle telle qu'appliquee aujourd'hui (moyenne brute des 4 semaines)
  - regle_corrigee : meme regle, mais en ventes par jour ouvert x jours ouverts de la semaine cible.
    Elle montre a elle seule ce que rapporte le traitement des fermetures.
Evaluation sur la periode de test (semaine >= test_debut), semaines entierement fermees exclues.
Sorties : reports/reference.json et reports/reference_par_rayon.csv
"""
import pandas as pd

from src.couts import charger_rayons, cout_mad, resumer, taux_usd_mad
from src.utils import PROCESSED, REPORTS, charger_params, ecrire_json, journal

log = journal("reference")


def predire_regles(df: pd.DataFrame, k: int) -> pd.DataFrame:
    df = df.sort_values(["store_nbr", "family", "semaine"]).copy()
    g = df.groupby(["store_nbr", "family"], sort=False)
    passe_ventes = g["ventes"].shift(1)
    passe_jours = g["n_jours_ouverts"].shift(1)
    cles = [df["store_nbr"], df["family"]]

    df["regle_actuelle"] = passe_ventes.groupby(cles).transform(
        lambda s: s.rolling(k, min_periods=1).mean())

    somme_ventes = passe_ventes.groupby(cles).transform(lambda s: s.rolling(k, min_periods=1).sum())
    somme_jours = passe_jours.groupby(cles).transform(lambda s: s.rolling(k, min_periods=1).sum())
    par_jour = (somme_ventes / somme_jours.where(somme_jours > 0)).fillna(0)
    df["regle_corrigee"] = par_jour * df["n_jours_ouverts"]
    return df


def main():
    p = charger_params()
    k = p["reference"]["nb_semaines"]
    test_debut = pd.Timestamp(p["decoupage"]["test_debut"])

    df = pd.read_parquet(PROCESSED / "hebdo.parquet")
    df = predire_regles(df, k)
    test = df[(df["semaine"] >= test_debut) & (df["n_jours_ouverts"] > 0)].dropna(subset=["regle_actuelle"])
    if test.empty:
        raise ValueError("Periode de test vide : verifier decoupage.test_debut dans params.yaml")

    taux = taux_usd_mad(p, test["semaine"].min(), test["semaine"].max() + pd.Timedelta(days=6))
    rayons = charger_rayons()
    stock = p["couts"]["cout_stockage_hebdo"]

    resultats, par_rayon = {}, []
    for regle in ["regle_actuelle", "regle_corrigee"]:
        d = cout_mad(test, regle, taux, stock, rayons)
        resultats[regle] = resumer(d, regle)
        pr = d.groupby("family").apply(
            lambda x: pd.Series(resumer(x, regle)), include_groups=False).reset_index()
        pr["regle"] = regle
        par_rayon.append(pr)
        log.info("%-15s WAPE %.4f | biais %+.4f | cout %s MAD sur %d semaines",
                 regle, resultats[regle]["wape"], resultats[regle]["biais"],
                 f"{resultats[regle]['cout_total_mad']:,.0f}", resultats[regle]["nb_semaines"])

    ref = resultats["regle_actuelle"]
    sortie = {
        "periode_test": {"debut": test["semaine"].min().date(), "fin": test["semaine"].max().date()},
        "taux_usd_mad": round(taux, 4),
        "nb_lignes_evaluees": int(len(test)),
        **resultats,
        "objectif_modele": {
            "wape_max": round(ref["wape"] * (1 - p["succes"]["gain_wape_min"]), 4),
            "cout_max_mad": round(ref["cout_total_mad"] * (1 - p["succes"]["gain_cout_min"]), 0),
        },
    }
    ecrire_json(sortie, REPORTS / "reference.json")
    pd.concat(par_rayon).to_csv(REPORTS / "reference_par_rayon.csv", index=False)


if __name__ == "__main__":
    main()
