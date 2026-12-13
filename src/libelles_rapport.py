"""Noms en francais des rayons et des variables, pour les rapports (SHAP, equite, fiche modele)."""
import pandas as pd

RAYONS = {
    "PRODUCE": "Fruits et légumes", "BREAD/BAKERY": "Boulangerie", "DAIRY": "Produits laitiers",
    "DELI": "Traiteur", "EGGS": "Œufs", "MEATS": "Boucherie", "POULTRY": "Volaille",
    "PREPARED FOODS": "Plats préparés", "SEAFOOD": "Poissonnerie",
    "GROCERY I": "Épicerie", "GROCERY II": "Épicerie fine", "BEVERAGES": "Boissons",
    "FROZEN FOODS": "Surgelés", "LIQUOR,WINE,BEER": "Vins, bières et alcools", "CLEANING": "Entretien",
    "HOME CARE": "Soin de la maison", "PERSONAL CARE": "Hygiène", "BEAUTY": "Beauté", "BABY CARE": "Bébé",
    "PET SUPPLIES": "Animalerie", "AUTOMOTIVE": "Automobile", "HARDWARE": "Bricolage",
    "LAWN AND GARDEN": "Jardin", "HOME AND KITCHEN I": "Maison et cuisine", "HOME AND KITCHEN II": "Arts de la table",
    "HOME APPLIANCES": "Électroménager", "PLAYERS AND ELECTRONICS": "Multimédia", "BOOKS": "Livres",
    "MAGAZINES": "Presse", "SCHOOL AND OFFICE SUPPLIES": "Papeterie", "CELEBRATION": "Fêtes et cadeaux",
    "LADIESWEAR": "Mode femme", "LINGERIE": "Lingerie",
}

VARIABLES = {
    "store_nbr": "Magasin", "family": "Rayon", "type": "Type de magasin", "cluster": "Groupe de magasins",
    "city": "Ville", "n_jours_ouverts": "Jours d'ouverture", "promo_moy": "Articles en promotion",
    "part_jours_promo": "Jours avec promotion", "promo_lag1": "Promotions de la semaine passée",
    "promo_mm4": "Promotions des 4 dernières semaines", "promo_ecart": "Promotion inhabituelle",
    "promo_suivante": "Promotion de la semaine suivante", "seisme": "Semaines du séisme",
    "nb_feries": "Jours fériés", "nb_evenements": "Événements", "nb_jours_paie": "Jours de paie",
    "lag1": "Ventes de la semaine passée", "lag2": "Ventes il y a 2 semaines", "lag3": "Ventes il y a 3 semaines",
    "lag4": "Ventes il y a 4 semaines", "lag52": "Ventes il y a un an", "mm4": "Moyenne des 4 dernières semaines",
    "mm8": "Moyenne des 8 dernières semaines", "mm13": "Moyenne des 13 dernières semaines",
    "mm26": "Moyenne des 26 dernières semaines", "std8": "Irrégularité des ventes",
    "taux_lag1": "Ventes par jour ouvert (semaine passée)", "taux_mm4": "Ventes par jour ouvert (4 semaines)",
    "taux_mm13": "Ventes par jour ouvert (13 semaines)", "prev_regle_corrigee": "Niveau habituel corrigé des fermetures",
    "tendance_4_13": "Tendance récente", "part_zero_8": "Semaines sans vente",
    "magasin_lag1": "Ventes du magasin la semaine passée", "magasin_dynamique": "Dynamique du magasin",
    "rayon_national_dynamique": "Dynamique nationale du rayon", "transactions_lag1": "Tickets de caisse",
    "temp_moy_lag1": "Température", "pluie_mm_lag1": "Pluie", "pluie_ecart_lag1": "Pluie inhabituelle",
    "petrole_lag1": "Prix du pétrole", "nb_supermarches": "Supermarchés alentour",
    "nb_commerces_alim": "Commerces alimentaires alentour", "semaine_annee": "Semaine de l'année", "mois": "Mois",
    "semaine_fetes": "Semaine de fêtes",
}


def nom_variable(colonne: str, ligne: pd.Series | None = None) -> str:
    """'promo_moy' -> 'Articles en promotion' ; avec une ligne, ajoute la valeur : 'Articles en promotion (35)'."""
    base = colonne.removesuffix("_rel")
    nom = VARIABLES.get(base, base)
    if colonne.endswith("_rel"):
        nom += " (par rapport au niveau habituel)"
    if ligne is not None and base in ligne.index and colonne == base:
        v = ligne[base]
        if base == "family":
            v = RAYONS.get(str(v), v)
        elif isinstance(v, (int, float)) and not pd.isna(v):
            v = f"{v:,.0f}".replace(",", " ") if abs(v) >= 10 else f"{v:.2f}".rstrip("0").rstrip(".").replace(".", ",")
        nom += f" ({v})"
    return nom
