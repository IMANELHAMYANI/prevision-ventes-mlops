"""Lance les experiences comparees de configs/experiences.yaml et les journalise dans MLflow.

Une execution parente regroupe une execution enfant par configuration. Chaque enfant contient :
parametres, metriques de validation (WAPE, biais, cout en MAD), duree, tags de tracabilite
(commit Git, empreinte DVC des donnees). La periode de test n'est jamais utilisee ici.

Usage : python -m src.experiences                       (toutes les experiences)
        python -m src.experiences --seulement lgbm_log_l2,regle_actuelle
Sortie : reports/experiences.csv (classement par WAPE de validation)
"""
import argparse
import os
import time

import mlflow
import pandas as pd
import yaml

from src.couts import charger_rayons
from src.modeles import (REFERENCES, charger_donnees, choisir_variables, construire_modele, evaluer,
                         poids, preparer_X, tags_tracabilite, taux_reference)
from src.utils import RACINE, REPORTS, charger_params, journal

EXPERIENCE_MLFLOW = "j2-comparaison"
log = journal("experiences")


def lancer(cfg, train, valid, meta, taux, p, rayons):
    debut = time.perf_counter()
    if cfg["type"] == "reference":
        pred, variables = valid[REFERENCES[cfg["nom"]]].fillna(0), []
    else:
        variables = choisir_variables(meta, cfg.get("retirer", []))
        modele = construire_modele(cfg, variables, meta["categorielles"])
        w = poids(train, cfg)
        modele.fit(preparer_X(train, variables), train["ventes"], **({"sample_weight": w} if w is not None else {}))
        pred = modele.predict(preparer_X(valid, variables))
    res = evaluer(valid, pred, taux, p, rayons)
    res["duree_s"] = round(time.perf_counter() - debut, 1)
    res["nb_variables"] = len(variables)
    return res


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--seulement", default="", help="noms d'experiences separes par des virgules")
    args = parser.parse_args()

    p = charger_params()
    configs = yaml.safe_load((RACINE / "configs" / "experiences.yaml").read_text(encoding="utf-8"))["experiences"]
    if args.seulement:
        voulus = set(args.seulement.split(","))
        configs = [c for c in configs if c["nom"] in voulus]

    df, meta = charger_donnees()
    train, valid = df[df["split"] == "train"], df[df["split"] == "valid"]
    taux, rayons, tags = taux_reference(p), charger_rayons(), tags_tracabilite()
    log.info("train %d lignes, validation %d lignes, %d experiences, taux %.4f MAD/USD",
             len(train), len(valid), len(configs), taux)

    mlflow.set_tracking_uri(os.environ.get("MLFLOW_TRACKING_URI", "http://127.0.0.1:5000"))
    mlflow.set_experiment(EXPERIENCE_MLFLOW)

    lignes = []
    with mlflow.start_run(run_name=f"comparaison-{time.strftime('%Y%m%d-%H%M')}") as parent:
        mlflow.set_tags({**tags, "role": "parent"})
        mlflow.log_params({"valid_debut": p["decoupage"]["valid_debut"], "test_debut": p["decoupage"]["test_debut"],
                           "taux_usd_mad": round(taux, 4)})
        for cfg in configs:
            with mlflow.start_run(run_name=cfg["nom"], nested=True):
                res = lancer(cfg, train, valid, meta, taux, p, rayons)
                mlflow.set_tags({**tags, "famille": cfg["type"]})
                mlflow.log_params({k: (",".join(v) if isinstance(v, list) else v) for k, v in cfg.items()})
                mlflow.log_metrics({
                    "wape_valid": res["wape"], "biais_valid": res["biais"],
                    "cout_valid_mad": res["cout_total_mad"], "cout_rupture_valid_mad": res["cout_rupture_mad"],
                    "cout_invendu_valid_mad": res["cout_invendu_mad"], "duree_s": res["duree_s"],
                    "nb_variables": res["nb_variables"],
                })
            lignes.append({"nom": cfg["nom"], **res})
            log.info("%-26s WAPE %.4f | biais %+.4f | cout %12s MAD | %5.1f s",
                     cfg["nom"], res["wape"], res["biais"], f"{res['cout_total_mad']:,.0f}", res["duree_s"])

        tableau = pd.DataFrame(lignes).sort_values("wape").reset_index(drop=True)
        REPORTS.mkdir(exist_ok=True)
        tableau.to_csv(REPORTS / "experiences.csv", index=False)
        mlflow.log_artifact(str(REPORTS / "experiences.csv"))
        meilleur = tableau.iloc[0]
        mlflow.log_metric("meilleur_wape_valid", meilleur["wape"])
        mlflow.set_tag("meilleure_experience", meilleur["nom"])
        log.info("Meilleure experience : %s (WAPE %.4f) | execution parente %s",
                 meilleur["nom"], meilleur["wape"], parent.info.run_id)


if __name__ == "__main__":
    main()
