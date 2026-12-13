"""Reentrainement hebdomadaire : les etapes d'un cycle, appelees par le flux Prefect (flows/reentrainement.py).

Rejeu de production. Favorita s'arrete en aout 2017 : une horloge (reports/reentrainement/horloge.json) donne
le lundi « d'aujourd'hui ». A chaque cycle, la semaine qui vient de s'ecouler devient visible, comme si ses ventes
venaient d'etre chargees, et rien de posterieur n'est utilise.

Un cycle, le lundi J (semaine S = J-7 qui vient de s'ecouler) :
  1. donnees     : la semaine S est arrivee ; controles (lignes, ventes negatives ou manquantes, magasins).
  2. derive      : PSI et KS entre la reference du champion et la semaine S ; erreur du champion sur S.
  3. controle    : le challenger, appris lundi dernier sur les semaines < S puis mis en observation (pas servi),
                   est compare au champion sur la semaine S, qu'aucun des deux n'a vue. Il est promu s'il coute
                   moins cher en ruptures et invendus, avec un biais acceptable ; sinon le champion reste en service.
  4. deploiement : en cas de promotion, export vers l'API et relance du conteneur ; l'ancien champion devient
                   « precedent » (retour arriere en une commande).
  5. nouveau     : un nouveau challenger est appris sur toutes les semaines < J (S comprise), enregistre dans MLflow
                   et mis en observation jusqu'au lundi suivant.
  6. rapport     : reports/reentrainement/<J>.json, historique.csv, alerte Node-RED, et l'horloge avance d'une semaine.

Les coefficients de commande par rayon sont repris du champion (ils sont recalibres lors d'un reentrainement
complet, dvc repro entrainer) : le cycle hebdomadaire met a jour la prevision, pas la politique de commande.
"""
import json
import os
import subprocess
import urllib.request
from dataclasses import dataclass, field

import mlflow
import mlflow.sklearn
import numpy as np
import pandas as pd
from mlflow import MlflowClient
from mlflow.exceptions import MlflowException
from mlflow.models import infer_signature

from src import derive
from src.couts import charger_rayons
from src.modeles import (ModeleVentes, charger_donnees, choisir_variables, construire_modele, evaluer, poids,
                         tags_tracabilite, taux_reference)
from src.utils import RACINE, REPORTS, charger_params, ecrire_json, journal

DOSSIER = REPORTS / "reentrainement"
HORLOGE = DOSSIER / "horloge.json"
EXPERIENCE = "j4-reentrainement"
log = journal("reentrainement")


class FinDesDonnees(Exception):
    """Plus aucune semaine a rejouer."""


class DonneesInvalides(Exception):
    """La nouvelle semaine ne passe pas les controles : le cycle s'arrete sans toucher au champion."""


@dataclass
class Contexte:
    p: dict
    aujourdhui: pd.Timestamp          # lundi du cycle
    nouvelle: pd.Timestamp            # semaine qui vient de s'ecouler
    df: pd.DataFrame
    meta: dict
    variables: list
    categories: dict
    taux: float
    rayons: pd.DataFrame
    client: MlflowClient
    nom: str
    rapport: dict = field(default_factory=dict)


# ------------------------------------------------------------------ horloge
def lire_horloge(p: dict) -> pd.Timestamp:
    if HORLOGE.exists():
        return pd.Timestamp(json.loads(HORLOGE.read_text(encoding="utf-8"))["aujourdhui"])
    return pd.Timestamp(p["reentrainement"]["debut_simulation"])


def avancer_horloge(aujourdhui: pd.Timestamp) -> pd.Timestamp:
    suivant = aujourdhui + pd.Timedelta(weeks=1)
    DOSSIER.mkdir(parents=True, exist_ok=True)
    HORLOGE.write_text(json.dumps({"aujourdhui": str(suivant.date())}), encoding="utf-8")
    return suivant


def remettre_horloge(date: str | None = None):
    """Repart du debut de la simulation (ou d'une date donnee) : utile pour rejouer la demonstration."""
    p = charger_params()
    DOSSIER.mkdir(parents=True, exist_ok=True)
    HORLOGE.write_text(json.dumps({"aujourdhui": date or p["reentrainement"]["debut_simulation"]}), encoding="utf-8")


# ------------------------------------------------------------------ 0. contexte
def preparer(incident: bool = False) -> Contexte:
    """incident=True simule un chargement rate (20 % des lignes de la nouvelle semaine perdues), pour la demonstration."""
    p = charger_params()
    aujourdhui = lire_horloge(p)
    nouvelle = aujourdhui - pd.Timedelta(weeks=1)
    df, meta = charger_donnees()
    if nouvelle > df["semaine"].max():
        raise FinDesDonnees(f"Plus de semaine a rejouer apres {df['semaine'].max().date()}.")
    df = df[df["semaine"] <= nouvelle].reset_index(drop=True)          # rien de posterieur a aujourd'hui
    if incident:
        perdues = df[df["semaine"] == nouvelle].sample(frac=0.2, random_state=0).index
        df = df.drop(index=perdues).reset_index(drop=True)
    cfg = p["modele"]
    variables = choisir_variables(meta, cfg.get("retirer", []))
    categories = {c: list(df[c].cat.categories) for c in meta["categorielles"] if c in variables}
    mlflow.set_tracking_uri(os.environ.get("MLFLOW_TRACKING_URI", "http://127.0.0.1:5000"))
    ctx = Contexte(p, aujourdhui, nouvelle, df, meta, variables, categories, taux_reference(p), charger_rayons(),
                   MlflowClient(), p["registre"]["nom_modele"])
    ctx.rapport = {"aujourdhui": str(aujourdhui.date()), "semaine_nouvelle": str(nouvelle.date())}
    log.info("Cycle du lundi %s : semaine du %s arrivee", aujourdhui.date(), nouvelle.date())
    return ctx


# ------------------------------------------------------------------ 1. controles des donnees
def valider_donnees(ctx: Contexte) -> dict:
    s = ctx.df[ctx.df["semaine"] == ctx.nouvelle]
    avant = ctx.df[ctx.df["semaine"] == ctx.nouvelle - pd.Timedelta(weeks=1)]
    controles = {
        "lignes": int(len(s)),
        "lignes_semaine_precedente": int(len(avant)),
        "magasins": int(s["store_nbr"].nunique()),
        "ventes_manquantes": int(s["ventes"].isna().sum()),
        "ventes_negatives": int((s["ventes"] < 0).sum()),
    }
    problemes = []
    if len(s) == 0:
        problemes.append("aucune ligne pour la nouvelle semaine")
    elif len(avant) and len(s) < 0.9 * len(avant):
        problemes.append(f"{len(s)} lignes contre {len(avant)} la semaine precedente (plus de 10 % de pertes)")
    if controles["ventes_manquantes"]:
        problemes.append(f"{controles['ventes_manquantes']} ventes manquantes")
    if controles["ventes_negatives"]:
        problemes.append(f"{controles['ventes_negatives']} ventes negatives")
    controles.update({"valide": not problemes, "problemes": problemes})
    ctx.rapport["donnees"] = controles
    if problemes:
        raise DonneesInvalides("; ".join(problemes))
    return controles


# ------------------------------------------------------------------ champion
def version_alias(ctx: Contexte, alias: str):
    try:
        return ctx.client.get_model_version_by_alias(ctx.nom, alias)
    except MlflowException:
        return None


def fin_donnees(ctx: Contexte, version) -> pd.Timestamp:
    """Premier lundi que la version n'a pas vu (tag pose par ce cycle ; sinon debut du test pour la v1 a v3)."""
    tag = (version.tags or {}).get("fin_donnees") if version else None
    return pd.Timestamp(tag or ctx.p["decoupage"]["test_debut"])


def charger_champion(ctx: Contexte):
    version = version_alias(ctx, "champion")
    if version is None:
        raise RuntimeError("Aucun champion au registre : lancez d'abord dvc repro puis python -m src.promouvoir.")
    modele = mlflow.sklearn.load_model(f"models:/{ctx.nom}@champion")
    ctx.rapport["champion"] = {"version": version.version, "fin_donnees": str(fin_donnees(ctx, version).date())}
    return version, modele


# ------------------------------------------------------------------ 2. derive
def surveiller(ctx: Contexte, version, modele) -> dict:
    d = ctx.p["derive"]
    fin = fin_donnees(ctx, version)
    reference = ctx.df[(ctx.df["semaine"] < fin) & (ctx.df["semaine"] >= fin - pd.Timedelta(weeks=d["semaines_reference"]))]
    nouvelle = ctx.df[ctx.df["semaine"] == ctx.nouvelle]
    resultat = derive.mesurer(reference, nouvelle, d["variables"],
                              {"psi_alerte": d["psi_alerte"], "psi_attention": d["psi_attention"]},
                              contexte=d.get("variables_contexte", []))
    # performance : erreur du champion sur la semaine, et seulement si elle est posterieure a son apprentissage
    perf = evaluer(nouvelle, modele.predict(nouvelle), ctx.taux, ctx.p, ctx.rayons)
    wape_ref = ctx.p["derive"]["wape_reference"]
    resultat["performance"] = {"wape_champion": perf["wape"], "wape_reference": wape_ref,
                               "semaine_inedite_pour_le_champion": bool(ctx.nouvelle >= fin),
                               "alerte": bool(perf["wape"] > d["facteur_wape_alerte"] * wape_ref)}
    resultat["alerte"] = resultat["alerte"] or resultat["performance"]["alerte"]
    ctx.rapport["derive"] = resultat
    DOSSIER.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(resultat["variables"]).to_csv(DOSSIER / f"derive_{ctx.nouvelle.date()}.csv", index=False)
    log.info("Derive : PSI max %.3f | en derive : %s | contexte en derive (sans alerte) : %s | WAPE champion %.4f "
             "(reference %.4f)", resultat["psi_max"], resultat["en_derive"] or "aucune",
             resultat["contexte_en_derive"] or "aucune", perf["wape"], wape_ref)
    return resultat


# ------------------------------------------------------------------ 3. controle champion contre challenger
def comparer(ctx: Contexte, version_champion, modele_champion) -> dict:
    """Champion contre challenger en observation, sur la semaine qui vient de s'ecouler."""
    challenger = version_alias(ctx, "challenger")
    fin_ch = fin_donnees(ctx, version_champion)
    if challenger is None or challenger.version == version_champion.version or fin_donnees(ctx, challenger) <= fin_ch:
        decision = {"semaine_controle": str(ctx.nouvelle.date()), "comparaison": False, "promouvoir": False,
                    "raisons_refus": ["aucun challenger plus recent que le champion en observation"]}
        ctx.rapport["controle"] = decision
        log.info("Pas de challenger en observation : le premier sera appris a la fin de ce cycle.")
        return decision
    if fin_donnees(ctx, challenger) > ctx.nouvelle:
        raise RuntimeError("Le challenger a deja vu la semaine de controle : comparaison impossible.")

    modele_challenger = mlflow.sklearn.load_model(f"models:/{ctx.nom}/{challenger.version}")
    semaine = ctx.df[ctx.df["semaine"] == ctx.nouvelle]
    resultats = {}
    for nom, m in (("champion", modele_champion), ("challenger", modele_challenger)):
        prev = m.predict(semaine)
        resultats[nom] = {"prevision": evaluer(semaine, prev, ctx.taux, ctx.p, ctx.rayons),
                          "commande": evaluer(semaine, m.commander(semaine, prev), ctx.taux, ctx.p, ctx.rayons)}
    cout_ch = resultats["champion"]["commande"]["cout_total_mad"]
    cout_cha = resultats["challenger"]["commande"]["cout_total_mad"]
    biais = resultats["challenger"]["prevision"]["biais"]
    r = ctx.p["reentrainement"]
    raisons = []
    if cout_cha >= cout_ch * (1 - r["gain_min"]):
        raisons.append(f"coût {cout_cha:,.0f} MAD, pas inférieur à celui du champion ({cout_ch:,.0f} MAD)")
    if abs(biais) > r["biais_max"]:
        raisons.append(f"biais de {100 * biais:+.1f} % (limite ±{100 * r['biais_max']:.0f} %)")
    decision = {
        "semaine_controle": str(ctx.nouvelle.date()),
        "comparaison": True,
        "challenger": {"version": challenger.version, "fin_donnees": str(fin_donnees(ctx, challenger).date()),
                       **resultats["challenger"]},
        "champion": {"version": version_champion.version, "fin_donnees": str(fin_ch.date()), **resultats["champion"]},
        "ecart_cout_mad": round(cout_ch - cout_cha, 0),
        "promouvoir": not raisons,
        "raisons_refus": raisons,
    }
    ctx.rapport["controle"] = decision
    log.info("Controle sur la semaine %s : champion v%s %s MAD | challenger v%s %s MAD -> %s", ctx.nouvelle.date(),
             version_champion.version, f"{cout_ch:,.0f}", challenger.version, f"{cout_cha:,.0f}",
             "PROMOTION" if not raisons else "REFUS (" + "; ".join(raisons) + ")")
    return decision


# ------------------------------------------------------------------ 4. promotion et deploiement
def promouvoir(ctx: Contexte):
    from src.promouvoir import promouvoir as promouvoir_alias
    version = ctx.rapport["controle"]["challenger"]["version"]
    promouvoir_alias(ctx.client, ctx.nom, version, forcer=True)   # la comparaison vient d'etre faite (etape 3)
    ctx.rapport["promotion"] = {"nouveau_champion": version, "precedent": ctx.rapport["champion"]["version"]}


def deployer(ctx: Contexte) -> dict:
    """Exporte le nouveau champion vers api/artefacts/ et relance le conteneur de l'API pour qu'il le charge."""
    from src.exporter import exporter
    info = exporter("champion")
    conteneur = os.environ.get("API_CONTENEUR", "prevision-api")
    r = subprocess.run(["docker", "restart", conteneur], capture_output=True, text=True)
    deploiement = {"version_exportee": info["version"], "conteneur": conteneur,
                   "api_relancee": r.returncode == 0,
                   "message": (r.stdout or r.stderr).strip()[:200]}
    if r.returncode != 0:
        log.warning("API non relancee (%s) : relancez-la a la main pour servir la nouvelle version.", deploiement["message"])
    ctx.rapport["deploiement"] = deploiement
    return deploiement


# ------------------------------------------------------------------ 5. nouveau challenger
def entrainer(ctx: Contexte, appr: pd.DataFrame, facteurs) -> ModeleVentes:
    cfg = ctx.p["modele"]
    modele = ModeleVentes(construire_modele(cfg, ctx.variables, ctx.meta["categorielles"]), ctx.variables,
                          ctx.categories, facteurs)
    modele.fit(appr, appr["ventes"], sample_weight=poids(appr, cfg))
    return modele


def nouveau_challenger(ctx: Contexte, modele_champion) -> str:
    """Apprend sur toutes les semaines connues aujourd'hui et enregistre une execution MLflow pour le cycle."""
    modele = entrainer(ctx, ctx.df, getattr(modele_champion, "facteurs_commande", None))
    log.info("Nouveau challenger appris sur %d lignes (jusqu'a la semaine du %s)", len(ctx.df), ctx.nouvelle.date())
    c = ctx.rapport.get("controle", {})
    mlflow.set_experiment(EXPERIENCE)
    with mlflow.start_run(run_name=f"lundi-{ctx.aujourdhui.date()}"):
        mlflow.set_tags({**tags_tracabilite(), "statut_cycle": ctx.rapport.get("statut", "?"),
                         "raisons_refus": " | ".join(c.get("raisons_refus", [])) or "-",
                         "aujourdhui": str(ctx.aujourdhui.date())})
        mlflow.log_params({"nom": ctx.p["modele"]["nom"], "fin_donnees": str(ctx.aujourdhui.date()),
                           "lignes_apprentissage": len(ctx.df), "champion_version": ctx.rapport["champion"]["version"]})
        metriques = {"derive_psi_max": ctx.rapport["derive"]["psi_max"],
                     "derive_alerte": float(ctx.rapport["derive"]["alerte"]),
                     "wape_champion_semaine": ctx.rapport["derive"]["performance"]["wape_champion"]}
        if c.get("comparaison"):
            metriques.update({
                "controle_cout_champion_mad": c["champion"]["commande"]["cout_total_mad"],
                "controle_cout_challenger_mad": c["challenger"]["commande"]["cout_total_mad"],
                "controle_wape_challenger": c["challenger"]["prevision"]["wape"],
                "controle_promu": float(c["promouvoir"]),
            })
        mlflow.log_metrics(metriques)
        mlflow.log_dict(ctx.rapport["derive"], "derive.json")
        exemple = modele.exemple_entree(ctx.df[ctx.df["semaine"] == ctx.nouvelle])
        info = mlflow.sklearn.log_model(
            modele, name="modele", code_paths=[str(RACINE / "src")], serialization_format="cloudpickle",
            signature=infer_signature(exemple, modele.predict(exemple)), input_example=exemple,
            registered_model_name=ctx.nom,
        )
    version = str(info.registered_model_version)
    ctx.client.set_model_version_tag(ctx.nom, version, "fin_donnees", str(ctx.aujourdhui.date()))
    ctx.client.set_model_version_tag(ctx.nom, version, "origine", "reentrainement_hebdomadaire")
    ctx.client.set_registered_model_alias(ctx.nom, "challenger", version)
    ctx.rapport["nouveau_challenger"] = {"version": version, "fin_donnees": str(ctx.aujourdhui.date())}
    log.info("Challenger v%s en observation jusqu'au lundi %s", version, (ctx.aujourdhui + pd.Timedelta(weeks=1)).date())
    return version


# ------------------------------------------------------------------ 5. rapport et alertes
def notifier(evenement: dict):
    """Envoie l'evenement a Node-RED (NODE_RED_URL) s'il est configure ; une alerte ne bloque jamais le cycle."""
    url = os.environ.get("NODE_RED_URL")
    if not url:
        return
    try:
        req = urllib.request.Request(url, data=json.dumps(evenement, default=str).encode("utf-8"),
                                     headers={"Content-Type": "application/json"}, method="POST")
        urllib.request.urlopen(req, timeout=5)
    except OSError as err:
        log.warning("Notification Node-RED impossible : %s", err)


def resume(rapport: dict) -> dict:
    """Une ligne par cycle pour historique.csv et pour Node-RED."""
    c, d = rapport.get("controle", {}), rapport.get("derive", {})
    return {
        "aujourdhui": rapport.get("aujourdhui"),
        "semaine_nouvelle": rapport.get("semaine_nouvelle"),
        "statut": rapport.get("statut"),
        "champion_avant": rapport.get("champion", {}).get("version"),
        "champion_apres": rapport.get("promotion", {}).get("nouveau_champion", rapport.get("champion", {}).get("version")),
        "challenger_compare": c.get("challenger", {}).get("version"),
        "nouveau_challenger": rapport.get("nouveau_challenger", {}).get("version"),
        "cout_champion_mad": c.get("champion", {}).get("commande", {}).get("cout_total_mad"),
        "cout_challenger_mad": c.get("challenger", {}).get("commande", {}).get("cout_total_mad"),
        "wape_champion": c.get("champion", {}).get("prevision", {}).get("wape"),
        "wape_challenger": c.get("challenger", {}).get("prevision", {}).get("wape"),
        "psi_max": d.get("psi_max"),
        "alerte_derive": d.get("alerte"),
        "raisons": " | ".join(c.get("raisons_refus", []) + rapport.get("donnees", {}).get("problemes", [])),
    }


def ecrire_rapport(rapport: dict) -> dict:
    DOSSIER.mkdir(parents=True, exist_ok=True)
    ecrire_json(rapport, DOSSIER / f"{rapport['aujourdhui']}.json")
    ligne = resume(rapport)
    historique = DOSSIER / "historique.csv"
    pd.DataFrame([ligne]).to_csv(historique, mode="a", header=not historique.exists(), index=False)
    return ligne


def json_propre(objet):
    """Convertit les types numpy pour l'ecriture JSON."""
    if isinstance(objet, dict):
        return {k: json_propre(v) for k, v in objet.items()}
    if isinstance(objet, list):
        return [json_propre(v) for v in objet]
    if isinstance(objet, (np.integer,)):
        return int(objet)
    if isinstance(objet, (np.floating,)):
        return float(objet)
    if isinstance(objet, np.bool_):
        return bool(objet)
    return objet
