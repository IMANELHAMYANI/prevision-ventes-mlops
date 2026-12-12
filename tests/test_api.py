"""Tests automatises de l'API : sante, authentification, validation, prevision, scenario, bon de commande.

Ils utilisent les vrais artefacts exportes (python -m src.exporter) ; ils sont sautes s'ils sont absents.
"""
import os

import pytest

from api.config import RACINE

ARTEFACTS = RACINE / "api" / "artefacts"
pytestmark = pytest.mark.skipif(not (ARTEFACTS / "modele.joblib").exists(),
                                reason="artefacts absents : lancer python -m src.exporter")
CLE = "cle-de-test-123"


@pytest.fixture(scope="module")
def client():
    os.environ["CLES_API"] = CLE
    os.environ["LIMITE_PAR_MINUTE"] = "1000"
    from fastapi.testclient import TestClient
    from api.main import app
    with TestClient(app) as c:
        yield c


@pytest.fixture(scope="module")
def exemple(client):
    ref = client.get("/v1/referentiel", headers={"X-API-Key": CLE}).json()
    return {"store_nbr": ref["magasins"][0]["store_nbr"], "family": "PRODUCE", "semaine": ref["semaines"][5]}


def entetes():
    return {"X-API-Key": CLE}


def test_sante_sans_cle(client):
    r = client.get("/health")
    assert r.status_code == 200 and r.json()["statut"] == "ok"
    assert "X-Temps-ms" in r.headers and "X-Id-Requete" in r.headers


def test_cle_absente_ou_fausse(client, exemple):
    assert client.post("/v1/predict", json=exemple).status_code == 401
    assert client.post("/v1/predict", json=exemple, headers={"X-API-Key": "mauvaise"}).status_code == 401


def test_prevision_valide(client, exemple):
    r = client.post("/v1/predict", json=exemple, headers=entetes())
    assert r.status_code == 200
    d = r.json()
    assert d["prevision"] >= 0 and d["commande_conseillee"] >= 0
    assert d["ventes_reelles"] is not None and d["version_modele"]


def test_prevision_deterministe(client, exemple):
    a = client.post("/v1/predict", json=exemple, headers=entetes()).json()["prevision"]
    b = client.post("/v1/predict", json=exemple, headers=entetes()).json()["prevision"]
    assert a == b


@pytest.mark.parametrize("modif", [
    {"store_nbr": 99}, {"family": "INCONNU"}, {"semaine": "2017-06-06"}, {"champ_inattendu": 1},
    {"scenario": {"n_jours_ouverts": 9}}, {"scenario": {"promo_moy": -1}},
])
def test_entrees_invalides(client, exemple, modif):
    r = client.post("/v1/predict", json={**exemple, **modif}, headers=entetes())
    assert r.status_code in (404, 422), r.text


def test_scenario_promo_augmente_la_prevision(client, exemple):
    sans = client.post("/v1/predict", json={**exemple, "scenario": {"promo_moy": 0}}, headers=entetes()).json()
    avec = client.post("/v1/predict", json={**exemple, "scenario": {"promo_moy": 50}}, headers=entetes()).json()
    assert avec["scenario_applique"] and avec["prevision"] >= sans["prevision"]


def test_magasin_ferme(client, exemple):
    r = client.post("/v1/predict", json={**exemple, "scenario": {"n_jours_ouverts": 0}}, headers=entetes()).json()
    assert r["prevision"] == 0 and r["commande_conseillee"] == 0


def test_bon_de_commande(client, exemple):
    r = client.post("/v1/predict/magasin", json={"store_nbr": exemple["store_nbr"], "semaine": exemple["semaine"]},
                    headers=entetes())
    assert r.status_code == 200
    d = r.json()
    assert len(d["lignes"]) > 20 and d["total_commande"] > 0


def test_historique(client, exemple):
    r = client.get("/v1/historique", params={"store_nbr": exemple["store_nbr"], "family": "produce"},
                   headers=entetes())
    assert r.status_code == 200 and len(r.json()) == 26


def test_historique_magasin(client, exemple):
    r = client.get("/v1/historique/magasin", params={"store_nbr": exemple["store_nbr"]}, headers=entetes())
    assert r.status_code == 200
    points = r.json()
    assert len(points) == 26 and all(p["commande_conseillee"] >= 0 for p in points)
