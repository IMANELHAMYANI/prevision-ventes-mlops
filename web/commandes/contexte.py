"""Informations communes a toutes les pages : version du modele servi et etat du service."""
import time
from datetime import date

from .client_api import ClientPrevision

_cache = {"t": 0.0, "info": None, "hors_ligne": False}


def etat_service(request):
    if time.monotonic() - _cache["t"] > 30:            # on ne redemande la version qu'une fois toutes les 30 s
        r = ClientPrevision().info()
        _cache.update(t=time.monotonic(), info=r.donnees, hors_ligne=not r.ok or r.hors_ligne)
    info = _cache["info"] or {}
    try:
        mise_en_service = date.fromisoformat((info.get("date_export") or "")[:10])
    except ValueError:
        mise_en_service = None
    return {
        "modele_version": info.get("version"),
        "modele_alias": info.get("alias"),
        "modele_date": mise_en_service,
        "service_hors_ligne": _cache["hors_ligne"],
    }
