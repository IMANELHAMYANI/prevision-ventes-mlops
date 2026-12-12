"""Authentification par cle d'API et limite de debit (fenetre glissante d'une minute, par cle)."""
import hmac
import time
from collections import defaultdict, deque
from threading import Lock

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import APIKeyHeader

entete_cle = APIKeyHeader(name="X-API-Key", auto_error=False, description="cle d'acces au service")


class LimiteurDebit:
    def __init__(self, par_minute: int):
        self.par_minute = par_minute
        self._appels: dict[str, deque] = defaultdict(deque)
        self._verrou = Lock()

    def autoriser(self, cle: str) -> bool:
        maintenant = time.monotonic()
        with self._verrou:
            file = self._appels[cle]
            while file and maintenant - file[0] > 60:
                file.popleft()
            if len(file) >= self.par_minute:
                return False
            file.append(maintenant)
            return True


def verifier_cle(request: Request, cle: str | None = Depends(entete_cle)) -> str:
    config = request.app.state.config
    # comparaison a temps constant : ne revele pas, par le temps de reponse, combien de caracteres sont justes
    if not cle or not any(hmac.compare_digest(cle, c) for c in config.cles_api):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Cle d'API absente ou invalide",
                            headers={"WWW-Authenticate": "ApiKey"})
    if not request.app.state.limiteur.autoriser(cle):
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Trop de requetes : reessayez dans une minute")
    return cle
