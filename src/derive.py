"""Surveillance de la derive : les donnees de la nouvelle semaine ressemblent-elles a celles de l'entrainement ?

Deux mesures par variable, entre la periode de reference (les 52 semaines d'entrainement les plus recentes
du champion) et la nouvelle semaine :
  PSI (Population Stability Index) : ecart entre les deux distributions, decoupees en 10 tranches de la reference.
      < 0,10 stable | 0,10 a 0,20 a surveiller | > 0,20 derive (seuils de params.yaml > derive)
  KS (Kolmogorov-Smirnov) : plus grand ecart entre les deux distributions cumulees, avec sa p-valeur.
Et une mesure de performance : l'erreur (WAPE) du champion sur la nouvelle semaine, comparee a celle du test.

Deux roles de variables :
  alerte   : variables qui portent le modele, une valeur par couple magasin-rayon (environ 1 800 par semaine) ;
             une derive declenche l'alerte.
  contexte : variables partagees par toute une ville, un magasin ou un rayon (meteo, dynamiques) et jours
             d'ouverture. Sur une seule semaine, elles n'ont que 22 a 54 valeurs distinctes, et la meteo suit
             les saisons : leur PSI est instable. Elles sont mesurees et affichees, sans declencher d'alerte
             (l'ablation du J2 a montre que la meteo ne change pas les previsions).
"""
import numpy as np
import pandas as pd
from scipy.stats import ks_2samp

EPS = 1e-4


def psi(reference, actuel, nb_tranches: int = 10) -> float:
    """PSI = somme (p_act - p_ref) x ln(p_act / p_ref) sur les tranches de la reference."""
    ref = pd.Series(reference, dtype=float).dropna().to_numpy()
    act = pd.Series(actuel, dtype=float).dropna().to_numpy()
    if len(ref) == 0 or len(act) == 0:
        return float("nan")
    bords = np.unique(np.quantile(ref, np.linspace(0, 1, nb_tranches + 1)))
    if len(bords) <= 2:                       # variable presque constante ou discrete : une tranche par valeur
        valeurs = np.union1d(np.unique(ref), np.unique(act))
        p_ref = np.array([(ref == v).mean() for v in valeurs])
        p_act = np.array([(act == v).mean() for v in valeurs])
    else:
        bords[0], bords[-1] = -np.inf, np.inf  # les valeurs hors de la plage de reference comptent aux extremites
        p_ref = np.histogram(ref, bords)[0] / len(ref)
        p_act = np.histogram(act, bords)[0] / len(act)
    p_ref, p_act = np.clip(p_ref, EPS, None), np.clip(p_act, EPS, None)
    return float(np.sum((p_act - p_ref) * np.log(p_act / p_ref)))


def niveau(valeur: float, seuils: dict) -> str:
    if valeur != valeur:                      # NaN
        return "inconnu"
    if valeur >= seuils["psi_alerte"]:
        return "derive"
    if valeur >= seuils["psi_attention"]:
        return "a_surveiller"
    return "stable"


def mesurer(reference: pd.DataFrame, nouvelle: pd.DataFrame, variables: list, seuils: dict,
            contexte: list = ()) -> dict:
    """Tableau par variable (PSI, KS, niveau, role) et synthese : seules les variables d'alerte declenchent l'alerte."""
    lignes = []
    for role, liste in (("alerte", variables), ("contexte", contexte)):
        for v in liste:
            if v not in reference.columns or v not in nouvelle.columns:
                continue
            r, a = reference[v].astype(float).dropna(), nouvelle[v].astype(float).dropna()
            valeur_psi = psi(r, a)
            ks = ks_2samp(r, a) if len(r) and len(a) else None
            lignes.append({
                "variable": v,
                "role": role,
                "psi": round(valeur_psi, 4),
                "ks": round(float(ks.statistic), 4) if ks else None,
                "ks_p_valeur": round(float(ks.pvalue), 4) if ks else None,
                "moyenne_reference": round(float(r.mean()), 3) if len(r) else None,
                "moyenne_nouvelle": round(float(a.mean()), 3) if len(a) else None,
                "niveau": niveau(valeur_psi, seuils),
            })
    alerte = [l for l in lignes if l["role"] == "alerte"]
    en_derive = [l["variable"] for l in alerte if l["niveau"] == "derive"]
    a_surveiller = [l["variable"] for l in alerte if l["niveau"] == "a_surveiller"]
    contexte_en_derive = [l["variable"] for l in lignes if l["role"] == "contexte" and l["niveau"] == "derive"]
    psi_max = max((l["psi"] for l in alerte if l["psi"] == l["psi"]), default=0.0)
    return {"variables": lignes, "psi_max": round(psi_max, 4), "en_derive": en_derive, "a_surveiller": a_surveiller,
            "contexte_en_derive": contexte_en_derive, "alerte": bool(en_derive)}
