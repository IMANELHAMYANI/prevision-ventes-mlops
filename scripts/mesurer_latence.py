"""Mesure la latence de l'API en fonctionnement : N appels a /v1/predict, percentiles p50, p95, p99.

Usage : python scripts/mesurer_latence.py --url http://127.0.0.1:8001 --n 200
La cle est lue dans .env (premiere valeur de CLES_API).
"""
import argparse
import json
import os
import random
import statistics
import time
from pathlib import Path

import requests
from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parents[1] / ".env")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default="http://127.0.0.1:8001")
    parser.add_argument("--n", type=int, default=200)
    args = parser.parse_args()
    cle = os.environ["CLES_API"].split(",")[0].strip()
    h = {"X-API-Key": cle}

    r = requests.get(f"{args.url}/v1/referentiel", headers=h, timeout=10)
    if r.status_code != 200:
        raise SystemExit(f"L'API refuse /v1/referentiel : HTTP {r.status_code} - {r.text[:200]}\n"
                         "401 : la cle de .env ne correspond pas a celle chargee par l'API (relancer uvicorn) ; "
                         "429 : limite de debit atteinte (attendre une minute).")
    ref = r.json()
    random.seed(0)
    durees, serveur = [], []
    with requests.Session() as s:
        for _ in range(args.n):
            corps = {"store_nbr": random.choice(ref["magasins"])["store_nbr"],
                     "family": random.choice(ref["rayons"]), "semaine": random.choice(ref["semaines"])}
            t0 = time.perf_counter()
            r = s.post(f"{args.url}/v1/predict", json=corps, headers=h, timeout=10)
            durees.append((time.perf_counter() - t0) * 1000)
            serveur.append(float(r.headers.get("X-Temps-ms", "nan")))
    q = statistics.quantiles(durees, n=100)
    resultat = {"n": args.n, "p50_ms": round(q[49], 1), "p95_ms": round(q[94], 1), "p99_ms": round(q[98], 1),
                "moyenne_ms": round(statistics.mean(durees), 1),
                "temps_serveur_moyen_ms": round(statistics.mean(serveur), 1)}
    print(json.dumps(resultat, indent=2))
    Path("reports").mkdir(exist_ok=True)
    Path("reports/latence.json").write_text(json.dumps(resultat, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
