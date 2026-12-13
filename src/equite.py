"""Equite (Fairlearn) : le modele sert-il aussi bien tous les magasins et tous les rayons ?

Ici, pas de personnes : l'equite porte sur la qualite de service. Si le modele sous-prevoit
systematiquement les petits magasins, leurs clients trouvent plus souvent des rayons vides.

Groupes compares, sur les 23 semaines de test :
  taille du magasin   petits / moyens / grands (tiers des ventes hebdomadaires moyennes)
  type de magasin     A a E (format Favorita)
  categorie de rayon  frais (perissable) / epicerie et bazar

Mesures par groupe (MetricFrame de Fairlearn) :
  prevision : erreur (WAPE) et biais (sur-prevision si positif)
  commande  : taux de rupture (part des ventes que la commande n'aurait pas couvertes) et taux d'invendus
  reference : erreur de la regle actuelle (moyenne des 4 semaines), pour verifier que le modele
              ameliore chaque groupe et pas seulement la moyenne

Un groupe est signale si son erreur depasse de plus de 25 % l'erreur globale, si son biais depasse ±5 %,
ou si le modele y fait moins bien que la regle actuelle (seuils dans params.yaml > equite).
Sorties : reports/equite/par_groupe.csv, resume.json, erreur_par_groupe.png
"""
import json

import matplotlib
import numpy as np
import pandas as pd
from fairlearn.metrics import MetricFrame

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from src.couts import charger_rayons  # noqa: E402
from src.utils import PROCESSED, REPORTS, charger_params, ecrire_json, journal  # noqa: E402

DOSSIER = REPORTS / "equite"
VERT, ENCRE, DOUX, TRAIT, ROUGE = "#1F8A5B", "#142420", "#5B6B66", "#E5ECE8", "#C2412D"
log = journal("equite")


def wape(y, p):
    y, p = np.asarray(y, float), np.asarray(p, float)
    return float(np.abs(y - p).sum() / max(y.sum(), 1e-9))


def biais(y, p):
    y, p = np.asarray(y, float), np.asarray(p, float)
    return float((p - y).sum() / max(y.sum(), 1e-9))


def taux_rupture(y, c):
    y, c = np.asarray(y, float), np.asarray(c, float)
    return float(np.clip(y - c, 0, None).sum() / max(y.sum(), 1e-9))


def taux_invendus(y, c):
    y, c = np.asarray(y, float), np.asarray(c, float)
    return float(np.clip(c - y, 0, None).sum() / max(y.sum(), 1e-9))


def preparer() -> pd.DataFrame:
    pred = pd.read_parquet(REPORTS / "predictions_test.parquet")
    pred = pred[pred["ventes"].notna()].copy()
    pred["family"] = pred["family"].astype(str)
    pred["store_nbr"] = pred["store_nbr"].astype(str)

    types = pd.read_parquet(PROCESSED / "features.parquet", columns=["store_nbr", "type"]).drop_duplicates("store_nbr")
    types["store_nbr"] = types["store_nbr"].astype(str)
    pred = pred.merge(types.assign(type=types["type"].astype(str)), on="store_nbr", how="left")

    perissables = charger_rayons().set_index("family")["perissable"].astype(bool)
    pred["categorie_rayon"] = np.where(pred["family"].map(perissables).fillna(False), "Frais", "Épicerie et bazar")

    volume = pred.groupby("store_nbr")["ventes"].mean()
    tiers = pd.qcut(volume, 3, labels=["Petits magasins", "Magasins moyens", "Grands magasins"])
    pred["taille_magasin"] = pred["store_nbr"].map(tiers).astype(str)
    pred["type_magasin"] = "Type " + pred["type"].fillna("?")
    return pred


def mesurer(pred: pd.DataFrame, dimension: str) -> pd.DataFrame:
    y = pred["ventes"]
    groupes = pred[dimension]
    prev = MetricFrame(metrics={"wape": wape, "biais": biais}, y_true=y, y_pred=pred["prevision"],
                       sensitive_features=groupes)
    cmd = MetricFrame(metrics={"taux_rupture": taux_rupture, "taux_invendus": taux_invendus}, y_true=y,
                      y_pred=pred["commande"], sensitive_features=groupes)
    regle = MetricFrame(metrics={"wape_regle": wape}, y_true=y, y_pred=pred["regle_actuelle"].fillna(0),
                        sensitive_features=groupes)
    t = pd.concat([prev.by_group, cmd.by_group, regle.by_group], axis=1).reset_index()
    t = t.rename(columns={dimension: "groupe"})
    ordre = {"Petits magasins": 0, "Magasins moyens": 1, "Grands magasins": 2, "Frais": 0, "Épicerie et bazar": 1}
    t = t.sort_values("groupe", key=lambda g: g.map(ordre).fillna(0).astype(str) + g).reset_index(drop=True)
    t.insert(0, "dimension", dimension)
    t["lignes"] = pred.groupby(dimension).size().reindex(t["groupe"]).to_numpy()
    t["part_des_ventes"] = (pred.groupby(dimension)["ventes"].sum() / y.sum()).reindex(t["groupe"]).to_numpy()
    # ecarts entre groupes, au sens de Fairlearn (plus grand ecart entre deux groupes)
    t.attrs["ecart_wape"] = float(prev.difference()["wape"])
    t.attrs["ecart_rupture"] = float(cmd.difference()["taux_rupture"])
    return t


def graphique(table: pd.DataFrame, wape_global: float, chemin):
    dims = list(dict.fromkeys(table["dimension"]))
    titres = {"taille_magasin": "Taille du magasin", "type_magasin": "Type de magasin", "categorie_rayon": "Catégorie de rayon"}
    fig, axes = plt.subplots(1, len(dims), figsize=(4.2 * len(dims), 3.6), dpi=150, sharey=True)
    for ax, d in zip(np.atleast_1d(axes), dims):
        t = table[table["dimension"] == d]
        couleurs = [ROUGE if s else VERT for s in t["signale"]]
        barres = ax.bar(t["groupe"], 100 * t["wape"], color=couleurs, width=0.6)
        for b_, v in zip(barres, t["wape"]):
            ax.text(b_.get_x() + b_.get_width() / 2, b_.get_height() * 0.5, f"{100 * v:.1f} %".replace(".", ","),
                    ha="center", fontsize=9, color="white", fontweight="bold")
        ax.axhline(100 * wape_global, color=DOUX, linestyle="--", linewidth=1)
        ax.set_title(titres.get(d, d), loc="left", fontsize=10.5, color=ENCRE, fontweight="bold")
        ax.tick_params(colors=DOUX, labelsize=8, length=0)
        plt.setp(ax.get_xticklabels(), rotation=0 if len(t) <= 3 else 30, ha="center" if len(t) <= 3 else "right")
        for cote in ("top", "right", "left"):
            ax.spines[cote].set_visible(False)
        ax.spines["bottom"].set_color(TRAIT)
        ax.yaxis.grid(True, color=TRAIT, linewidth=0.8)
        ax.set_axisbelow(True)
    np.atleast_1d(axes)[0].set_ylabel("Erreur de prévision (WAPE, %)", fontsize=9, color=DOUX)
    fig.suptitle("Erreur de prévision par groupe (pointillé : ensemble ; rouge : groupe signalé)", x=0.01, ha="left", fontsize=12,
                 color=ENCRE, fontweight="bold")
    fig.tight_layout()
    fig.savefig(chemin)
    plt.close(fig)


def main():
    p = charger_params()["equite"]
    DOSSIER.mkdir(parents=True, exist_ok=True)
    pred = preparer()
    wape_global = wape(pred["ventes"], pred["prevision"])

    tables, ecarts = [], {}
    for d in ("taille_magasin", "type_magasin", "categorie_rayon"):
        t = mesurer(pred, d)
        ecarts[d] = {"ecart_wape_max": round(t.attrs["ecart_wape"], 4), "ecart_rupture_max": round(t.attrs["ecart_rupture"], 4)}
        tables.append(t)
    table = pd.concat(tables, ignore_index=True)

    raisons = []
    for _, r in table.iterrows():
        motifs = []
        if r["wape"] > p["facteur_wape_max"] * wape_global:
            motifs.append(f"erreur {100 * r['wape']:.1f} % (ensemble {100 * wape_global:.1f} %)")
        if abs(r["biais"]) > p["biais_max"]:
            motifs.append(f"biais {100 * r['biais']:+.1f} %")
        if r["wape"] >= r["wape_regle"]:
            motifs.append("pas meilleur que la règle actuelle")
        raisons.append("; ".join(motifs))
    table["signale"] = [bool(m) for m in raisons]
    table["motif"] = raisons
    table.round(4).to_csv(DOSSIER / "par_groupe.csv", index=False)
    graphique(table, wape_global, DOSSIER / "erreur_par_groupe.png")

    resume = {
        "wape_global": round(wape_global, 4),
        "groupes_signales": table.loc[table["signale"], ["dimension", "groupe", "motif"]].to_dict("records"),
        "ecarts_entre_groupes": ecarts,
        "modele_meilleur_que_la_regle_partout": bool((table["wape"] < table["wape_regle"]).all()),
    }
    ecrire_json(resume, DOSSIER / "resume.json")
    colonnes = ["dimension", "groupe", "wape", "wape_regle", "biais", "taux_rupture", "taux_invendus", "signale"]
    log.info("Erreur globale %.2f %%\n%s", 100 * wape_global, table[colonnes].round(4).to_string(index=False))
    log.info("Groupes signales : %s", json.dumps(resume["groupes_signales"], ensure_ascii=False) or "aucun")


if __name__ == "__main__":
    main()
