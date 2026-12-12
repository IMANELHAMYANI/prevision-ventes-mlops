"""Client du service de prevision : appels HTTP, messages d'erreur clairs, copie locale pour le mode hors ligne.

Quand le service ne repond pas (arrete, reseau coupe, delai depasse), on sert la derniere reponse
conservee pour la meme demande, en le signalant a l'utilisateur avec sa date.
"""
from dataclasses import dataclass
from typing import Any, Optional

import requests
from django.conf import settings

from .models import Consultation, ReponseConservee


@dataclass
class Resultat:
    donnees: Any = None
    hors_ligne: bool = False          # donnees servies depuis la copie locale
    date_copie: Any = None
    erreur: Optional[str] = None      # message destine a l'utilisateur
    code: Optional[int] = None

    @property
    def ok(self) -> bool:
        return self.donnees is not None


MESSAGES = {
    401: "L'application n'a pas pu se connecter au service de prévision (accès refusé). Prévenez le responsable informatique.",
    404: "Aucune donnée pour ce magasin, ce rayon ou cette semaine.",
    422: "Cette demande n'est pas valide. Vérifiez le magasin, le rayon et la semaine choisis.",
    429: "Trop de demandes en une minute. Patientez un instant puis réessayez.",
}
INDISPONIBLE = "Le service de prévision ne répond pas."


class ClientPrevision:
    def __init__(self):
        self.url = settings.PREVISION_API_URL.rstrip("/")
        self.entetes = {"X-API-Key": settings.PREVISION_API_CLE}
        self.delai = settings.PREVISION_API_DELAI_S

    def _appel(self, methode: str, chemin: str, cle_copie: Optional[str] = None, **kwargs) -> Resultat:
        try:
            r = requests.request(methode, f"{self.url}{chemin}", headers=self.entetes, timeout=self.delai, **kwargs)
        except requests.RequestException:
            return self._copie(cle_copie, INDISPONIBLE)
        if r.status_code == 200:
            donnees = r.json()
            if cle_copie:
                ReponseConservee.objects.update_or_create(cle=cle_copie, defaults={"contenu": donnees})
            return Resultat(donnees=donnees, code=200)
        if r.status_code >= 500:
            return self._copie(cle_copie, "Le service de prévision a rencontré une erreur.")
        return Resultat(erreur=MESSAGES.get(r.status_code, f"Réponse inattendue du service ({r.status_code})."),
                        code=r.status_code)

    @staticmethod
    def _copie(cle: Optional[str], message: str) -> Resultat:
        copie = ReponseConservee.objects.filter(cle=cle).first() if cle else None
        if copie:
            return Resultat(donnees=copie.contenu, hors_ligne=True, date_copie=copie.date, erreur=message)
        return Resultat(erreur=message + " Aucune copie n'est enregistrée pour cette demande : réessayez dans quelques instants.")

    # ------------------------------------------------------------------ appels
    def info(self) -> Resultat:
        return self._appel("GET", "/v1/model-info", "info")

    def referentiel(self) -> Resultat:
        return self._appel("GET", "/v1/referentiel", "referentiel")

    def magasin(self, store: int, semaine: str) -> Resultat:
        return self._appel("POST", "/v1/predict/magasin", f"magasin:{store}:{semaine}",
                           json={"store_nbr": store, "semaine": semaine})

    def rayon(self, store: int, family: str, semaine: str, scenario: Optional[dict] = None) -> Resultat:
        corps = {"store_nbr": store, "family": family, "semaine": semaine}
        if scenario:
            corps["scenario"] = scenario
        cle = None if scenario else f"rayon:{store}:{family}:{semaine}"
        return self._appel("POST", "/v1/predict", cle, json=corps)

    def historique_magasin(self, store: int) -> Resultat:
        return self._appel("GET", "/v1/historique/magasin", f"historique_magasin:{store}",
                           params={"store_nbr": store, "nb_semaines": 26})

    def historique(self, store: int, family: str) -> Resultat:
        return self._appel("GET", "/v1/historique", f"historique:{store}:{family}",
                           params={"store_nbr": store, "family": family, "nb_semaines": 26})


def journaliser(type_: str, resultat: Resultat, magasin=None, rayon="", semaine=None, hypotheses=None):
    donnees = resultat.donnees if isinstance(resultat.donnees, dict) else {}
    prevision = donnees.get("prevision")
    commande = donnees.get("commande_conseillee", donnees.get("total_commande"))
    Consultation.objects.create(
        prevision=prevision, commande=commande, hypotheses=hypotheses or None,
        type=type_, magasin=magasin, rayon=rayon or "", semaine=semaine, reussie=resultat.ok,
        hors_ligne=resultat.hors_ligne, version_modele=str(donnees.get("version_modele", ""))[:20],
        id_requete=str(donnees.get("id_requete", ""))[:20], message=(resultat.erreur or "")[:300],
    )
