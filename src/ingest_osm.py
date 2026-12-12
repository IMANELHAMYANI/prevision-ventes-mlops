"""Compte les commerces alimentaires autour de chaque ville avec OpenStreetMap (API Overpass).

Une seule requete recupere tous les commerces alimentaires de l'Equateur (avec leur position),
puis le comptage dans un rayon autour de chaque centre-ville se fait localement (distance de haversine).
Cela evite d'envoyer des dizaines de requetes a des serveurs publics souvent surcharges.

Limite assumee : OpenStreetMap decrit la situation d'aujourd'hui, pas celle de 2013-2017.
La variable sert d'indicateur statique de concurrence par ville. La date d'extraction est gardee.
Sortie : data/external/osm.csv (ville, nb_supermarches, nb_commerces_alim, date_extraction).
"""
import time
from datetime import date

import numpy as np
import pandas as pd
import requests

from src.utils import EXTERNAL, REF, charger_params, journal

SERVEURS = [
    "https://overpass-api.de/api/interpreter",
    "https://overpass.private.coffee/api/interpreter",
    "https://maps.mail.ru/osm/tools/overpass/api/interpreter",
]
REQUETE = """
[out:json][timeout:300];
area["ISO3166-1"="EC"][admin_level=2]->.ec;
nwr["shop"~"^(supermarket|convenience|grocery|greengrocer|butcher|bakery|deli)$"](area.ec);
out center tags;
"""
RAYON_TERRE_M = 6_371_000
log = journal("ingest_osm")


def telecharger_commerces(essais_par_serveur=2) -> pd.DataFrame:
    """Une ligne par commerce : type de commerce, latitude, longitude."""
    with requests.Session() as session:
        session.headers["User-Agent"] = "projet-mlops-emsi/1.0 (usage pedagogique)"
        derniere_erreur = None
        for tour in range(essais_par_serveur):
            for serveur in SERVEURS:
                try:
                    r = session.post(serveur, data={"data": REQUETE}, timeout=360)
                    r.raise_for_status()
                    elements = r.json()["elements"]
                    log.info("%d commerces recus de %s", len(elements), serveur)
                    return lire_elements(elements)
                except (requests.RequestException, KeyError, ValueError) as err:
                    derniere_erreur = err
                    log.warning("echec sur %s (%s)", serveur, str(err)[:120])
                    time.sleep(20 * (tour + 1))
    raise RuntimeError(f"Aucun serveur Overpass n'a repondu : {derniere_erreur}")


def lire_elements(elements: list) -> pd.DataFrame:
    """Les noeuds ont lat/lon ; les batiments (ways, relations) ont un centre."""
    lignes = []
    for e in elements:
        pos = e if "lat" in e else e.get("center")
        if pos:
            lignes.append({"shop": e.get("tags", {}).get("shop"), "lat": pos["lat"], "lon": pos["lon"]})
    return pd.DataFrame(lignes, columns=["shop", "lat", "lon"])


def distances_m(lat0, lon0, lats, lons) -> np.ndarray:
    """Distance de haversine (metres) entre un point et un tableau de points."""
    p0, l0 = np.radians(lat0), np.radians(lon0)
    p, l = np.radians(lats), np.radians(lons)
    a = np.sin((p - p0) / 2) ** 2 + np.cos(p0) * np.cos(p) * np.sin((l - l0) / 2) ** 2
    return 2 * RAYON_TERRE_M * np.arcsin(np.sqrt(a))


def compter_autour(commerces: pd.DataFrame, villes: pd.DataFrame, rayon: float) -> pd.DataFrame:
    est_super = commerces["shop"].eq("supermarket").to_numpy()
    lignes = []
    for v in villes.itertuples(index=False):
        proche = distances_m(v.latitude, v.longitude, commerces["lat"].to_numpy(), commerces["lon"].to_numpy()) <= rayon
        lignes.append({
            "ville": v.ville,
            "nb_supermarches": int((proche & est_super).sum()),
            "nb_commerces_alim": int((proche & ~est_super).sum()),
        })
    return pd.DataFrame(lignes)


def main():
    rayon = charger_params()["osm"]["rayon_m"]
    villes = pd.read_csv(REF / "villes.csv")
    commerces = telecharger_commerces()
    osm = compter_autour(commerces, villes, rayon)
    for ligne in osm.itertuples(index=False):
        log.info("%-14s supermarches %4d | autres commerces alimentaires %5d",
                 ligne.ville, ligne.nb_supermarches, ligne.nb_commerces_alim)
    osm["date_extraction"] = date.today().isoformat()
    EXTERNAL.mkdir(parents=True, exist_ok=True)
    osm.to_csv(EXTERNAL / "osm.csv", index=False)
    log.info("osm.csv : %d villes", len(osm))


if __name__ == "__main__":
    main()
