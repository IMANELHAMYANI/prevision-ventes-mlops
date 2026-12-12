"""Tests de l'application web, avec un faux service de prevision (aucune dependance a l'API reelle).

Lancement : python manage.py test
"""
import json
from unittest import mock

import requests
from django.test import TestCase

from . import contexte
from .assistant import repondre

REF = {"magasins": [{"store_nbr": 44, "city": "Quito", "type": "A", "cluster": 5}],
       "rayons": ["PRODUCE", "BEVERAGES"], "perissables": ["PRODUCE"], "semaines": ["2017-06-05", "2017-06-12"]}


def ligne(family, perissable, commande=100.0):
    return {"store_nbr": 44, "family": family, "semaine": "2017-06-05", "prevision": 95.0,
            "commande_conseillee": commande, "coefficient_commande": 1.05, "regle_actuelle": 90.0,
            "ventes_reelles": 98.0, "ecart_cout_mad": 12.5, "perissable": perissable, "scenario_applique": False,
            "promo_prevue": 3.0 if family == "BEVERAGES" else 0.0, "jours_ouverts": 7, "feries": 0}


MAGASIN = {"store_nbr": 44, "semaine": "2017-06-05", "lignes": [ligne("BEVERAGES", False, 300), ligne("PRODUCE", True)],
           "total_commande": 400.0, "total_regle_actuelle": 180.0, "ecart_cout_total_mad": 25.0,
           "version_modele": "3", "id_requete": "abc"}
INFO = {"version": "3", "alias": "champion", "date_export": "2026-12-12T20:00:00", "metriques": {},
        "semaines_servies": ["2016-09-05", "2017-08-07"]}


class FausseReponse:
    def __init__(self, code, contenu):
        self.status_code, self._contenu, self.headers = code, contenu, {"X-Id-Requete": "t1"}

    def json(self):
        return self._contenu


def faux_service(methode, url, **kwargs):
    if url.endswith("/v1/referentiel"):
        return FausseReponse(200, REF)
    if url.endswith("/v1/model-info"):
        return FausseReponse(200, INFO)
    if url.endswith("/v1/predict/magasin"):
        return FausseReponse(200, MAGASIN)
    if url.endswith("/v1/predict"):
        corps = kwargs["json"]
        if corps["family"] not in REF["rayons"]:
            return FausseReponse(404, {"detail": "introuvable"})
        return FausseReponse(200, {**ligne(corps["family"], corps["family"] == "PRODUCE"),
                                   "version_modele": "3", "id_requete": "x"})
    if url.endswith("/v1/historique/magasin"):
        return FausseReponse(200, [{"semaine": "2017-05-29", "ventes_reelles": 900.0, "prevision": 920.0,
                                    "commande_conseillee": 960.0, "regle_actuelle": 880.0},
                                   {"semaine": "2017-06-05", "ventes_reelles": 980.0, "prevision": 950.0,
                                    "commande_conseillee": 990.0, "regle_actuelle": 900.0}])
    if url.endswith("/v1/historique"):
        return FausseReponse(200, [{"semaine": "2017-05-29", "ventes_reelles": 90.0, "prevision": 92.0,
                                    "regle_actuelle": 88.0},
                                   {"semaine": "2017-06-05", "ventes_reelles": 98.0, "prevision": 95.0,
                                    "regle_actuelle": 90.0}])
    return FausseReponse(404, {})


def service_coupe(*args, **kwargs):
    raise requests.ConnectionError("refuse")


class Pages(TestCase):
    def setUp(self):
        contexte._cache["t"] = 0

    @mock.patch("commandes.client_api.requests.request", side_effect=faux_service)
    def test_bon_de_commande(self, _):
        r = self.client.get("/commande/?magasin=44&semaine=2017-06-05")
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "Commandez")
        self.assertContains(r, "Fruits et légumes")          # rayon traduit
        self.assertContains(r, "Promo")                      # promotion signalee
        self.assertContains(r, "version 3 du modèle")        # version du modele affichee (discretement)
        self.assertContains(r, "data-chat")                   # assistant disponible en fenetre de discussion

    @mock.patch("commandes.client_api.requests.request", side_effect=faux_service)
    def test_tableau_de_bord(self, _):
        r = self.client.get("/?magasin=44&semaine=2017-06-05")
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "unités à commander")
        self.assertContains(r, "<svg")

    @mock.patch("commandes.client_api.requests.request", side_effect=faux_service)
    def test_formulaire_vide(self, _):
        r = self.client.get("/prevision/")
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "Lancer la prévision")
        self.assertContains(r, "Votre prévision s'affichera ici")

    @mock.patch("commandes.client_api.requests.request", side_effect=faux_service)
    def test_lancer_prevision_et_historique(self, _):
        r = self.client.get("/prevision/?magasin=44&rayon=PRODUCE&semaine=2017-06-05&lancer=1&jours=&feries=")
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "Commandez <strong>")
        h = self.client.get("/historique/")
        self.assertContains(h, "Fruits et légumes")
        self.assertContains(h, "Réussie")

    @mock.patch("commandes.client_api.requests.request", side_effect=faux_service)
    def test_prevision_avec_hypotheses(self, mock_req):
        r = self.client.get("/prevision/?magasin=44&rayon=PRODUCE&semaine=2017-06-05&lancer=1&promo=25&jours=6&feries=")
        self.assertContains(r, "Avec vos hypothèses")
        scenarios = [c.kwargs["json"]["scenario"] for c in mock_req.call_args_list
                     if "scenario" in (c.kwargs.get("json") or {})]
        self.assertEqual(scenarios, [{"promo_moy": 25, "n_jours_ouverts": 6}])

    @mock.patch("commandes.client_api.requests.request", side_effect=faux_service)
    def test_valeurs_aberrantes_ignorees(self, mock_req):
        r = self.client.get("/prevision/?magasin=44&rayon=PRODUCE&semaine=2017-06-05&lancer=1&promo=-5&jours=12")
        self.assertEqual(r.status_code, 200)
        self.assertNotContains(r, "Avec vos hypothèses")

    @mock.patch("commandes.client_api.requests.request", side_effect=service_coupe)
    def test_service_coupe_sans_copie(self, _):
        r = self.client.get("/commande/")
        self.assertEqual(r.status_code, 503)
        self.assertContains(r, "ne répond pas", status_code=503)

    def test_service_coupe_avec_copie(self):
        with mock.patch("commandes.client_api.requests.request", side_effect=faux_service):
            self.client.get("/commande/?magasin=44&semaine=2017-06-05")
        contexte._cache["t"] = 0
        with mock.patch("commandes.client_api.requests.request", side_effect=service_coupe):
            r = self.client.get("/commande/?magasin=44&semaine=2017-06-05")
        self.assertEqual(r.status_code, 200)                 # servi depuis la copie locale
        self.assertContains(r, "dernière version enregistrée")

    @mock.patch("commandes.client_api.requests.request", side_effect=faux_service)
    def test_export_excel(self, _):
        r = self.client.get("/commande/export.csv?magasin=44&semaine=2017-06-05")
        self.assertEqual(r.status_code, 200)
        self.assertIn("Commande conseillée", r.content.decode("utf-8-sig"))

class Assistant(TestCase):
    def test_question_documentee(self):
        r = repondre("pourquoi on commande plus que la prevision", "2017-06-05")
        self.assertEqual(r["source"], "base")
        self.assertEqual(r["sujet"], "commande")

    def test_faute_de_frappe(self):
        self.assertEqual(repondre("comment tester une promo", "2017-06-05")["sujet"], "promo")

    def test_question_hors_sujet(self):
        self.assertEqual(repondre("quel temps fait il a Rabat demain", "2017-06-05")["source"], "inconnu")

    @mock.patch("commandes.client_api.requests.request", side_effect=faux_service)
    def test_prevision_par_le_service(self, _):
        r = repondre("prévision magasin 44 fruits et légumes", "2017-06-05")
        self.assertEqual(r["source"], "service")
        self.assertIn("Magasin 44", r["texte"])
