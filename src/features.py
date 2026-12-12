"""Construit les variables du modele a partir de la table hebdomadaire, sans fuite d'information.

Regle : pour prevoir la semaine S, on n'utilise que ce qui est connu le lundi matin de S.
  - connu a l'avance (semaine S)   : jours ouverts prevus, promotions planifiees, jours feries,
                                     evenements, jours de paie, semaine de l'annee, concurrence OSM
  - connu seulement apres coup     : ventes, transactions, meteo, petrole -> utilises en decalage (S-1 et avant)
Les semaines entierement fermees (n_jours_ouverts = 0) sont gardees mais marquees : on n'y commande rien,
elles sont exclues de l'apprentissage et de l'evaluation.

Sorties : data/processed/features.parquet et data/processed/colonnes.json (liste des variables)
"""
import json

import numpy as np
import pandas as pd

from src.utils import PROCESSED, charger_params, journal

CLES = ["store_nbr", "family"]
CATEGORIELLES = ["store_nbr", "family", "type", "cluster", "city"]
log = journal("features")


def roulant(serie: pd.Series, cles: list, fenetre: int, stat: str = "mean", min_periods: int = 1) -> pd.Series:
    """Statistique glissante calculee couple par couple (la serie doit deja etre decalee)."""
    return serie.groupby(cles, sort=False).transform(
        lambda s: getattr(s.rolling(fenetre, min_periods=min_periods), stat)())


def variables_ventes(df: pd.DataFrame) -> pd.DataFrame:
    g = df.groupby(CLES, sort=False, observed=True)
    cles = [df["store_nbr"], df["family"]]

    df["taux_jour"] = df["ventes"] / df["n_jours_ouverts"].where(df["n_jours_ouverts"] > 0)
    for k in (1, 2, 3, 4, 52):
        df[f"lag{k}"] = g["ventes"].shift(k)

    passe = g["ventes"].shift(1)
    for w in (4, 8, 13, 26):
        df[f"mm{w}"] = roulant(passe, cles, w)
    df["std8"] = roulant(passe, cles, 8, "std", min_periods=2)

    # niveau par jour ouvert : insensible aux fermetures passees
    taux_passe = g["taux_jour"].shift(1)
    df["taux_lag1"] = taux_passe
    df["taux_mm4"] = roulant(taux_passe, cles, 4)
    df["taux_mm13"] = roulant(taux_passe, cles, 13)
    # la "regle corrigee" comme variable : un point de depart solide pour le modele
    df["prev_regle_corrigee"] = df["taux_mm4"] * df["n_jours_ouverts"]
    df["tendance_4_13"] = df["taux_mm4"] / df["taux_mm13"].where(df["taux_mm13"] > 0)
    df["part_zero_8"] = roulant(passe.eq(0).astype(float).where(passe.notna()), cles, 8)
    return df.drop(columns=["taux_jour"])


def variables_promo(df: pd.DataFrame) -> pd.DataFrame:
    g = df.groupby(CLES, sort=False, observed=True)
    cles = [df["store_nbr"], df["family"]]
    df["promo_lag1"] = g["promo_moy"].shift(1)
    df["promo_mm4"] = roulant(g["promo_moy"].shift(1), cles, 4)
    df["promo_ecart"] = df["promo_moy"] - df["promo_mm4"]    # promo inhabituelle cette semaine
    df["promo_suivante"] = g["promo_moy"].shift(-1)          # promo planifiee S+1 : creux avant promo
    return df


def variables_agregees(df: pd.DataFrame) -> pd.DataFrame:
    """Dynamique du magasin entier et du rayon au niveau national, en decalage."""
    mag = df.groupby(["store_nbr", "semaine"], observed=True)["ventes"].sum().rename("v").reset_index()
    mag = mag.sort_values(["store_nbr", "semaine"])
    gm = mag.groupby("store_nbr", observed=True)["v"]
    mag["magasin_lag1"] = gm.shift(1)
    mag["magasin_dynamique"] = mag["magasin_lag1"] / gm.transform(
        lambda s: s.shift(1).rolling(8, min_periods=1).mean())

    ray = df.groupby(["family", "semaine"], observed=True)["ventes"].sum().rename("v").reset_index()
    ray = ray.sort_values(["family", "semaine"])
    gr = ray.groupby("family", observed=True)["v"]
    ray["rayon_national_dynamique"] = gr.shift(1) / gr.transform(
        lambda s: s.shift(1).rolling(8, min_periods=1).mean())

    df = df.merge(mag.drop(columns="v"), on=["store_nbr", "semaine"], how="left")
    return df.merge(ray.drop(columns="v"), on=["family", "semaine"], how="left")


def variables_externes(df: pd.DataFrame) -> pd.DataFrame:
    """Meteo, petrole, transactions : connus seulement apres coup, donc decales d'une semaine."""
    # une valeur par magasin et par semaine (identique pour tous les rayons du magasin)
    mag = df.drop_duplicates(["store_nbr", "semaine"])[
        ["store_nbr", "semaine", "transactions", "temp_moy", "pluie_mm", "petrole"]
    ].sort_values(["store_nbr", "semaine"])
    gm = mag.groupby("store_nbr", observed=True)
    for col in ("transactions", "temp_moy", "pluie_mm", "petrole"):
        mag[f"{col}_lag1"] = gm[col].shift(1)
    mag["pluie_ecart_lag1"] = mag["pluie_mm_lag1"] - gm["pluie_mm"].transform(
        lambda s: s.shift(1).rolling(13, min_periods=1).mean())
    garde = ["store_nbr", "semaine"] + [c for c in mag.columns if c.endswith("_lag1")]
    return df.merge(mag[garde], on=["store_nbr", "semaine"], how="left")


def variables_calendrier(df: pd.DataFrame) -> pd.DataFrame:
    df["semaine_annee"] = df["semaine"].dt.isocalendar().week.astype("int16")
    df["mois"] = df["semaine"].dt.month.astype("int8")
    # semaine contenant Noel ou le Nouvel An (fermetures et pics d'achats connus a l'avance)
    fin = df["semaine"] + pd.Timedelta(days=6)
    df["semaine_fetes"] = ((df["semaine"].dt.month == 12) & (fin.dt.day >= 20) | (fin.dt.month == 1) & (fin.dt.day <= 7)
                           ).astype("int8")
    return df


def decouper(df: pd.DataFrame, p: dict) -> pd.Series:
    valid, test = pd.Timestamp(p["decoupage"]["valid_debut"]), pd.Timestamp(p["decoupage"]["test_debut"])
    return pd.Series(np.select([df["semaine"] < valid, df["semaine"] < test], ["train", "valid"], "test"),
                     index=df.index)


def main():
    p = charger_params()
    df = pd.read_parquet(PROCESSED / "hebdo.parquet").sort_values(CLES + ["semaine"]).reset_index(drop=True)

    df = variables_ventes(df)
    df = variables_promo(df)
    df = variables_agregees(df)
    df = variables_externes(df)
    df = variables_calendrier(df)
    df["split"] = decouper(df, p)
    df["a_prevoir"] = df["n_jours_ouverts"] > 0
    df["seisme"] = df["seisme"].astype("int8")

    for c in CATEGORIELLES:
        df[c] = pd.Categorical(df[c].astype(str), categories=sorted(df[c].astype(str).unique()))

    # colonnes de la semaine S qui ne sont connues qu'apres coup : retirees
    inconnues = ["transactions", "temp_moy", "temp_max", "pluie_mm", "petrole", "state"]
    df = df.drop(columns=[c for c in inconnues if c in df.columns])

    hors_variables = {"semaine", "ventes", "split", "a_prevoir"}
    variables = [c for c in df.columns if c not in hors_variables]
    df = df.sort_values(CLES + ["semaine"]).reset_index(drop=True)
    df.to_parquet(PROCESSED / "features.parquet", index=False)
    (PROCESSED / "colonnes.json").write_text(json.dumps(
        {"cible": "ventes", "variables": variables, "categorielles": CATEGORIELLES}, indent=2), encoding="utf-8")

    resume = df.groupby("split", observed=True).agg(lignes=("ventes", "size"), debut=("semaine", "min"),
                                                     fin=("semaine", "max"))
    log.info("features.parquet : %d lignes, %d variables\n%s", len(df), len(variables), resume.to_string())


if __name__ == "__main__":
    main()
