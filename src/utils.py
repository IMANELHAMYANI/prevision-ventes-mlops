"""Fonctions communes : chemins, parametres, journal, ecriture JSON."""
import json
import logging
from pathlib import Path

import yaml

RACINE = Path(__file__).resolve().parents[1]
DATA = RACINE / "data"
RAW = DATA / "raw"
REF = DATA / "ref"
EXTERNAL = DATA / "external"
INTERIM = DATA / "interim"
PROCESSED = DATA / "processed"
REPORTS = RACINE / "reports"


def charger_params() -> dict:
    with open(RACINE / "params.yaml", encoding="utf-8") as f:
        return yaml.safe_load(f)


def journal(nom: str) -> logging.Logger:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s : %(message)s",
        datefmt="%H:%M:%S",
    )
    return logging.getLogger(nom)


def ecrire_json(obj: dict, chemin: Path) -> None:
    chemin.parent.mkdir(parents=True, exist_ok=True)
    chemin.write_text(json.dumps(obj, indent=2, ensure_ascii=False, default=str), encoding="utf-8")
