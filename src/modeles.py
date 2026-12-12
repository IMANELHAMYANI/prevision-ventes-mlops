"""Briques communes du J2 : donnees, groupes de variables, construction des modeles, evaluation, MLflow."""
import json
import subprocess

import numpy as np
import pandas as pd
import yaml
from lightgbm import LGBMRegressor
from sklearn.base import BaseEstimator, RegressorMixin, clone
from sklearn.compose import ColumnTransformer, TransformedTargetRegressor
from sklearn.impute import SimpleImputer
from sklearn.linear_model import Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import FunctionTransformer, OneHotEncoder, StandardScaler

from src.couts import charger_rayons, cout_mad, resumer, taux_usd_mad
from src.utils import PROCESSED, RACINE

# groupes de variables qu'on peut retirer pour mesurer leur apport (ablations)
GROUPES = {
    "externes": ["temp_moy_lag1", "pluie_mm_lag1", "pluie_ecart_lag1", "petrole_lag1",
                 "nb_supermarches", "nb_commerces_alim", "transactions_lag1"],
    "promo": ["promo_moy", "part_jours_promo", "promo_lag1", "promo_mm4", "promo_ecart", "promo_suivante"],
    "fermetures": ["n_jours_ouverts", "taux_lag1", "taux_mm4", "taux_mm13", "prev_regle_corrigee",
                   "tendance_4_13", "part_zero_8"],
    "calendrier": ["nb_feries", "nb_evenements", "nb_jours_paie", "semaine_annee", "mois", "semaine_fetes"],
    # sous-groupes des sources externes, pour savoir laquelle aide ou gene
    "meteo": ["temp_moy_lag1", "pluie_mm_lag1", "pluie_ecart_lag1"],
    "osm": ["nb_supermarches", "nb_commerces_alim"],
    "transactions_petrole": ["transactions_lag1", "petrole_lag1"],
}
# references sans apprentissage : colonne de prevision deja calculee dans features.parquet
REFERENCES = {"regle_actuelle": "mm4", "regle_corrigee": "prev_regle_corrigee"}


def charger_donnees():
    df = pd.read_parquet(PROCESSED / "features.parquet")
    meta = json.loads((PROCESSED / "colonnes.json").read_text(encoding="utf-8"))
    return df[df["a_prevoir"]].reset_index(drop=True), meta


def choisir_variables(meta: dict, retirer=()) -> list:
    exclues = {c for g in retirer for c in GROUPES[g]}
    return [c for c in meta["variables"] if c not in exclues]


def preparer_X(df: pd.DataFrame, variables: list) -> pd.DataFrame:
    X = df[variables].copy()
    num = X.select_dtypes("number").columns
    X[num] = X[num].replace([np.inf, -np.inf], np.nan).astype("float64")
    return X


def log_signe(x):
    """log(1 + |x|) avec le signe : ramene volumes et ecarts a des echelles comparables pour la Ridge."""
    return np.sign(x) * np.log1p(np.abs(x))


# variables de volume rapportees au niveau de reference (cible "ratio")
VARIABLES_VOLUME = ["lag1", "lag2", "lag3", "lag4", "lag52", "mm4", "mm8", "mm13", "mm26", "std8",
                    "taux_lag1", "taux_mm13"]


def niveau_reference(X: pd.DataFrame) -> np.ndarray:
    """Niveau habituel du couple : regle corrigee, a defaut moyenne des 4 dernieres semaines, au moins 1."""
    base = X["prev_regle_corrigee"] if "prev_regle_corrigee" in X else X["mm4"]
    return base.fillna(X["mm4"]).fillna(0).clip(lower=1).to_numpy()


def ajouter_relatif(X: pd.DataFrame, b: np.ndarray) -> pd.DataFrame:
    """Ajoute chaque variable de volume divisee par le niveau de reference (colonnes *_rel)."""
    X = X.copy()
    for c in VARIABLES_VOLUME:
        if c in X:
            X[f"{c}_rel"] = X[c] / b
    return X


class RatioRegressor(BaseEstimator, RegressorMixin):
    """Predit ventes / niveau de reference, puis multiplie par ce niveau.

    Le modele apprend un coefficient (1,3 = 30 % au-dessus du niveau habituel) au lieu d'un volume :
    il reste valable quand les ventes progressent au-dela des niveaux vus a l'entrainement.
    Avec une perte L1 ponderee par le niveau, |y - r*b| = b * |y/b - r| : on minimise exactement le WAPE.
    """

    def __init__(self, regressor=None, ponderer=True, ratio_max=20.0):
        self.regressor = regressor
        self.ponderer = ponderer
        self.ratio_max = ratio_max

    def _relatif(self, X, b):
        return ajouter_relatif(X, b)

    def fit(self, X, y, sample_weight=None):
        b = niveau_reference(X)
        r = np.clip(np.asarray(y, dtype=float) / b, 0, self.ratio_max)
        w = b if self.ponderer else None
        if sample_weight is not None:
            w = sample_weight if w is None else w * sample_weight
        self.regressor_ = clone(self.regressor).fit(self._relatif(X, b), r, sample_weight=w)
        return self

    def predict(self, X):
        b = niveau_reference(X)
        return np.clip(self.regressor_.predict(self._relatif(X, b)), 0, None) * b


def construire_modele(cfg: dict, variables: list, categorielles: list):
    cat = [c for c in categorielles if c in variables]
    if cfg["type"] == "ridge":
        num = [c for c in variables if c not in cat]
        prep = ColumnTransformer([
            ("num", make_pipeline(SimpleImputer(strategy="median"),
                                  FunctionTransformer(log_signe, feature_names_out="one-to-one"),
                                  StandardScaler()), num),
            ("cat", OneHotEncoder(handle_unknown="ignore"), cat),
        ])
        base = make_pipeline(prep, Ridge(alpha=cfg.get("alpha", 1.0)))
    elif cfg["type"] == "lgbm":
        extra = {}
        if cfg.get("objectif") == "tweedie":
            extra["tweedie_variance_power"] = cfg["tweedie_p"]
        if cfg.get("objectif") == "quantile":
            extra["alpha"] = cfg["alpha"]
        base = LGBMRegressor(
            objective=cfg.get("objectif", "regression"),
            n_estimators=cfg.get("n_estimators", 500),
            learning_rate=cfg.get("learning_rate", 0.05),
            num_leaves=cfg.get("num_leaves", 63),
            min_child_samples=cfg.get("min_child_samples", 20),
            colsample_bytree=cfg.get("feature_fraction", 0.8),
            subsample=0.8, subsample_freq=1,
            random_state=42, n_jobs=-1, verbose=-1, **extra,
        )
    else:
        raise ValueError(f"type de modele inconnu : {cfg['type']}")

    if cfg.get("cible") == "ratio":
        return RatioRegressor(regressor=base, ponderer=cfg.get("pondere_niveau", True))
    if cfg.get("cible", "brute") == "log":
        return TransformedTargetRegressor(regressor=base, func=np.log1p, inverse_func=np.expm1, check_inverse=False)
    return base


class ModeleVentes(BaseEstimator, RegressorMixin):
    """Modele livre au registre : prend un tableau de variables brutes (categories en texte)
    et renvoie la prevision de ventes de la semaine. Garde la liste des variables et des categories,
    pour que l'API n'ait qu'a envoyer des valeurs simples."""

    def __init__(self, estimateur=None, variables=None, categories=None, facteurs_commande=None):
        self.estimateur = estimateur
        self.variables = variables
        self.categories = categories
        self.facteurs_commande = facteurs_commande   # {rayon: coefficient} calibre sur la validation

    def _preparer(self, X: pd.DataFrame) -> pd.DataFrame:
        manquantes = [c for c in self.variables if c not in X.columns]
        if manquantes:
            raise ValueError(f"Variables manquantes : {manquantes}")
        X = X[self.variables].copy()
        for c, cats in self.categories.items():
            X[c] = pd.Categorical(X[c].astype(str), categories=cats)
        num = [c for c in self.variables if c not in self.categories]
        X[num] = X[num].apply(pd.to_numeric, errors="coerce").replace([np.inf, -np.inf], np.nan).astype("float64")
        return X

    def fit(self, X, y, sample_weight=None):
        kw = {"sample_weight": sample_weight} if sample_weight is not None else {}
        self.estimateur_ = clone(self.estimateur).fit(self._preparer(X), y, **kw)
        return self

    def predict(self, X):
        return np.clip(self.estimateur_.predict(self._preparer(X)), 0, None)

    def commander(self, X, prevision=None):
        """Quantite conseillee = prevision x coefficient du rayon (1 si aucun coefficient calibre)."""
        prevision = self.predict(X) if prevision is None else np.asarray(prevision, dtype=float)
        if not self.facteurs_commande:
            return prevision
        k = X["family"].astype(str).map(self.facteurs_commande).fillna(1.0).to_numpy()
        return prevision * k

    def exemple_entree(self, df: pd.DataFrame, n: int = 5) -> pd.DataFrame:
        """Exemple au format attendu (categories en texte, nombres en reels) pour la signature MLflow."""
        X = self._preparer(df.head(n))
        for c in self.categories:
            X[c] = X[c].astype(str)
        return X


def calibrer_facteurs(df: pd.DataFrame, prevision, taux: float, p: dict, rayons: pd.DataFrame,
                      grille=None) -> dict:
    """Politique de commande : pour chaque rayon, le coefficient k qui minimise le cout en MAD
    de la commande k x prevision. A calibrer sur une periode que le modele n'a pas vue (validation).

    Probleme du vendeur de journaux : quand une rupture coute plus cher qu'un invendu (non perissables),
    k > 1 ; quand l'invendu est jete (perissables), k peut etre < 1."""
    pol = p.get("politique", {})
    if grille is None:
        # plafond metier : place en rayon et tresorerie limitent le surstock acceptable
        grille = np.round(np.arange(pol.get("facteur_min", 0.80), pol.get("facteur_max", 1.60) + 1e-9, 0.02), 2)
    d = df[["family", "semaine", "ventes"]].copy()
    d["family"] = d["family"].astype(str)
    d["prevision"] = np.clip(np.asarray(prevision, dtype=float), 0, None)
    facteurs = {}
    for rayon, g in d.groupby("family"):
        couts = [cout_mad(g.assign(cmd=g["prevision"] * k), "cmd", taux, p["couts"]["cout_stockage_hebdo"],
                          rayons)["cout_mad"].sum() for k in grille]
        facteurs[rayon] = float(grille[int(np.argmin(couts))])
    return facteurs


def poids(df: pd.DataFrame, cfg: dict):
    """Ponderation par le volume recent : rapproche l'apprentissage du WAPE, domine par les gros rayons."""
    if cfg.get("pondere"):
        return df["mm13"].fillna(df["mm4"]).fillna(0).clip(lower=1).to_numpy()
    return None


def taux_reference(p: dict) -> float:
    """Un seul taux pour toutes les evaluations : celui de la periode de test (comparabilite)."""
    debut = pd.Timestamp(p["decoupage"]["test_debut"])
    return taux_usd_mad(p, debut, debut + pd.Timedelta(weeks=26))


def evaluer(df: pd.DataFrame, pred, taux: float, p: dict, rayons=None) -> dict:
    d = df[["family", "semaine", "ventes"]].copy()
    d["family"] = d["family"].astype(str)
    d["pred"] = np.clip(np.asarray(pred, dtype=float), 0, None)
    d = cout_mad(d, "pred", taux, p["couts"]["cout_stockage_hebdo"], rayons if rayons is not None else charger_rayons())
    return resumer(d, "pred")


def tags_tracabilite() -> dict:
    """Commit Git et empreinte DVC des donnees : de quoi rejouer l'execution dans six mois."""
    commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True,
                            cwd=RACINE).stdout.strip() or "inconnu"
    md5 = "inconnu"
    lock = RACINE / "dvc.lock"
    if lock.exists():
        for out in yaml.safe_load(lock.read_text(encoding="utf-8"))["stages"].get("features", {}).get("outs", []):
            if out["path"].endswith("features.parquet"):
                md5 = out["md5"]
    return {"commit": commit, "donnees_md5": md5, "jeu_de_donnees": "favorita+nasa+osm+bam",
            "auteur": "Imane Lhamyani"}
