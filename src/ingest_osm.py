"""Compte les commerces alimentaires autour de chaque ville avec OpenStreetMap (API Overpass).

Limite assumee : OpenStreetMap decrit la situation d'aujourd'hui, pas celle de 2013-2017.
La variable sert donc d'indicateur statique de concurrence par ville. La date d'extraction est gardee.
Sortie : data/external/osm.csv (ville, nb_supermarches, nb_commerces_alim, date_extraction).
"""
import time
from datetime import date

import pandas as pd
import requests

from src.utils import EXTERNAL, REF, charger_params, journal

SERVEURS = [
    "https://overpass-api.de/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
]
FILTRES = {
    "nb_supermarches": r'["shop"="supermarket"]',
    "nb_commerces_alim": r'["shop"~"^(convenience|grocery|greengrocer|butcher|bakery|deli)$"]',
}
log = journal("ingest_osm")


def compter(session, filtre, lat, lon, rayon, essais=4):
    requete = (
        f"[out:json][timeout:90];"
        f"nwr{filtre}(around:{rayon},{lat},{lon});"
        f"out count;"
    )
    for essai in range(1, essais + 1):
        serveur = SERVEURS[(essai - 1) % len(SERVEURS)]
        try:
            r = session.post(serveur, data={"data": requete}, timeout=120)
            r.raise_for_status()
            return int(r.json()["elements"][0]["tags"]["total"])
        except (requests.RequestException, KeyError, IndexError, ValueError) as err:
            if essai == essais:
                raise RuntimeError(f"Overpass inaccessible : {err}") from err
            log.warning("essai %d echoue sur %s (%s), nouvel essai", essai, serveur, err)
            time.sleep(10 * essai)


def main():
    rayon = charger_params()["osm"]["rayon_m"]
    villes = pd.read_csv(REF / "villes.csv")
    lignes = []
    with requests.Session() as session:
        session.headers["User-Agent"] = "projet-mlops-emsi/1.0 (usage pedagogique)"
        for v in villes.itertuples(index=False):
            ligne = {"ville": v.ville}
            for colonne, filtre in FILTRES.items():
                ligne[colonne] = compter(session, filtre, v.latitude, v.longitude, rayon)
                time.sleep(2)
            log.info("%-14s %s", v.ville, {k: ligne[k] for k in FILTRES})
            lignes.append(ligne)

    osm = pd.DataFrame(lignes)
    osm["date_extraction"] = date.today().isoformat()
    EXTERNAL.mkdir(parents=True, exist_ok=True)
    osm.to_csv(EXTERNAL / "osm.csv", index=False)
    log.info("osm.csv : %d villes", len(osm))


if __name__ == "__main__":
    main()
