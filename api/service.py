"""Logique metier du service : chargement unique du modele et des variables, prevision, scenario, bon de commande."""
import json
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

from src.couts import cout_mad


class DonneeIntrouvable(LookupError):
    """Magasin, rayon ou semaine absents des donnees servies."""


class ServicePrevision:
    def __init__(self, dossier: Path):
        self.modele = joblib.load(dossier / "modele.joblib")
        self.info = json.loads((dossier / "info.json").read_text(encoding="utf-8"))
        self.rayons = pd.read_csv(dossier / "rayons.csv")
        df = pd.read_parquet(dossier / "features_service.parquet")
        df["semaine"] = pd.to_datetime(df["semaine"]).dt.date
        df["store_nbr"] = df["store_nbr"].astype(int)
        self.donnees = df.set_index(["store_nbr", "family", "semaine"]).sort_index()
        self.perissables = set(self.rayons.loc[self.rayons["perissable"] == 1, "family"])
        self.taux = self.info["taux_usd_mad"]
        self.stockage = self.info["cout_stockage_hebdo"]

    # ------------------------------------------------------------ referentiel
    @property
    def version(self) -> str:
        return str(self.info["version"])

    def referentiel(self) -> dict:
        idx = self.donnees.index
        magasins = self.donnees.reset_index().drop_duplicates("store_nbr")[["store_nbr", "city", "type", "cluster"]]
        semaines = sorted({s for s in idx.get_level_values("semaine") if str(s) >= self.info["debut_test"]})
        return {
            "magasins": magasins.sort_values("store_nbr").to_dict("records"),
            "rayons": sorted(idx.get_level_values("family").unique()),
            "perissables": sorted(self.perissables),
            "semaines": [str(s) for s in semaines],
        }

    # ------------------------------------------------------------ prevision
    def _lignes(self, store: int, family=None, semaine=None) -> pd.DataFrame:
        try:
            if family is None:
                bloc = self.donnees.xs((store, semaine), level=["store_nbr", "semaine"], drop_level=False)
            else:
                bloc = self.donnees.loc[[(store, family, semaine)]]
        except KeyError:
            bloc = pd.DataFrame()
        if bloc.empty:
            raise DonneeIntrouvable(f"Aucune donnee pour magasin {store}, rayon {family or 'tous'}, semaine {semaine}")
        return bloc.reset_index()

    @staticmethod
    def _appliquer_scenario(X: pd.DataFrame, scenario: dict) -> pd.DataFrame:
        X = X.copy()
        if scenario.get("promo_moy") is not None:
            X["promo_moy"] = scenario["promo_moy"]
            X["promo_ecart"] = X["promo_moy"] - X["promo_mm4"].fillna(0)
            if scenario.get("part_jours_promo") is None:
                X["part_jours_promo"] = 1.0 if scenario["promo_moy"] > 0 else 0.0
        if scenario.get("part_jours_promo") is not None:
            X["part_jours_promo"] = scenario["part_jours_promo"]
        if scenario.get("n_jours_ouverts") is not None:
            X["n_jours_ouverts"] = scenario["n_jours_ouverts"]
            X["prev_regle_corrigee"] = X["taux_mm4"] * scenario["n_jours_ouverts"]
        if scenario.get("nb_feries") is not None:
            X["nb_feries"] = scenario["nb_feries"]
        return X

    def _calculer(self, X: pd.DataFrame, scenario: dict | None) -> list[dict]:
        scenario = {k: v for k, v in (scenario or {}).items() if v is not None}
        if scenario:
            X = self._appliquer_scenario(X, scenario)
        prevision = self.modele.predict(X)
        commande = self.modele.commander(X, prevision)
        ferme = X["n_jours_ouverts"].to_numpy() == 0
        prevision, commande = np.where(ferme, 0.0, prevision), np.where(ferme, 0.0, commande)
        regle = X["mm4"].fillna(0).to_numpy()

        ecarts = [None] * len(X)
        connues = X["ventes"].notna().to_numpy() & (not scenario)
        if connues.any():
            d = X.loc[connues, ["family", "semaine", "ventes"]].assign(cmd=commande[connues], regle=regle[connues])
            c_cmd = cout_mad(d, "cmd", self.taux, self.stockage, self.rayons)["cout_mad"].to_numpy()
            c_reg = cout_mad(d, "regle", self.taux, self.stockage, self.rayons)["cout_mad"].to_numpy()
            for i, e in zip(np.flatnonzero(connues), c_reg - c_cmd):
                ecarts[i] = round(float(e), 2)

        lignes = []
        for i, r in enumerate(X.itertuples(index=False)):
            lignes.append({
                "store_nbr": int(r.store_nbr), "family": r.family, "semaine": r.semaine,
                "prevision": round(float(prevision[i]), 2),
                "commande_conseillee": round(float(commande[i]), 2),
                "coefficient_commande": round(float(commande[i] / prevision[i]), 2) if prevision[i] > 0 else 1.0,
                "regle_actuelle": round(float(regle[i]), 2),
                "ventes_reelles": None if scenario or pd.isna(r.ventes) else round(float(r.ventes), 2),
                "ecart_cout_mad": ecarts[i], "perissable": r.family in self.perissables,
                "scenario_applique": bool(scenario),
                "promo_prevue": round(float(0 if pd.isna(r.promo_moy) else r.promo_moy), 1),
                "jours_ouverts": int(r.n_jours_ouverts), "feries": int(r.nb_feries),
            })
        return lignes

    def predire(self, store: int, family: str, semaine, scenario: dict | None = None) -> dict:
        return self._calculer(self._lignes(store, family, semaine), scenario)[0]

    def predire_magasin(self, store: int, semaine) -> dict:
        lignes = sorted(self._calculer(self._lignes(store, None, semaine), None),
                        key=lambda l: l["commande_conseillee"], reverse=True)
        ecarts = [l["ecart_cout_mad"] for l in lignes if l["ecart_cout_mad"] is not None]
        return {
            "store_nbr": store, "semaine": semaine, "lignes": lignes,
            "total_commande": round(sum(l["commande_conseillee"] for l in lignes), 1),
            "total_regle_actuelle": round(sum(l["regle_actuelle"] for l in lignes), 1),
            "ecart_cout_total_mad": round(sum(ecarts), 0) if ecarts else None,
        }

    def historique_magasin(self, store: int, nb_semaines: int = 26) -> list[dict]:
        """Totaux hebdomadaires du magasin, tous rayons : ventes reelles, prevision, commande, regle."""
        try:
            bloc = self.donnees.xs(store, level="store_nbr", drop_level=False).reset_index()
        except KeyError:
            raise DonneeIntrouvable(f"Aucune donnee pour magasin {store}")
        semaines = sorted(bloc["semaine"].unique())[-nb_semaines:]
        bloc = bloc[bloc["semaine"].isin(semaines)].copy()
        bloc["prevision"] = self.modele.predict(bloc)
        bloc["commande"] = self.modele.commander(bloc, bloc["prevision"].to_numpy())
        bloc["regle"] = bloc["mm4"].fillna(0)
        t = bloc.groupby("semaine").agg(ventes=("ventes", lambda v: v.sum(min_count=1)), prevision=("prevision", "sum"),
                                        commande=("commande", "sum"), regle=("regle", "sum")).reset_index()
        return [{"semaine": r.semaine, "ventes_reelles": None if pd.isna(r.ventes) else round(float(r.ventes), 1),
                 "prevision": round(float(r.prevision), 1), "commande_conseillee": round(float(r.commande), 1),
                 "regle_actuelle": round(float(r.regle), 1)} for r in t.itertuples(index=False)]

    def historique(self, store: int, family: str, nb_semaines: int = 26) -> list[dict]:
        try:
            bloc = self.donnees.loc[(store, family)].reset_index().tail(nb_semaines)
        except KeyError:
            raise DonneeIntrouvable(f"Aucune donnee pour magasin {store}, rayon {family}")
        bloc.insert(0, "family", family)
        bloc.insert(0, "store_nbr", store)
        prevision = self.modele.predict(bloc)
        return [{"semaine": r.semaine, "ventes_reelles": None if pd.isna(r.ventes) else round(float(r.ventes), 2),
                 "prevision": round(float(p), 2), "regle_actuelle": round(float(0 if pd.isna(r.mm4) else r.mm4), 2)}
                for r, p in zip(bloc.itertuples(index=False), prevision)]
