"""Telecharge la meteo quotidienne NASA POWER pour chaque ville des magasins.

Source : https://power.larc.nasa.gov (API publique, sans cle).
Sortie : data/external/meteo.csv (date, ville, temp_moy, temp_max, pluie_mm).
"""
import time

import numpy as np
import pandas as pd
import requests

from src.utils import EXTERNAL, REF, charger_params, journal

URL = "https://power.larc.nasa.gov/api/temporal/daily/point"
RENOMMAGE = {"T2M": "temp_moy", "T2M_MAX": "temp_max", "PRECTOTCORR": "pluie_mm"}
log = journal("ingest_meteo")


def telecharger_ville(session, ville, lat, lon, debut, fin, parametres, essais=4):
    requete = {
        "parameters": ",".join(parametres),
        "community": "AG",
        "latitude": lat,
        "longitude": lon,
        "start": debut,
        "end": fin,
        "format": "JSON",
    }
    for essai in range(1, essais + 1):
        try:
            r = session.get(URL, params=requete, timeout=120)
            r.raise_for_status()
            series = r.json()["properties"]["parameter"]
            break
        except (requests.RequestException, KeyError, ValueError) as err:
            if essai == essais:
                raise RuntimeError(f"NASA POWER inaccessible pour {ville} : {err}") from err
            log.warning("%s : essai %d echoue (%s), nouvel essai", ville, essai, err)
            time.sleep(5 * essai)

    df = pd.DataFrame(series)
    df.index = pd.to_datetime(df.index, format="%Y%m%d")
    df = df.replace(-999.0, np.nan).rename(columns=RENOMMAGE)   # -999 = valeur manquante chez NASA
    df.index.name = "date"
    df["ville"] = ville
    return df.reset_index()


def main():
    p = charger_params()
    debut = p["donnees"]["debut"].replace("-", "")
    fin = p["donnees"]["fin"].replace("-", "")
    villes = pd.read_csv(REF / "villes.csv")

    morceaux = []
    with requests.Session() as session:
        for v in villes.itertuples(index=False):
            df = telecharger_ville(session, v.ville, v.latitude, v.longitude, debut, fin,
                                   p["meteo"]["parametres"])
            log.info("%-14s %5d jours, %d valeurs manquantes", v.ville, len(df),
                     int(df.isna().sum().sum()))
            morceaux.append(df)
            time.sleep(1)   # politesse envers l'API

    meteo = pd.concat(morceaux, ignore_index=True)
    EXTERNAL.mkdir(parents=True, exist_ok=True)
    meteo.to_csv(EXTERNAL / "meteo.csv", index=False)
    log.info("meteo.csv : %d lignes, %d villes", len(meteo), meteo["ville"].nunique())


if __name__ == "__main__":
    main()
