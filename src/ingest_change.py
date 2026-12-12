"""Nettoie la serie du cours USD/MAD telechargee depuis Bank Al-Maghrib.

Entree : data/raw/bam/usd_mad.csv, telecharge a la main (voir README).
Le script accepte un separateur ',' ou ';', une virgule decimale, et des colonnes nommees
par exemple 'Date' et 'Cours' (ou 'Moyen', 'USD', 'Valeur'...).
Sortie : data/interim/usd_mad.csv (date, usd_mad), triee et sans doublon.
"""
import re

import pandas as pd

from src.utils import INTERIM, RAW, journal

FICHIER = RAW / "bam" / "usd_mad.csv"
log = journal("ingest_change")


def trouver_colonne(colonnes, motifs):
    for c in colonnes:
        if any(re.search(m, str(c), re.IGNORECASE) for m in motifs):
            return c
    return None


def main():
    if not FICHIER.exists():
        raise FileNotFoundError(
            f"{FICHIER} introuvable. Telechargez le cours de reference USD/MAD sur bkam.ma "
            "et enregistrez-le sous ce nom (colonnes date et cours), voir README."
        )

    brut = pd.read_csv(FICHIER, sep=None, engine="python", dtype=str, encoding_errors="replace")
    col_date = trouver_colonne(brut.columns, [r"date", r"jour", r"p[ée]riode"])
    col_cours = trouver_colonne(brut.columns, [r"cours", r"moyen", r"usd", r"valeur", r"taux"])
    if col_date is None or col_cours is None:
        raise ValueError(f"Colonnes date/cours introuvables dans {list(brut.columns)}")

    df = pd.DataFrame({
        "date": pd.to_datetime(brut[col_date].str.strip(), dayfirst=True, errors="coerce"),
        "usd_mad": pd.to_numeric(
            brut[col_cours].str.replace(r"\s", "", regex=True).str.replace(",", "."),
            errors="coerce",
        ),
    }).dropna()

    hors_bornes = ~df["usd_mad"].between(5, 15)   # garde-fou : le dirham n'a jamais quitte cette plage
    if hors_bornes.any():
        log.warning("%d valeurs hors plage [5, 15] retirees", int(hors_bornes.sum()))
        df = df[~hors_bornes]
    if df.empty:
        raise ValueError("Aucune valeur exploitable dans le fichier Bank Al-Maghrib")

    df = df.drop_duplicates("date").sort_values("date")
    INTERIM.mkdir(parents=True, exist_ok=True)
    df.to_csv(INTERIM / "usd_mad.csv", index=False, date_format="%Y-%m-%d")
    log.info("usd_mad.csv : %d dates, du %s au %s, moyenne %.4f MAD pour 1 USD",
             len(df), df["date"].min().date(), df["date"].max().date(), df["usd_mad"].mean())


if __name__ == "__main__":
    main()
