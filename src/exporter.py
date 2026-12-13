"""Exporte le modele 'champion' du registre MLflow vers api/artefacts/, pret a etre servi.

Le service d'inference ne depend ainsi ni du serveur MLflow ni des donnees brutes :
  api/artefacts/modele.joblib            le modele champion (avec ses coefficients de commande)
  api/artefacts/info.json                nom, version, alias, execution, metriques de test, date d'export
  api/artefacts/features_service.parquet variables des semaines servies (periode de test + 26 semaines d'historique)
  api/artefacts/rayons.csv               hypotheses de prix (pour chiffrer les ecarts en MAD)

Usage : python -m src.exporter           (depuis le registre, alias champion)
        python -m src.exporter --local   (depuis models/modele.joblib, sans MLflow)
"""
import argparse
import json
import os
import shutil
from datetime import datetime

import joblib
import pandas as pd

from src.modeles import taux_reference
from src.utils import PROCESSED, RACINE, REF, REPORTS, charger_params, journal

ARTEFACTS = RACINE / "api" / "artefacts"
METRIQUES = ["wape_test", "biais_test", "cout_test_mad", "cout_test_prevision_seule_mad", "gain_annuel_mad",
             "gain_cout_pct", "gain_wape_pct", "wape_test_regle_actuelle", "cout_test_regle_actuelle_mad"]
log = journal("exporter")


def depuis_registre(nom: str, alias: str):
    import mlflow
    import mlflow.sklearn
    from mlflow import MlflowClient

    mlflow.set_tracking_uri(os.environ.get("MLFLOW_TRACKING_URI", "http://127.0.0.1:5000"))
    client = MlflowClient()
    version = client.get_model_version_by_alias(nom, alias)
    modele = mlflow.sklearn.load_model(f"models:/{nom}@{alias}")
    run = client.get_run(version.run_id)
    info = {"version": str(version.version), "alias": alias, "run_id": version.run_id,
            "nom_config": run.data.params.get("nom"),
            "metriques": {k: run.data.metrics[k] for k in METRIQUES if k in run.data.metrics}}
    # une version issue du reentrainement hebdomadaire n'a pas de periode de test propre (elle a appris dessus) :
    # on garde les resultats de test de la configuration validee, et on ajoute ceux de sa semaine de controle
    if not info["metriques"] and (ARTEFACTS / "info.json").exists():
        precedent = json.loads((ARTEFACTS / "info.json").read_text(encoding="utf-8"))
        info["metriques"] = precedent.get("metriques", {})
        info["metriques_test_de_la_version"] = precedent.get("metriques_test_de_la_version", precedent.get("version"))
    hebdo = {k.removeprefix("semaine_"): v for k, v in run.data.metrics.items() if k.startswith("semaine_")}
    if hebdo:
        info["controle_hebdomadaire"] = {**hebdo, "semaine": version.tags.get("semaine_controle")}
    return modele, info


def depuis_local():
    modele = joblib.load(RACINE / "models" / "modele.joblib")
    m = json.loads((REPORTS / "metriques_test.json").read_text(encoding="utf-8"))
    info = {"version": "local", "alias": "aucun", "run_id": None, "nom_config": m.get("modele_nom"),
            "metriques": {"wape_test": m["prevision"]["wape"], "cout_test_mad": m["modele"]["cout_total_mad"],
                          "gain_annuel_mad": m["gain_annuel_mad"], "gain_cout_pct": m["gain_cout_pct"],
                          "gain_wape_pct": m["gain_wape_pct"]}}
    return modele, info


def exporter(alias: str = "champion", local: bool = False) -> dict:
    """Copie le modele (registre ou local) et les donnees servies dans api/artefacts/ ; renvoie info.json."""
    p = charger_params()
    nom = p["registre"]["nom_modele"]
    modele, info = depuis_local() if local else depuis_registre(nom, alias)

    df = pd.read_parquet(PROCESSED / "features.parquet")
    debut = pd.Timestamp(p["decoupage"]["test_debut"]) - pd.Timedelta(weeks=26)
    service = df[df["semaine"] >= debut].copy()
    for c in service.select_dtypes("category").columns:
        service[c] = service[c].astype(str)

    ARTEFACTS.mkdir(parents=True, exist_ok=True)
    joblib.dump(modele, ARTEFACTS / "modele.joblib")
    service.to_parquet(ARTEFACTS / "features_service.parquet", index=False)
    shutil.copy(REF / "rayons.csv", ARTEFACTS / "rayons.csv")
    info.update({
        "nom_modele": nom, "date_export": datetime.now().isoformat(timespec="seconds"),
        "taux_usd_mad": round(taux_reference(p), 4),
        "cout_stockage_hebdo": p["couts"]["cout_stockage_hebdo"],
        "semaines_servies": [str(service["semaine"].min().date()), str(service["semaine"].max().date())],
        "debut_test": p["decoupage"]["test_debut"],
        "politique_commande": bool(getattr(modele, "facteurs_commande", None)),
    })
    (ARTEFACTS / "info.json").write_text(json.dumps(info, indent=2, ensure_ascii=False), encoding="utf-8")
    log.info("Exporte : %s v%s (%s) | %d lignes servies, semaines %s -> %s", nom, info["version"], info["alias"],
             len(service), *info["semaines_servies"])
    return info


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--local", action="store_true", help="exporter models/modele.joblib sans MLflow")
    parser.add_argument("--alias", default="champion")
    args = parser.parse_args()
    exporter(args.alias, args.local)


if __name__ == "__main__":
    main()
