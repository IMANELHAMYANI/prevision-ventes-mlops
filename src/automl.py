"""Recherche automatique FLAML, comparee a la reference simple et au modele regle a la main.

Memes donnees, memes variables et meme cible ratio que le modele retenu (params.yaml > modele),
meme periode de validation, memes metriques. FLAML choisit lui-meme l'algorithme
(LightGBM, XGBoost, forets aleatoires, extra-trees) et ses reglages dans un budget de temps fixe.

Sorties : execution 'flaml_automl' dans l'experience MLflow j2-comparaison, reports/automl.json
"""
import os
import time

import mlflow
import numpy as np
from flaml import AutoML

from src.couts import charger_rayons
from src.modeles import (REFERENCES, ajouter_relatif, charger_donnees, choisir_variables, evaluer,
                         niveau_reference, preparer_X, tags_tracabilite, taux_reference)
from src.utils import REPORTS, charger_params, ecrire_json, journal

log = journal("automl")


def preparer_ratio(df, variables):
    X = preparer_X(df, variables)
    b = niveau_reference(X)
    r = np.clip(df["ventes"].to_numpy() / b, 0, 20)
    return ajouter_relatif(X, b), r, b


def main():
    p = charger_params()
    cfg_auto = p["automl"]
    df, meta = charger_donnees()
    train, valid = df[df["split"] == "train"], df[df["split"] == "valid"]
    variables = choisir_variables(meta, p["modele"].get("retirer", []))
    taux, rayons = taux_reference(p), charger_rayons()

    Xtr, rtr, btr = preparer_ratio(train, variables)
    Xva, rva, bva = preparer_ratio(valid, variables)

    automl = AutoML()
    debut = time.perf_counter()
    automl.fit(
        X_train=Xtr, y_train=rtr, sample_weight=btr,
        X_val=Xva, y_val=rva, sample_weight_val=bva,
        task="regression", metric="mae", eval_method="holdout",
        time_budget=cfg_auto["budget_s"], estimator_list=cfg_auto["estimateurs"],
        seed=42, verbose=1, mlflow_logging=False,
        log_file_name=str(REPORTS / "flaml.log"),
    )
    duree = round(time.perf_counter() - debut, 1)
    pred = np.clip(automl.predict(Xva), 0, None) * bva

    res_auto = evaluer(valid, pred, taux, p, rayons)
    res_ref = evaluer(valid, valid[REFERENCES["regle_actuelle"]].fillna(0), taux, p, rayons)
    par_estimateur = {e: round(float(l), 5) for e, l in automl.best_loss_per_estimator.items()}

    sortie = {
        "budget_s": cfg_auto["budget_s"], "duree_s": duree,
        "meilleur_estimateur": automl.best_estimator, "meilleure_config": automl.best_config,
        "perte_validation_par_estimateur": par_estimateur,
        "flaml": res_auto, "reference_simple_regle_actuelle": res_ref,
        "gain_vs_reference_pct": round(100 * (1 - res_auto["cout_total_mad"] / res_ref["cout_total_mad"]), 1),
    }
    ecrire_json(sortie, REPORTS / "automl.json")

    mlflow.set_tracking_uri(os.environ.get("MLFLOW_TRACKING_URI", "http://127.0.0.1:5000"))
    mlflow.set_experiment("j2-comparaison")
    with mlflow.start_run(run_name="flaml_automl"):
        mlflow.set_tags({**tags_tracabilite(), "famille": "automl"})
        mlflow.log_params({"type": "flaml", "cible": "ratio", "budget_s": cfg_auto["budget_s"],
                           "estimateurs": ",".join(cfg_auto["estimateurs"]),
                           "retirer": ",".join(p["modele"].get("retirer", [])),
                           "meilleur_estimateur": automl.best_estimator})
        mlflow.log_dict(automl.best_config, "meilleure_config.json")
        mlflow.log_metrics({"wape_valid": res_auto["wape"], "biais_valid": res_auto["biais"],
                            "cout_valid_mad": res_auto["cout_total_mad"], "duree_s": duree,
                            "nb_variables": len(variables)})
        mlflow.log_artifact(str(REPORTS / "automl.json"))

    log.info("FLAML : %s | WAPE %.4f | biais %+.4f | cout %s MAD | %s s",
             automl.best_estimator, res_auto["wape"], res_auto["biais"], f"{res_auto['cout_total_mad']:,.0f}", duree)
    log.info("Reference simple : WAPE %.4f | cout %s MAD", res_ref["wape"], f"{res_ref['cout_total_mad']:,.0f}")
    log.info("Perte de validation par algorithme : %s", par_estimateur)


if __name__ == "__main__":
    main()
