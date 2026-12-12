"""Configuration du service, lue dans les variables d'environnement (ou le fichier .env).

Aucun secret n'est ecrit dans le code ni copie dans l'image Docker : la cle d'API arrive par l'environnement.
"""
import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

RACINE = Path(__file__).resolve().parents[1]
load_dotenv(RACINE / ".env")


def _liste(nom: str, defaut: str = "") -> list:
    return [x.strip() for x in os.environ.get(nom, defaut).split(",") if x.strip()]


@dataclass(frozen=True)
class Config:
    cles_api: list = field(default_factory=lambda: _liste("CLES_API"))
    dossier_artefacts: Path = Path(os.environ.get("DOSSIER_ARTEFACTS", RACINE / "api" / "artefacts"))
    limite_par_minute: int = int(os.environ.get("LIMITE_PAR_MINUTE", "120"))
    origines_web: list = field(default_factory=lambda: _liste(
        "ORIGINES_WEB", "http://localhost:8000,http://127.0.0.1:8000,http://localhost:8081,http://localhost:8082"))


def charger_config() -> Config:
    config = Config()
    if not config.cles_api:
        raise RuntimeError("Aucune cle d'API : definissez CLES_API dans .env (voir .env.exemple)")
    return config
