"""Flux Prefect : reentrainement hebdomadaire automatique, chaque lundi a 6 h (heure du Maroc).

Chaque etape de src/reentrainement.py est une tache Prefect : on voit dans l'interface (http://127.0.0.1:4200)
ce qui a tourne, combien de temps, et ou un cycle s'est arrete.

Usage (depuis la racine du projet, serveurs MLflow et Prefect demarres) :
  python -m flows.reentrainement                 un cycle maintenant (la semaine suivante de l'horloge)
  python -m flows.reentrainement --semaines 3    trois cycles d'affilee (trois lundis)
  python -m flows.reentrainement --planifier     sert le flux : il se lance seul chaque lundi a 6 h
  python -m flows.reentrainement --incident      simule un chargement rate : le cycle s'arrete et alerte
  python -m flows.reentrainement --remettre      remet l'horloge au debut de la simulation
"""
import argparse

from functools import partial

from prefect import flow, get_run_logger, task as tache_prefect
from prefect.artifacts import create_markdown_artifact
from prefect.cache_policies import NO_CACHE
from prefect.schedules import Cron

from src import reentrainement as r
from src.utils import charger_params

# les etapes s'echangent le contexte du cycle (donnees, client MLflow) en memoire : pas de cache ni de sauvegarde
task = partial(tache_prefect, cache_policy=NO_CACHE, persist_result=False)


@task(name="1. charger la nouvelle semaine")
def t_preparer(incident: bool):
    return r.preparer(incident)


@task(name="2. controler les donnees")
def t_valider(ctx):
    return r.valider_donnees(ctx)


@task(name="3. charger le champion")
def t_champion(ctx):
    return r.charger_champion(ctx)


@task(name="4. mesurer la derive")
def t_derive(ctx, version, modele):
    return r.surveiller(ctx, version, modele)


@task(name="5. comparer champion et challenger")
def t_comparer(ctx, version, modele):
    return r.comparer(ctx, version, modele)


@task(name="6. promouvoir le challenger")
def t_promouvoir(ctx):
    r.promouvoir(ctx)


@task(name="7. deployer vers l'API")
def t_deployer(ctx):
    return r.deployer(ctx)


@task(name="8. apprendre le nouveau challenger")
def t_nouveau_challenger(ctx, modele):
    return r.nouveau_challenger(ctx, modele)


def markdown(rapport: dict) -> str:
    l = r.resume(rapport)
    lignes = [f"# Cycle du lundi {l['aujourdhui']}", "",
              f"Semaine arrivee : **{l['semaine_nouvelle']}**. Statut : **{l['statut']}**.", ""]
    if l["cout_champion_mad"] is not None:
        lignes += ["| | Champion | Challenger |", "|---|---|---|",
                   f"| Erreur (WAPE) | {l['wape_champion']:.2%} | {l['wape_challenger']:.2%} |",
                   f"| Coût ruptures et invendus | {l['cout_champion_mad']:,.0f} MAD | {l['cout_challenger_mad']:,.0f} MAD |", ""]
    lignes += [f"Champion avant : v{l['champion_avant'] or '-'}, après : v{l['champion_apres'] or '-'}. "
               f"Challenger comparé : v{l['challenger_compare'] or '-'}. Nouveau challenger en observation : v{l['nouveau_challenger'] or '-'}.",
               f"Dérive : PSI max {l['psi_max']}, alerte : {'oui' if l['alerte_derive'] else 'non'}."]
    if l["raisons"]:
        lignes.append(f"Raisons : {l['raisons']}.")
    return "\n".join(lignes)


@flow(name="reentrainement-hebdomadaire", log_prints=True)
def reentrainement_hebdomadaire(semaines: int = 1, incident: bool = False):
    logger = get_run_logger()
    bilans = []
    for _ in range(semaines):
        try:
            ctx = t_preparer(incident)
        except r.FinDesDonnees as fin:
            logger.warning(str(fin))
            break
        try:
            t_valider(ctx)
            version, modele = t_champion(ctx)
            t_derive(ctx, version, modele)
            decision = t_comparer(ctx, version, modele)
            if decision["promouvoir"]:
                t_promouvoir(ctx)
                t_deployer(ctx)
                ctx.rapport["statut"] = "promu"
            else:
                ctx.rapport["statut"] = "refuse" if decision["comparaison"] else "sans_comparaison"
            # le champion du jour sert de base aux coefficients de commande du nouveau challenger
            t_nouveau_challenger(ctx, modele)
        except r.DonneesInvalides as err:
            ctx.rapport["statut"] = "donnees_invalides"
            logger.error("Donnees refusees : %s. Rien n'est appris ni deploye ; le champion reste en service.", err)
        rapport = r.json_propre(ctx.rapport)
        ligne = r.ecrire_rapport(rapport)
        create_markdown_artifact(key="reentrainement", markdown=markdown(rapport),
                                 description=f"Cycle du {rapport['aujourdhui']}")
        alerte = ligne["statut"] == "donnees_invalides" or bool(rapport.get("derive", {}).get("alerte"))
        r.notifier({"type": "alerte" if alerte else "info", **ligne})
        if ligne["statut"] != "donnees_invalides":
            r.avancer_horloge(ctx.aujourdhui)   # une semaine invalide sera rejouee une fois les donnees corrigees
        bilans.append(ligne)
        logger.info("Cycle %s : %s (champion v%s -> v%s, nouveau challenger v%s)", ligne["aujourdhui"], ligne["statut"],
                    ligne["champion_avant"], ligne["champion_apres"], ligne["nouveau_challenger"])
    return bilans


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--semaines", type=int, default=1, help="nombre de cycles (lundis) a enchainer")
    parser.add_argument("--incident", action="store_true", help="simuler un chargement rate (demonstration)")
    parser.add_argument("--planifier", action="store_true", help="lancer le flux chaque lundi a 6 h")
    parser.add_argument("--remettre", nargs="?", const="", default=None, help="remettre l'horloge (date facultative)")
    args = parser.parse_args()

    if args.remettre is not None:
        r.remettre_horloge(args.remettre or None)
        print("Horloge remise :", r.HORLOGE.read_text(encoding="utf-8"))
    elif args.planifier:
        cfg = charger_params()["reentrainement"]
        reentrainement_hebdomadaire.serve(
            name="chaque-lundi-6h",
            schedules=[Cron(cfg["cron"], timezone=cfg["fuseau"])],
            parameters={"semaines": 1},
            description="Reentrainement hebdomadaire : controle, derive, champion contre challenger, deploiement.",
        )
    else:
        reentrainement_hebdomadaire(semaines=args.semaines, incident=args.incident)


if __name__ == "__main__":
    main()
