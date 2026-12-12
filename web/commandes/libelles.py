"""Noms des rayons en francais et regroupement Frais / Epicerie et bazar, pour un utilisateur non specialiste."""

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
TYPES_MAGASIN = {"A": "grand format", "B": "format moyen", "C": "format moyen", "D": "proximité", "E": "proximité"}


def nom_rayon(code: str) -> str:
    return RAYONS.get(code, code.title())


def code_rayon(texte: str):
    """Retrouve le code d'un rayon a partir de son nom francais ou de son code (insensible a la casse et aux accents)."""
    import unicodedata

    def simple(s):
        return "".join(c for c in unicodedata.normalize("NFD", s.lower()) if unicodedata.category(c) != "Mn")

    t = simple(texte.strip())
    for code, nom in RAYONS.items():
        if t in (simple(code), simple(nom)):
            return code
    return None
