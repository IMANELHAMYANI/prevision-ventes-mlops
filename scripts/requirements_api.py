"""Ecrit requirements-api.txt : les seules dependances de l'API, aux versions exactes de requirements.txt.

Les memes versions que l'environnement d'entrainement sont indispensables : un modele scikit-learn / LightGBM
enregistre avec une version se recharge mal (ou pas) avec une autre.
Usage : python scripts/requirements_api.py
"""
import re
from pathlib import Path

RACINE = Path(__file__).resolve().parents[1]
PAQUETS = ["fastapi", "uvicorn", "pandas", "numpy", "pyarrow", "scikit-learn", "scipy", "lightgbm", "joblib",
           "python-dotenv", "pyyaml"]


def normaliser(nom: str) -> str:
    return re.sub(r"[-_.]+", "-", nom).lower()


def main():
    figees = {}
    for ligne in (RACINE / "requirements.txt").read_text(encoding="utf-16" if (RACINE / "requirements.txt").read_bytes()[:2] in (b"\xff\xfe", b"\xfe\xff") else "utf-8").splitlines():
        if "==" in ligne:
            nom, version = ligne.strip().split("==", 1)
            figees[normaliser(nom)] = version
    manquants = [p for p in PAQUETS if normaliser(p) not in figees]
    if manquants:
        raise SystemExit(f"Absents de requirements.txt : {manquants}. Lancez d'abord : pip freeze > requirements.txt")
    lignes = [f"{p}=={figees[normaliser(p)]}" for p in PAQUETS]
    (RACINE / "requirements-api.txt").write_text(
        "# Dependances de l'image Docker de l'API (generees par scripts/requirements_api.py)\n" + "\n".join(lignes) + "\n",
        encoding="utf-8")
    print("\n".join(lignes))


if __name__ == "__main__":
    main()
