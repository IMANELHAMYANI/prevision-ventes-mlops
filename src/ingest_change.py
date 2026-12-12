"""Nettoie la serie du cours USD/MAD relevee sur Bank Al-Maghrib (cours de reference).

Entree : data/raw/bam/usd_mad.csv, releve a la main sur bkam.ma (voir README).
Deux formats acceptes, separateur ';' ou ',' et virgule decimale :
  - Date;Achat;Vente   (dates anciennes : BAM publie un cours d'achat et un cours de vente)
  - Date;Cours         (dates recentes : BAM publie directement un cours moyen)
Avec Achat et Vente, le cours retenu est leur moyenne.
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


def en_nombre(serie: pd.Series) -> pd.Series:
    return pd.to_numeric(serie.str.replace(r"\s", "", regex=True).str.replace(",", "."), errors="coerce")


def main():
    if not FICHIER.exists():
        raise FileNotFoundError(
            f"{FICHIER} introuvable. Relevez le cours USD/MAD sur bkam.ma "
            "(Marches > Marche des changes > Cours de change > Cours de reference), voir README."
        )

    brut = pd.read_csv(FICHIER, sep=None, engine="python", dtype=str, encoding_errors="replace")
    col_date = trouver_colonne(brut.columns, [r"date", r"jour"])
    col_achat = trouver_colonne(brut.columns, [r"achat"])
    col_vente = trouver_colonne(brut.columns, [r"vente"])
    col_cours = trouver_colonne(brut.columns, [r"cours", r"moyen", r"usd", r"valeur", r"taux"])
    if col_date is None:
        raise ValueError(f"Colonne date introuvable dans {list(brut.columns)}")

    if col_achat is not None and col_vente is not None:
        cours = (en_nombre(brut[col_achat]) + en_nombre(brut[col_vente])) / 2
        log.info("Format achat/vente : cours retenu = moyenne des deux")
    elif col_cours is not None:
        cours = en_nombre(brut[col_cours])
    else:
        raise ValueError(f"Colonnes de cours introuvables dans {list(brut.columns)}")

    df = pd.DataFrame({
        "date": pd.to_datetime(brut[col_date].str.strip(), dayfirst=True, errors="coerce"),
        "usd_mad": cours,
    }).dropna()

    hors_bornes = ~df["usd_mad"].between(5, 15)   # garde-fou contre une faute de frappe
    if hors_bornes.any():
        log.warning("%d valeurs hors plage [5, 15] retirees", int(hors_bornes.sum()))
        df = df[~hors_bornes]
    if df.empty:
        raise ValueError("Aucune valeur exploitable dans le fichier Bank Al-Maghrib")

    df = df.drop_duplicates("date").sort_values("date")
    INTERIM.mkdir(parents=True, exist_ok=True)
    df.to_csv(INTERIM / "usd_mad.csv", index=False, date_format="%Y-%m-%d", float_format="%.4f")
    log.info("usd_mad.csv : %d dates, du %s au %s, moyenne %.4f MAD pour 1 USD",
             len(df), df["date"].min().date(), df["date"].max().date(), df["usd_mad"].mean())


if __name__ == "__main__":
    main()
