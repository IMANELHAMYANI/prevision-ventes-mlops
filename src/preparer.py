"""Nettoie Favorita, traite fermetures et promotions, joint les sources externes, agrege par semaine.

Unite de prevision : un couple (magasin, rayon) pour une semaine du lundi au dimanche,
le rythme des commandes de l'enseigne.

Traitement explicite des fermetures (piege du sujet) :
  - jour absent du fichier (25 decembre, 1er janvier partiel...) -> ferme, cause 'absent_fichier'
  - jour present mais 0 vente sur tout le magasin               -> ferme, cause 'zero_ventes'
  - jour avant la premiere vente du magasin                     -> ferme, cause 'avant_ouverture'
  Chaque semaine garde son nombre de jours ouverts (n_jours_ouverts) : le modele et
  l'evaluation savent qu'une semaine a 5 jours ouverts n'est pas une semaine normale.
  Un rayon jamais vendu dans un magasin est exclu ; un rayon n'entre qu'a partir de sa premiere vente.

Traitement explicite des promotions : nombre moyen d'articles en promo et part des jours
ouverts avec au moins une promo, par magasin x rayon x semaine.

Sorties : data/processed/hebdo.parquet et reports/rapport_donnees.json
"""
import pandas as pd

from src.utils import EXTERNAL, PROCESSED, RAW, REPORTS, charger_params, ecrire_json, journal

FAV = RAW / "favorita"
TYPES_FERIES = {"Holiday", "Transfer", "Additional", "Bridge"}
log = journal("preparer")


def lundi(dates: pd.Series) -> pd.Series:
    """Date du lundi de la semaine de chaque date."""
    return (dates - pd.to_timedelta(dates.dt.day_of_week, unit="D")).dt.normalize()


def charger_favorita():
    train = pd.read_csv(
        FAV / "train.csv",
        usecols=["date", "store_nbr", "family", "sales", "onpromotion"],
        parse_dates=["date"],
        dtype={"store_nbr": "int16", "family": "string", "sales": "float64", "onpromotion": "float64"},
    )
    train["onpromotion"] = train["onpromotion"].fillna(0)
    stores = pd.read_csv(FAV / "stores.csv")
    oil = pd.read_csv(FAV / "oil.csv", parse_dates=["date"])
    feries = pd.read_csv(FAV / "holidays_events.csv", parse_dates=["date"])
    transactions = pd.read_csv(FAV / "transactions.csv", parse_dates=["date"])
    return train, stores, oil, feries, transactions


def controler(train: pd.DataFrame) -> None:
    """Controles de qualite : on arrete le pipeline plutot que d'apprendre sur des donnees fausses."""
    if (train["sales"] < 0).any():
        raise ValueError("Ventes negatives dans train.csv")
    if train.duplicated(["date", "store_nbr", "family"]).any():
        raise ValueError("Doublons (date, magasin, rayon) dans train.csv")
    if train[["date", "store_nbr", "family", "sales"]].isna().any().any():
        raise ValueError("Valeurs manquantes dans les colonnes cles de train.csv")


def calendrier_magasins(train, stores, debut, fin):
    """Une ligne par magasin et par jour du calendrier, avec le statut ouvert/ferme et sa cause."""
    jours = pd.date_range(debut, fin, freq="D")
    grille = pd.MultiIndex.from_product([stores["store_nbr"], jours], names=["store_nbr", "date"])
    total = train.groupby(["store_nbr", "date"])["sales"].sum().reindex(grille)
    cal = total.rename("ventes_jour").reset_index()

    premiere_vente = train[train["sales"] > 0].groupby("store_nbr")["date"].min().rename("premiere_vente")
    cal = cal.merge(premiere_vente, on="store_nbr", how="left")

    cal["cause_fermeture"] = "ouvert"
    cal.loc[cal["ventes_jour"].isna(), "cause_fermeture"] = "absent_fichier"
    cal.loc[cal["ventes_jour"].eq(0), "cause_fermeture"] = "zero_ventes"
    cal.loc[cal["premiere_vente"].isna() | (cal["date"] < cal["premiere_vente"]),
            "cause_fermeture"] = "avant_ouverture"
    cal["ouvert"] = cal["cause_fermeture"].eq("ouvert")
    cal["semaine"] = lundi(cal["date"])
    return cal.merge(stores[["store_nbr", "city", "state"]], on="store_nbr", how="left")


def marquer_feries(cal, feries):
    """Ajoute les jours feries (nationaux, regionaux, locaux) et les evenements a chaque magasin-jour."""
    f = feries[~feries["transferred"].astype(bool)]
    jours_feries = f[f["type"].isin(TYPES_FERIES)]

    nat = set(jours_feries.loc[jours_feries["locale"] == "National", "date"])
    reg = jours_feries.loc[jours_feries["locale"] == "Regional", ["date", "locale_name"]] \
        .drop_duplicates().rename(columns={"locale_name": "state"}).assign(f_reg=True)
    loc = jours_feries.loc[jours_feries["locale"] == "Local", ["date", "locale_name"]] \
        .drop_duplicates().rename(columns={"locale_name": "city"}).assign(f_loc=True)
    evts = set(f.loc[f["type"] == "Event", "date"])

    cal = cal.merge(reg, on=["date", "state"], how="left").merge(loc, on=["date", "city"], how="left")
    cal["ferie"] = cal["date"].isin(nat) | cal["f_reg"].fillna(False).astype(bool) \
        | cal["f_loc"].fillna(False).astype(bool)
    cal["evenement"] = cal["date"].isin(evts)
    # jours de paie du secteur public en Equateur : le 15 et le dernier jour du mois
    cal["jour_paie"] = cal["date"].dt.day.eq(15) | cal["date"].dt.is_month_end
    return cal.drop(columns=["f_reg", "f_loc"])


def agreger_magasins(cal):
    """Variables par magasin et par semaine."""
    sem = cal.groupby(["store_nbr", "semaine"]).agg(
        n_jours_calendrier=("date", "size"),
        n_jours_ouverts=("ouvert", "sum"),
        nb_feries=("ferie", "sum"),
        nb_evenements=("evenement", "sum"),
        nb_jours_paie=("jour_paie", "sum"),
        city=("city", "first"),
    ).reset_index()
    return sem


def agreger_rayons(train, cal):
    """Ventes et promotions par magasin x rayon x semaine, calculees sur les jours ouverts."""
    t = train.merge(cal[["store_nbr", "date", "ouvert", "semaine"]], on=["store_nbr", "date"], how="left")
    t = t[t["ouvert"]]
    t["jour_promo"] = t["onpromotion"] > 0
    return t.groupby(["store_nbr", "family", "semaine"]).agg(
        ventes=("sales", "sum"),
        promo_moy=("onpromotion", "mean"),
        part_jours_promo=("jour_promo", "mean"),
    ).reset_index()


def hebdo_petrole(oil, debut, fin):
    """Prix du baril : les jours sans cotation (week-ends) prennent la derniere valeur connue."""
    jours = pd.date_range(debut, fin, freq="D")
    s = oil.set_index("date")["dcoilwtico"].reindex(jours).ffill().bfill()
    df = s.rename("petrole").rename_axis("date").reset_index()
    df["semaine"] = lundi(df["date"])
    return df.groupby("semaine")["petrole"].mean().reset_index()


def hebdo_transactions(transactions):
    """Nombre de tickets par magasin et par semaine. Inconnu a l'avance : servira seulement en decalage (J2)."""
    t = transactions.copy()
    t["semaine"] = lundi(t["date"])
    return t.groupby(["store_nbr", "semaine"])["transactions"].sum().reset_index()


def hebdo_meteo():
    m = pd.read_csv(EXTERNAL / "meteo.csv", parse_dates=["date"])
    m["semaine"] = lundi(m["date"])
    return m.groupby(["ville", "semaine"]).agg(
        temp_moy=("temp_moy", "mean"),
        temp_max=("temp_max", "mean"),
        pluie_mm=("pluie_mm", "sum"),
    ).reset_index().rename(columns={"ville": "city"})


def main():
    p = charger_params()
    debut, fin = p["donnees"]["debut"], p["donnees"]["fin"]

    train, stores, oil, feries, transactions = charger_favorita()
    controler(train)
    log.info("train.csv : %d lignes, %d magasins, %d rayons",
             len(train), train["store_nbr"].nunique(), train["family"].nunique())

    cal = marquer_feries(calendrier_magasins(train, stores, debut, fin), feries)
    sem_mag = agreger_magasins(cal)
    sem_ray = agreger_rayons(train, cal)

    # couples (magasin, rayon) actifs : au moins une vente, et seulement a partir de la premiere vente
    premiere = train[train["sales"] > 0].groupby(["store_nbr", "family"])["date"].min() \
        .rename("premiere_vente_rayon").reset_index()
    premiere["semaine_entree"] = lundi(premiere["premiere_vente_rayon"])
    tous = train[["store_nbr", "family"]].drop_duplicates()
    exclus = tous.merge(premiere, on=["store_nbr", "family"], how="left", indicator=True)
    exclus = exclus[exclus["_merge"] == "left_only"][["store_nbr", "family"]]

    df = premiere.merge(sem_mag, on="store_nbr", how="inner")
    df = df[df["semaine"] >= df["semaine_entree"]]
    df = df.merge(sem_ray, on=["store_nbr", "family", "semaine"], how="left")
    df[["ventes", "promo_moy", "part_jours_promo"]] = df[["ventes", "promo_moy", "part_jours_promo"]].fillna(0)

    # semaines incompletes en bord de periode : retirees (on commande des semaines entieres)
    n_avant = df["semaine"].nunique()
    df = df[df["n_jours_calendrier"] == 7]
    semaines_retirees = n_avant - df["semaine"].nunique()

    # sources externes
    df = df.merge(hebdo_petrole(oil, debut, fin), on="semaine", how="left")
    df = df.merge(hebdo_transactions(transactions), on=["store_nbr", "semaine"], how="left")
    df = df.merge(hebdo_meteo(), on=["city", "semaine"], how="left")
    osm = pd.read_csv(EXTERNAL / "osm.csv")[["ville", "nb_supermarches", "nb_commerces_alim"]]
    df = df.merge(osm.rename(columns={"ville": "city"}), on="city", how="left")
    df = df.merge(stores[["store_nbr", "type", "cluster", "state"]], on="store_nbr", how="left")

    # seisme du 16 avril 2016 : semaines perturbees marquees explicitement
    s0 = lundi(pd.Series([pd.Timestamp(p["preparation"]["date_seisme"])]))[0]
    s1 = s0 + pd.Timedelta(weeks=p["preparation"]["semaines_seisme"])
    df["seisme"] = df["semaine"].between(s0, s1, inclusive="left")

    df = df.drop(columns=["n_jours_calendrier", "premiere_vente_rayon", "semaine_entree"])
    df = df.sort_values(["store_nbr", "family", "semaine"]).reset_index(drop=True)
    if df.duplicated(["store_nbr", "family", "semaine"]).any():
        raise ValueError("Doublons dans la table hebdomadaire")

    manquants = df.isna().mean().round(4)
    PROCESSED.mkdir(parents=True, exist_ok=True)
    df.to_parquet(PROCESSED / "hebdo.parquet", index=False)

    causes = cal["cause_fermeture"].value_counts().to_dict()
    rapport = {
        "periode": {"premiere_semaine": df["semaine"].min().date(), "derniere_semaine": df["semaine"].max().date(),
                    "nb_semaines": int(df["semaine"].nunique()), "semaines_incompletes_retirees": int(semaines_retirees)},
        "nb_magasins": int(df["store_nbr"].nunique()),
        "nb_rayons": int(df["family"].nunique()),
        "nb_couples_actifs": int(df[["store_nbr", "family"]].drop_duplicates().shape[0]),
        "nb_couples_exclus_jamais_vendus": int(len(exclus)),
        "jours_magasin": {k: int(v) for k, v in causes.items()},
        "semaines_avec_fermeture": int((df.drop_duplicates(["store_nbr", "semaine"])["n_jours_ouverts"] < 7).sum()),
        "part_lignes_avec_promo": round(float((df["part_jours_promo"] > 0).mean()), 4),
        "nb_lignes": int(len(df)),
        "taux_manquants": {k: float(v) for k, v in manquants.items() if v > 0},
    }
    ecrire_json(rapport, REPORTS / "rapport_donnees.json")
    log.info("hebdo.parquet : %d lignes | fermetures : %s", len(df), causes)


if __name__ == "__main__":
    main()
