"""Explicabilite (SHAP) : sur quoi le modele s'appuie, globalement et pour une prevision donnee.

Le modele predit un coefficient r (ventes / niveau habituel du couple magasin-rayon), puis multiplie par ce
niveau b : prevision = b x r. SHAP decompose r en contributions additives (TreeExplainer, exact pour LightGBM) :
    r = valeur_de_base + somme des contributions
d'ou, en multipliant par b, une decomposition exacte de la prevision en unites :
    prevision = b x valeur_de_base + somme (b x contribution)

Sorties (reports/explicabilite/) :
  importance_variables.csv     contribution moyenne absolue par variable, en unites (sur un echantillon du test)
  importance_groupes.csv       la meme, regroupee (historique des ventes, promotions, fermetures, calendrier...)
  importance_groupes.png       graphique des groupes
  exemples.json                deux previsions expliquees (une semaine de promotion, une semaine avec fermeture)
  exemple_promotion.png, exemple_fermeture.png   decomposition de ces deux previsions
"""
import argparse
import json

import joblib
import matplotlib
import numpy as np
import pandas as pd
import shap

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from src.libelles_rapport import RAYONS, nom_variable  # noqa: E402
from src.modeles import GROUPES, charger_donnees, niveau_reference  # noqa: E402
from src.utils import RACINE, REPORTS, charger_params, ecrire_json, journal  # noqa: E402

DOSSIER = REPORTS / "explicabilite"
VERT, BLEU, ENCRE, DOUX, TRAIT = "#1F8A5B", "#3366A8", "#142420", "#5B6B66", "#E5ECE8"
log = journal("expliquer")


def groupe_de(variable: str) -> str:
    """Famille d'une variable, pour une lecture metier."""
    base = variable.removesuffix("_rel")
    if base == "n_jours_ouverts":
        return "Fermetures et jours ouverts"
    ordre = [("promo", "Promotions"), ("calendrier", "Calendrier et fêtes"),
             ("meteo", "Météo"), ("osm", "Commerces alentour (OSM)"), ("transactions_petrole", "Transactions et pétrole")]
    for cle, nom in ordre:
        if base in GROUPES[cle]:
            return nom
    if base in {"store_nbr", "family", "type", "cluster", "city"}:
        return "Magasin et rayon"
    if base in {"magasin_dynamique", "rayon_national_dynamique", "seisme"}:
        return "Tendance du magasin et du rayon"
    return "Historique des ventes"


def charger_modele(alias: str | None):
    if alias:
        import mlflow.sklearn
        nom = charger_params()["registre"]["nom_modele"]
        return mlflow.sklearn.load_model(f"models:/{nom}@{alias}")
    return joblib.load(RACINE / "models" / "modele.joblib")


def contributions(modele, X: pd.DataFrame):
    """Contributions SHAP en unites de ventes, valeur de base en unites, et donnees vues par les arbres."""
    ratio = modele.estimateur_                       # RatioRegressor
    arbres = ratio.regressor_                        # LGBMRegressor
    Xp = modele._preparer(X)
    b = niveau_reference(Xp)
    Xr = ratio._relatif(Xp, b)[arbres.feature_name_]
    explicateur = shap.TreeExplainer(arbres)
    phi = explicateur.shap_values(Xr)
    base = float(np.ravel(explicateur.expected_value)[0])
    return phi * b[:, None], base * b, Xr, b


def graphique_groupes(groupes: pd.DataFrame, chemin):
    fig, ax = plt.subplots(figsize=(8, 0.5 * len(groupes) + 1.2), dpi=150)
    g = groupes.iloc[::-1]
    barres = ax.barh(g["groupe"], g["part"], color=VERT, height=0.6)
    for barre, part in zip(barres, g["part"]):
        ax.text(barre.get_width() + 0.6, barre.get_y() + barre.get_height() / 2, f"{part:.0f} %".replace(".", ","),
                va="center", fontsize=9, color=ENCRE)
    ax.set_xlabel("Part de l'influence totale sur les prévisions (%)", fontsize=9, color=DOUX)
    ax.set_title("Sur quoi s'appuie la prévision", loc="left", fontsize=12, color=ENCRE, fontweight="bold")
    ax.set_xlim(0, g["part"].max() * 1.15)
    for cote in ("top", "right", "left"):
        ax.spines[cote].set_visible(False)
    ax.spines["bottom"].set_color(TRAIT)
    ax.tick_params(colors=DOUX, labelsize=9, length=0)
    ax.xaxis.grid(True, color=TRAIT, linewidth=0.8)
    ax.set_axisbelow(True)
    fig.tight_layout()
    fig.savefig(chemin)
    plt.close(fig)


def graphique_exemple(ex: dict, chemin):
    """Cascade : du niveau habituel a la prevision, contribution par contribution (les 8 plus fortes)."""
    etapes = ex["contributions"]
    noms = ["Point de départ"] + [e["libelle"] for e in etapes] + ["Autres variables", "Prévision"]
    valeurs = [ex["point_de_depart"]] + [e["unites"] for e in etapes] + [ex["autres"], ex["prevision"]]
    fig, ax = plt.subplots(figsize=(8.5, 0.45 * len(noms) + 1.4), dpi=150)
    cumul = 0.0
    for i, (nom, v) in enumerate(zip(noms, valeurs)):
        y = len(noms) - 1 - i
        if i == 0 or i == len(noms) - 1:
            ax.barh(y, v, color="#C9D4CF", height=0.6)
            ax.text(v, y, f"  {v:,.0f}".replace(",", " "), va="center", fontsize=9, color=ENCRE, fontweight="bold")
            cumul = v if i == 0 else cumul
            continue
        couleur = VERT if v >= 0 else BLEU
        ax.barh(y, v, left=cumul, color=couleur, height=0.6)
        ax.text(max(cumul, cumul + v), y, f"  {v:+,.0f}".replace(",", " "), va="center", fontsize=9, color=ENCRE)
        cumul += v
    # axe resserre sur le parcours de la cascade, pour que les contributions restent lisibles
    parcours = np.cumsum([ex["point_de_depart"]] + [e["unites"] for e in etapes] + [ex["autres"]])
    bas, haut = float(parcours.min()), float(parcours.max())
    marge = max(haut - bas, 1.0) * 0.35
    ax.set_xlim(max(0.0, bas - marge), haut + marge)
    ax.set_yticks(range(len(noms)))
    ax.set_yticklabels(noms[::-1], fontsize=9, color=ENCRE)
    ax.set_title(ex["titre"], loc="left", fontsize=11.5, color=ENCRE, fontweight="bold")
    ax.set_xlabel("Unités vendues dans la semaine (vert : fait monter, bleu : fait baisser)\nL'axe ne part pas de zéro",
                  fontsize=8.5, color=DOUX)
    for cote in ("top", "right", "left"):
        ax.spines[cote].set_visible(False)
    ax.spines["bottom"].set_color(TRAIT)
    ax.tick_params(colors=DOUX, labelsize=8.5, length=0)
    ax.xaxis.grid(True, color=TRAIT, linewidth=0.8)
    ax.set_axisbelow(True)
    fig.tight_layout()
    fig.savefig(chemin)
    plt.close(fig)


def expliquer_ligne(ligne: pd.Series, phi: np.ndarray, base: float, colonnes, titre: str, n: int = 8) -> dict:
    ordre = np.argsort(-np.abs(phi))
    retenues = [{"variable": colonnes[i], "libelle": nom_variable(colonnes[i], ligne), "unites": round(float(phi[i]), 1)}
                for i in ordre[:n]]
    autres = float(phi[ordre[n:]].sum())
    return {"titre": titre, "point_de_depart": round(float(base), 1), "contributions": retenues,
            "autres": round(autres, 1), "prevision": round(float(base + phi.sum()), 1),
            "ventes_reelles": None if pd.isna(ligne.get("ventes")) else round(float(ligne["ventes"]), 1)}


def choisir_exemples(test: pd.DataFrame) -> dict:
    """Une grosse semaine de promotion en fruits et legumes, et une semaine avec un magasin ferme quelques jours."""
    promo = test[(test["family"].astype(str) == "PRODUCE") & (test["promo_moy"] > 0)]
    promo = promo.loc[[promo["promo_moy"].idxmax()]] if len(promo) else test.iloc[[0]]
    ferme = test[(test["n_jours_ouverts"] > 0) & (test["n_jours_ouverts"] < 7) & (test["mm4"] > 500)]
    ferme = ferme.loc[[ferme["mm4"].idxmax()]] if len(ferme) else test.iloc[[1]]
    return {"promotion": promo, "fermeture": ferme}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--alias", default=None, help="expliquer un modele du registre (ex. champion) au lieu de models/modele.joblib")
    parser.add_argument("--echantillon", type=int, default=5000)
    args = parser.parse_args()

    DOSSIER.mkdir(parents=True, exist_ok=True)
    df, _ = charger_donnees()
    test = df[df["split"] == "test"].reset_index(drop=True)
    modele = charger_modele(args.alias)

    echantillon = test.sample(min(args.echantillon, len(test)), random_state=42)
    phi, base, Xr, b = contributions(modele, echantillon)
    colonnes = list(Xr.columns)
    # controle : la decomposition retombe exactement sur la prevision du modele
    ecart = np.abs(base + phi.sum(axis=1) - modele.predict(echantillon)).max()
    log.info("SHAP sur %d lignes du test ; ecart maximal decomposition / prevision : %.4f unites", len(echantillon), ecart)

    importance = pd.DataFrame({"variable": colonnes, "unites_moyennes": np.abs(phi).mean(axis=0)})
    importance["libelle"] = [nom_variable(c) for c in importance["variable"]]
    importance["groupe"] = [groupe_de(c) for c in importance["variable"]]
    importance = importance.sort_values("unites_moyennes", ascending=False)
    importance["part"] = 100 * importance["unites_moyennes"] / importance["unites_moyennes"].sum()
    importance.round(3).to_csv(DOSSIER / "importance_variables.csv", index=False)

    groupes = (importance.groupby("groupe", as_index=False)[["unites_moyennes", "part"]].sum()
               .sort_values("part", ascending=False))
    groupes.round(2).to_csv(DOSSIER / "importance_groupes.csv", index=False)
    graphique_groupes(groupes, DOSSIER / "importance_groupes.png")

    exemples = {}
    for cle, ligne in choisir_exemples(test).items():
        phi_l, base_l, _, _ = contributions(modele, ligne)
        l = ligne.iloc[0]
        quand = pd.Timestamp(l["semaine"]).strftime("%d/%m/%Y")
        titre = (f"Magasin {l['store_nbr']}, {RAYONS.get(str(l['family']), str(l['family'])).lower()}, "
                 f"semaine du {quand}")
        exemples[cle] = expliquer_ligne(l, phi_l[0], float(base_l[0]), colonnes, titre)
        graphique_exemple(exemples[cle], DOSSIER / f"exemple_{cle}.png")
    ecrire_json(exemples, DOSSIER / "exemples.json")

    top = importance.head(10)[["libelle", "groupe", "part"]]
    log.info("Variables les plus influentes :\n%s", top.to_string(index=False))
    log.info("Par groupe :\n%s", groupes[["groupe", "part"]].round(1).to_string(index=False))
    ecrire_json({"lignes_expliquees": len(echantillon), "ecart_max_unites": round(float(ecart), 4),
                 "groupes": groupes[["groupe", "part"]].round(2).to_dict("records")},
                DOSSIER / "resume.json")


if __name__ == "__main__":
    main()
