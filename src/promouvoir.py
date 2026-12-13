"""Gestion des alias du registre MLflow : promotion et retour arriere, sans reentrainer ni redeployer.

Alias utilises :
  champion   : la version servie par l'API
  challenger : la derniere version entrainee, candidate
  precedent  : l'ancien champion, pour revenir en arriere en une commande

Usage :
  python -m src.promouvoir --statut                   affiche les versions et leurs alias
  python -m src.promouvoir                            promeut le challenger s'il fait mieux (cout de test en MAD)
  python -m src.promouvoir --version 2 --forcer       promeut une version precise sans comparaison
  python -m src.promouvoir --retour-arriere           champion <- precedent
"""
import argparse
import os

import mlflow
from mlflow import MlflowClient
from mlflow.exceptions import MlflowException

from src.utils import charger_params, journal

METRIQUE = "cout_test_mad"   # plus bas = meilleur
log = journal("promouvoir")


def version_alias(client, nom, alias):
    try:
        return client.get_model_version_by_alias(nom, alias)
    except MlflowException:
        return None


def metrique(client, version):
    return client.get_run(version.run_id).data.metrics.get(METRIQUE)


def statut(client, nom):
    versions = sorted(client.search_model_versions(f"name='{nom}'"), key=lambda v: int(v.version))
    alias = {a: v.version for v in versions for a in (client.get_model_version(nom, v.version).aliases or [])}
    print(f"\nRegistre '{nom}' :")
    for v in versions:
        noms = [a for a, num in alias.items() if num == v.version]
        cout = metrique(client, v)
        mesure = f"{METRIQUE} {cout:>14,.0f} MAD" if cout is not None else f"{'reentrainement hebdomadaire':>32}"
        appris = (v.tags or {}).get("fin_donnees")
        print(f"  version {v.version:>3} | {mesure} | {'appris jusqu au ' + appris if appris else ''} | alias : {', '.join(noms) or '-'}")
    print()


def promouvoir(client, nom, version, forcer):
    candidat = client.get_model_version(nom, version)
    champion = version_alias(client, nom, "champion")
    if champion and champion.version == candidat.version:
        log.info("La version %s est deja champion.", version)
        return
    if champion and not forcer:
        c_cand, c_champ = metrique(client, candidat), metrique(client, champion)
        if c_cand is None or c_champ is None:
            log.warning("Versions non comparables sur la periode de test (reentrainement hebdomadaire) : la promotion "
                        "se decide dans le flux flows/reentrainement.py, ou avec --forcer.")
            return
        if c_cand >= c_champ:
            log.warning("Promotion refusee : version %s (%s MAD) ne bat pas le champion v%s (%s MAD)",
                        version, f"{c_cand:,.0f}", champion.version, f"{c_champ:,.0f}")
            return
    if champion:
        client.set_registered_model_alias(nom, "precedent", champion.version)
    client.set_registered_model_alias(nom, "champion", candidat.version)
    log.info("Version %s promue champion%s", candidat.version,
             f" (ancien champion v{champion.version} -> alias 'precedent')" if champion else "")


def retour_arriere(client, nom):
    precedent, champion = version_alias(client, nom, "precedent"), version_alias(client, nom, "champion")
    if precedent is None:
        log.error("Aucune version 'precedent' : retour arriere impossible.")
        return
    client.set_registered_model_alias(nom, "champion", precedent.version)
    if champion:
        client.set_registered_model_alias(nom, "precedent", champion.version)
    log.info("Retour arriere : champion = v%s (la v%s devient 'precedent')",
             precedent.version, champion.version if champion else "?")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--statut", action="store_true")
    parser.add_argument("--version", help="version a promouvoir (defaut : alias challenger)")
    parser.add_argument("--forcer", action="store_true", help="promouvoir sans comparer au champion")
    parser.add_argument("--retour-arriere", action="store_true")
    args = parser.parse_args()

    mlflow.set_tracking_uri(os.environ.get("MLFLOW_TRACKING_URI", "http://127.0.0.1:5000"))
    client, nom = MlflowClient(), charger_params()["registre"]["nom_modele"]

    if args.retour_arriere:
        retour_arriere(client, nom)
    elif not args.statut:
        version = args.version or getattr(version_alias(client, nom, "challenger"), "version", None)
        if version is None:
            raise SystemExit("Aucune version 'challenger' : lancez d'abord dvc repro (etape entrainer).")
        promouvoir(client, nom, version, args.forcer)
    statut(client, nom)


if __name__ == "__main__":
    main()
