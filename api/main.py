"""Service d'inference : prevision des ventes et quantite de commande conseillee.

Lancement : uvicorn api.main:app --host 127.0.0.1 --port 8001
Documentation interactive : http://127.0.0.1:8001/docs
"""
import logging
import time
import uuid
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from api.config import charger_config
from api.schemas import (DemandeMagasin, DemandePrevision, PointHistorique, ReponseMagasin,
                         ReponsePrevision)
from api.securite import LimiteurDebit, verifier_cle
from api.service import DonneeIntrouvable, ServicePrevision

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s : %(message)s")
log = logging.getLogger("api")


@asynccontextmanager
async def cycle_de_vie(app: FastAPI):
    # chargement UNIQUE du modele au demarrage (et non a chaque requete)
    config = charger_config()
    app.state.config = config
    app.state.limiteur = LimiteurDebit(config.limite_par_minute)
    app.state.service = ServicePrevision(config.dossier_artefacts)
    log.info("Modele %s v%s charge (%s)", app.state.service.info["nom_modele"], app.state.service.version,
             app.state.service.info["alias"])
    yield


app = FastAPI(title="Prevision des ventes - Favorita", version="1.0.0", lifespan=cycle_de_vie,
              description="Prevision hebdomadaire par magasin et par rayon, et quantite de commande conseillee.")


def _config_cors():
    try:
        return charger_config().origines_web
    except RuntimeError:
        return []


app.add_middleware(CORSMiddleware, allow_origins=_config_cors(), allow_methods=["GET", "POST"],
                   allow_headers=["X-API-Key", "Content-Type"], expose_headers=["X-Id-Requete", "X-Temps-ms"])


@app.middleware("http")
async def journal_et_latence(request: Request, call_next):
    """Identifiant par requete (suivi de bout en bout) et temps de traitement mesure."""
    id_requete = request.headers.get("X-Id-Requete") or uuid.uuid4().hex[:12]
    request.state.id_requete = id_requete
    debut = time.perf_counter()
    try:
        reponse = await call_next(request)
    except Exception:  # erreur imprevue : journal complet cote serveur, message discret cote client
        log.exception("Erreur interne [%s] %s %s", id_requete, request.method, request.url.path)
        reponse = JSONResponse({"detail": "Erreur interne du service", "id_requete": id_requete}, status_code=500)
    duree = (time.perf_counter() - debut) * 1000
    reponse.headers["X-Id-Requete"] = id_requete
    reponse.headers["X-Temps-ms"] = f"{duree:.1f}"
    log.info("[%s] %s %s -> %d en %.1f ms", id_requete, request.method, request.url.path, reponse.status_code, duree)
    return reponse


def service(request: Request) -> ServicePrevision:
    return request.app.state.service


@app.get("/health", tags=["supervision"])
def sante(request: Request):
    return {"statut": "ok", "version_modele": request.app.state.service.version}


@app.get("/v1/model-info", tags=["modele"], dependencies=[Depends(verifier_cle)])
def info_modele(svc: ServicePrevision = Depends(service)):
    return svc.info


@app.get("/v1/referentiel", tags=["modele"], dependencies=[Depends(verifier_cle)])
def referentiel(svc: ServicePrevision = Depends(service)):
    return svc.referentiel()


@app.post("/v1/predict", response_model=ReponsePrevision, tags=["prevision"], dependencies=[Depends(verifier_cle)])
def predire(demande: DemandePrevision, request: Request, svc: ServicePrevision = Depends(service)):
    try:
        resultat = svc.predire(demande.store_nbr, demande.family, demande.semaine,
                               demande.scenario.model_dump() if demande.scenario else None)
    except DonneeIntrouvable as err:
        raise HTTPException(404, str(err))
    return {**resultat, "version_modele": svc.version, "id_requete": request.state.id_requete}


@app.post("/v1/predict/magasin", response_model=ReponseMagasin, tags=["prevision"],
          dependencies=[Depends(verifier_cle)])
def bon_de_commande(demande: DemandeMagasin, request: Request, svc: ServicePrevision = Depends(service)):
    try:
        resultat = svc.predire_magasin(demande.store_nbr, demande.semaine)
    except DonneeIntrouvable as err:
        raise HTTPException(404, str(err))
    return {**resultat, "version_modele": svc.version, "id_requete": request.state.id_requete}


@app.get("/v1/historique/magasin", tags=["prevision"], dependencies=[Depends(verifier_cle)])
def historique_magasin(store_nbr: int = Query(..., ge=1, le=54), nb_semaines: int = Query(26, ge=4, le=60),
                       svc: ServicePrevision = Depends(service)):
    try:
        return svc.historique_magasin(store_nbr, nb_semaines)
    except DonneeIntrouvable as err:
        raise HTTPException(404, str(err))


@app.get("/v1/historique", response_model=list[PointHistorique], tags=["prevision"],
         dependencies=[Depends(verifier_cle)])
def historique(store_nbr: int = Query(..., ge=1, le=54), family: str = Query(..., min_length=2, max_length=40),
               nb_semaines: int = Query(26, ge=4, le=60), svc: ServicePrevision = Depends(service)):
    try:
        return svc.historique(store_nbr, family.strip().upper(), nb_semaines)
    except DonneeIntrouvable as err:
        raise HTTPException(404, str(err))
