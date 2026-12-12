"""Metriques de prevision et cout metier en dirhams.

Cout d'une erreur sur un couple (magasin, rayon) pour une semaine :
  - prevision trop basse (rupture) : quantite manquante x prix x taux de marge  (marge perdue)
  - prevision trop haute (invendu) :
        perissable     : quantite en trop x prix x (1 - marge) x taux de perte  (cout d'achat jete)
        non perissable : quantite en trop x prix x cout de stockage hebdomadaire
Les prix et marges de data/ref/rayons.csv sont des HYPOTHESES (Favorita ne publie pas ses prix),
documentees dans docs/cadrage.md. Les montants sont en USD (monnaie de l'Equateur) puis convertis
en MAD avec le cours Bank Al-Maghrib.
"""
import numpy as np
import pandas as pd

from src.utils import INTERIM, REF, journal

log = journal("couts")


def charger_rayons() -> pd.DataFrame:
    return pd.read_csv(REF / "rayons.csv")


def taux_usd_mad(params: dict, debut=None, fin=None) -> float:
    """Taux fixe dans params.yaml, sinon moyenne de la serie Bank Al-Maghrib (sur [debut, fin] si couvert)."""
    fixe = params["couts"].get("taux_usd_mad")
    if fixe:
        return float(fixe)
    serie = pd.read_csv(INTERIM / "usd_mad.csv", parse_dates=["date"])
    if debut is not None:
        periode = serie[serie["date"].between(pd.Timestamp(debut), pd.Timestamp(fin))]
        if len(periode):
            return float(periode["usd_mad"].mean())
        log.warning("La serie BAM ne couvre pas %s -> %s : moyenne de toute la serie utilisee", debut, fin)
    return float(serie["usd_mad"].mean())


def wape(y, y_pred) -> float:
    y, y_pred = np.asarray(y, float), np.asarray(y_pred, float)
    return float(np.abs(y - y_pred).sum() / max(y.sum(), 1e-9))


def biais(y, y_pred) -> float:
    """> 0 : on commande trop en moyenne ; < 0 : pas assez."""
    y, y_pred = np.asarray(y, float), np.asarray(y_pred, float)
    return float((y_pred - y).sum() / max(y.sum(), 1e-9))


def cout_mad(df: pd.DataFrame, col_pred: str, taux: float, cout_stockage: float,
             rayons: pd.DataFrame | None = None) -> pd.DataFrame:
    """Ajoute cout_rupture_mad, cout_invendu_mad et cout_mad a une copie de df (colonnes family, ventes, col_pred)."""
    r = charger_rayons() if rayons is None else rayons
    d = df.merge(r, on="family", how="left", validate="many_to_one")
    if d["prix_usd"].isna().any():
        manquants = sorted(d.loc[d["prix_usd"].isna(), "family"].unique())
        raise ValueError(f"Rayons sans hypothese de prix dans rayons.csv : {manquants}")

    ecart = d[col_pred].clip(lower=0) - d["ventes"]
    manque, surplus = (-ecart).clip(lower=0), ecart.clip(lower=0)
    cout_unit_invendu = np.where(
        d["perissable"].eq(1),
        d["prix_usd"] * (1 - d["taux_marge"]) * d["taux_perte"],
        d["prix_usd"] * cout_stockage,
    )
    d["cout_rupture_mad"] = manque * d["prix_usd"] * d["taux_marge"] * taux
    d["cout_invendu_mad"] = surplus * cout_unit_invendu * taux
    d["cout_mad"] = d["cout_rupture_mad"] + d["cout_invendu_mad"]
    return d


def resumer(d: pd.DataFrame, col_pred: str) -> dict:
    nb_semaines = d["semaine"].nunique()
    return {
        "wape": round(wape(d["ventes"], d[col_pred]), 4),
        "biais": round(biais(d["ventes"], d[col_pred]), 4),
        "cout_total_mad": round(float(d["cout_mad"].sum()), 0),
        "cout_rupture_mad": round(float(d["cout_rupture_mad"].sum()), 0),
        "cout_invendu_mad": round(float(d["cout_invendu_mad"].sum()), 0),
        "cout_annualise_mad": round(float(d["cout_mad"].sum()) * 52 / max(nb_semaines, 1), 0),
        "nb_semaines": int(nb_semaines),
    }
