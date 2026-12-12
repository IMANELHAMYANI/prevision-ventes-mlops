"""Tests du J1 : metriques, cout en MAD, regles de reference, detection des fermetures."""
import pandas as pd
import pytest

from src.couts import biais, cout_mad, wape
from src.preparer import calendrier_magasins, lundi
from src.reference import predire_regles

RAYONS = pd.DataFrame({
    "family": ["PRODUCE", "CLEANING"],
    "prix_usd": [2.0, 4.0],
    "taux_marge": [0.25, 0.30],
    "perissable": [1, 0],
    "taux_perte": [0.5, 0.0],
})


def test_wape_et_biais():
    assert wape([100, 100], [90, 110]) == pytest.approx(0.10)
    assert biais([100, 100], [110, 110]) == pytest.approx(0.10)
    assert wape([0, 0], [0, 0]) == 0


def test_cout_rupture_et_invendu():
    df = pd.DataFrame({"family": ["PRODUCE", "PRODUCE", "CLEANING"],
                       "ventes": [100, 100, 100], "pred": [80, 120, 120]})
    d = cout_mad(df, "pred", taux=10.0, cout_stockage=0.02, rayons=RAYONS)
    # rupture : 20 unites x 2 USD x 25 % de marge x 10 MAD
    assert d.loc[0, "cout_rupture_mad"] == pytest.approx(100.0)
    # invendu perissable : 20 x 2 x (1 - 0.25) x 50 % de perte x 10
    assert d.loc[1, "cout_invendu_mad"] == pytest.approx(150.0)
    # invendu non perissable : 20 x 4 x 2 % de stockage x 10
    assert d.loc[2, "cout_invendu_mad"] == pytest.approx(16.0)


def test_rayon_sans_hypothese_refuse():
    df = pd.DataFrame({"family": ["INCONNU"], "ventes": [1], "pred": [1]})
    with pytest.raises(ValueError):
        cout_mad(df, "pred", 10.0, 0.02, rayons=RAYONS)


def test_regle_4_semaines_et_correction_des_fermetures():
    semaines = pd.date_range("2017-01-02", periods=6, freq="7D")
    df = pd.DataFrame({
        "store_nbr": 1, "family": "PRODUCE", "semaine": semaines,
        "ventes": [70, 70, 70, 60, 70, 70],
        "n_jours_ouverts": [7, 7, 7, 6, 7, 7],
    })
    out = predire_regles(df, k=4).set_index("semaine")
    s5 = semaines[4]
    assert out.loc[s5, "regle_actuelle"] == pytest.approx((70 + 70 + 70 + 60) / 4)
    # 270 ventes sur 27 jours ouverts = 10 par jour, x 7 jours
    assert out.loc[s5, "regle_corrigee"] == pytest.approx(70.0)
    # la regle n'utilise jamais la semaine qu'elle predit
    assert pd.isna(out.loc[semaines[0], "regle_actuelle"])


def test_lundi():
    d = pd.Series(pd.to_datetime(["2017-03-06", "2017-03-12", "2017-03-13"]))
    assert list(lundi(d).dt.day) == [6, 6, 13]


def test_causes_de_fermeture():
    train = pd.DataFrame({
        "date": pd.to_datetime(["2017-01-02", "2017-01-03", "2017-01-04", "2017-01-06"]),
        "store_nbr": 1, "family": "PRODUCE", "sales": [0.0, 5.0, 0.0, 3.0], "onpromotion": 0,
    })
    stores = pd.DataFrame({"store_nbr": [1], "city": ["Quito"], "state": ["Pichincha"]})
    cal = calendrier_magasins(train, stores, "2017-01-02", "2017-01-06").set_index("date")
    assert cal.loc["2017-01-02", "cause_fermeture"] == "avant_ouverture"
    assert cal.loc["2017-01-03", "cause_fermeture"] == "ouvert"
    assert cal.loc["2017-01-04", "cause_fermeture"] == "zero_ventes"
    assert cal.loc["2017-01-05", "cause_fermeture"] == "absent_fichier"


def test_features_sans_fuite():
    """Changer les ventes de la semaine S ne doit modifier aucune variable de la semaine S."""
    from src.features import variables_promo, variables_ventes
    semaines = pd.date_range("2016-01-04", periods=12, freq="7D")
    base = pd.DataFrame({"store_nbr": 1, "family": "PRODUCE", "semaine": semaines,
                         "ventes": [float(10 + i) for i in range(12)], "n_jours_ouverts": 7,
                         "promo_moy": 0.0})
    modifie = base.copy()
    modifie.loc[8, "ventes"] = 9999.0
    a = variables_promo(variables_ventes(base.copy()))
    b = variables_promo(variables_ventes(modifie.copy()))
    colonnes = [c for c in a.columns if c not in ("ventes",)]
    pd.testing.assert_frame_equal(a.loc[:8, colonnes], b.loc[:8, colonnes])
    assert a.loc[8, "lag1"] == base.loc[7, "ventes"]
