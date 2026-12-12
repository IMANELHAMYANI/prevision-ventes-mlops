"""Entrainement final et evaluation unique sur la periode de test (etape DVC 'entrainer').

1. Reentraine la configuration retenue (params.yaml > modele) sur train + validation.
2. Evalue UNE SEULE FOIS sur la periode de test, a cote de la regle actuelle et de la regle corrigee.
3. Verifie le critere de succes du cadrage (WAPE et cout -15 %, biais dans [-5 %, +5 %]).
4. Journalise dans MLflow (experience j2-final), enregistre le modele au registre
   et lui donne l'alias 'challenger'. La promotion en 'champion' est une decision separee (src/promouvoir.py).

Sorties : models/modele.joblib, reports/metriques_test.json, reports/predictions_test.parquet
"""
import os

import joblib
import mlflow
import mlflow.sklearn
import numpy as np
from mlflow import MlflowClient
from mlflow.models import infer_signature

from src.couts import charger_rayons
from src.modeles import (ModeleVentes, calibrer_facteurs, charger_donnees, choisir_variables, construire_modele, evaluer, poids,
                         tags_tracabilite, taux_reference)
from src.utils import RACINE, REPORTS, charger_params, ecrire_json, journal

log = journal("entrainer")


def main():
    p = charger_params()
    cfg, nom_modele = p["modele"], p["registre"]["nom_modele"]
    df, meta = charger_donnees()
    appr, test = df[df["split"].isin(["train", "valid"])], df[df["split"] == "test"]

    variables = choisir_variables(meta, cfg.get("retirer", []))
    categories = {c: list(df[c].cat.categories) for c in meta["categorielles"] if c in variables}
    taux, rayons = taux_reference(p), charger_rayons()
    train, valid = df[df["split"] == "train"], df[df["split"] == "valid"]

    # 1. politique de commande calibree sur la validation, avec un modele qui n'a pas vu ces semaines
    facteurs = None
    if p.get("politique", {}).get("calibrer", False):
        provisoire = ModeleVentes(construire_modele(cfg, variables, meta["categorielles"]), variables, categories)
        provisoire.fit(train, train["ventes"], sample_weight=poids(train, cfg))
        facteurs = calibrer_facteurs(valid, provisoire.predict(valid), taux, p, rayons)
        log.info("Coefficients de commande (validation) : %s", facteurs)

    # 2. modele final sur train + validation
    modele = ModeleVentes(construire_modele(cfg, variables, meta["categorielles"]), variables, categories, facteurs)
    modele.fit(appr, appr["ventes"], sample_weight=poids(appr, cfg))
    log.info("Modele %s entraine sur %d lignes (%d variables)", cfg["nom"], len(appr), len(variables))

    # 3. evaluation unique sur le test : prevision seule, et commande conseillee (prevision x coefficient)
    pred = modele.predict(test)
    commande = modele.commander(test, pred)
    res = {
        "prevision": evaluer(test, pred, taux, p, rayons),
        "modele": evaluer(test, commande, taux, p, rayons),
        "regle_actuelle": evaluer(test, test["mm4"].fillna(0), taux, p, rayons),
        "regle_corrigee": evaluer(test, test["prev_regle_corrigee"].fillna(0), taux, p, rayons),
    }
    m, ref = res["modele"], res["regle_actuelle"]
    # le WAPE juge la prevision ; le cout juge la commande reellement passee
    gain_wape = 1 - res["prevision"]["wape"] / ref["wape"]
    gain_cout = 1 - m["cout_total_mad"] / ref["cout_total_mad"]
    criteres = {
        "wape_moins_15pct": gain_wape >= p["succes"]["gain_wape_min"],
        "cout_moins_15pct": gain_cout >= p["succes"]["gain_cout_min"],
        "biais_dans_5pct": abs(res["prevision"]["biais"]) <= 0.05,
    }
    sortie = {
        "modele_nom": cfg["nom"], "facteurs_commande": facteurs, "periode_test": [str(test["semaine"].min().date()), str(test["semaine"].max().date())],
        "taux_usd_mad": round(taux, 4), **res,
        "gain_wape_pct": round(100 * gain_wape, 1), "gain_cout_pct": round(100 * gain_cout, 1),
        "gain_annuel_mad": round(ref["cout_annualise_mad"] - m["cout_annualise_mad"], 0),
        "criteres": criteres, "succes": all(criteres.values()),
    }

    (RACINE / "models").mkdir(exist_ok=True)
    joblib.dump(modele, RACINE / "models" / "modele.joblib")
    ecrire_json(sortie, REPORTS / "metriques_test.json")
    test[["store_nbr", "family", "semaine", "ventes"]].assign(prevision=pred, commande=commande,
                                                              regle_actuelle=test["mm4"]) \
        .to_parquet(REPORTS / "predictions_test.parquet", index=False)

    mlflow.set_tracking_uri(os.environ.get("MLFLOW_TRACKING_URI", "http://127.0.0.1:5000"))
    mlflow.set_experiment("j2-final")
    with mlflow.start_run(run_name=f"final-{cfg['nom']}") as run:
        mlflow.set_tags({**tags_tracabilite(), "succes_critere": str(sortie["succes"])})
        mlflow.log_params({k: (",".join(v) if isinstance(v, list) else v) for k, v in cfg.items()})
        mlflow.log_metrics({
            "wape_test": res["prevision"]["wape"], "biais_test": res["prevision"]["biais"],
            "cout_test_mad": m["cout_total_mad"], "cout_test_prevision_seule_mad": res["prevision"]["cout_total_mad"],
            "cout_annualise_mad": m["cout_annualise_mad"], "gain_annuel_mad": sortie["gain_annuel_mad"],
            "gain_cout_pct": sortie["gain_cout_pct"], "gain_wape_pct": sortie["gain_wape_pct"],
            "wape_test_regle_actuelle": ref["wape"], "cout_test_regle_actuelle_mad": ref["cout_total_mad"],
        })
        mlflow.log_artifact(str(REPORTS / "metriques_test.json"))
        mlflow.log_param("politique_commande", "coefficients_par_rayon" if facteurs else "aucune")
        if facteurs:
            mlflow.log_dict(facteurs, "facteurs_commande.json")
        exemple = modele.exemple_entree(test)
        info = mlflow.sklearn.log_model(
            modele, name="modele", code_paths=[str(RACINE / "src")],
            # cloudpickle : nos classes maison (ModeleVentes, RatioRegressor) ne sont pas dans la liste
            # blanche du format skops. Le modele n'est charge que depuis notre propre registre.
            serialization_format="cloudpickle",
            signature=infer_signature(exemple, modele.predict(exemple)), input_example=exemple,
            registered_model_name=nom_modele,
        )
    version = info.registered_model_version
    MlflowClient().set_registered_model_alias(nom_modele, "challenger", version)

    pv = res["prevision"]
    log.info("TEST  prevision      WAPE %.4f | biais %+.4f | cout %s MAD", pv["wape"], pv["biais"], f"{pv['cout_total_mad']:,.0f}")
    log.info("TEST  commande       WAPE %.4f | biais %+.4f | cout %s MAD", m["wape"], m["biais"], f"{m['cout_total_mad']:,.0f}")
    log.info("TEST  regle actuelle WAPE %.4f | biais %+.4f | cout %s MAD", ref["wape"], ref["biais"], f"{ref['cout_total_mad']:,.0f}")
    log.info("Gain : WAPE -%.1f %% | cout -%.1f %% | %s MAD par an | criteres %s",
             100 * gain_wape, 100 * gain_cout, f"{sortie['gain_annuel_mad']:,.0f}", criteres)
    log.info("Registre : %s version %s -> alias 'challenger' (execution %s)", nom_modele, version, run.info.run_id)


if __name__ == "__main__":
    main()
