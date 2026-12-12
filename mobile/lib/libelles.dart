// Noms des rayons en francais, formats de nombres et de dates pour un utilisateur non specialiste.

const Map<String, String> rayons = {
  'PRODUCE': 'Fruits et légumes', 'BREAD/BAKERY': 'Boulangerie', 'DAIRY': 'Produits laitiers',
  'DELI': 'Traiteur', 'EGGS': 'Œufs', 'MEATS': 'Boucherie', 'POULTRY': 'Volaille',
  'PREPARED FOODS': 'Plats préparés', 'SEAFOOD': 'Poissonnerie',
  'GROCERY I': 'Épicerie', 'GROCERY II': 'Épicerie fine', 'BEVERAGES': 'Boissons',
  'FROZEN FOODS': 'Surgelés', 'LIQUOR,WINE,BEER': 'Vins, bières et alcools', 'CLEANING': 'Entretien',
  'HOME CARE': 'Soin de la maison', 'PERSONAL CARE': 'Hygiène', 'BEAUTY': 'Beauté', 'BABY CARE': 'Bébé',
  'PET SUPPLIES': 'Animalerie', 'AUTOMOTIVE': 'Automobile', 'HARDWARE': 'Bricolage',
  'LAWN AND GARDEN': 'Jardin', 'HOME AND KITCHEN I': 'Maison et cuisine', 'HOME AND KITCHEN II': 'Arts de la table',
  'HOME APPLIANCES': 'Électroménager', 'PLAYERS AND ELECTRONICS': 'Multimédia', 'BOOKS': 'Livres',
  'MAGAZINES': 'Presse', 'SCHOOL AND OFFICE SUPPLIES': 'Papeterie', 'CELEBRATION': 'Fêtes et cadeaux',
  'LADIESWEAR': 'Mode femme', 'LINGERIE': 'Lingerie',
};

String nomRayon(String code) => rayons[code] ?? code;

const List<String> _mois = [
  'janvier', 'février', 'mars', 'avril', 'mai', 'juin',
  'juillet', 'août', 'septembre', 'octobre', 'novembre', 'décembre',
];

/// "2017-06-05" -> "5 juin 2017"
String dateLisible(String iso) {
  final d = DateTime.tryParse(iso);
  if (d == null) return iso;
  return '${d.day} ${_mois[d.month - 1]} ${d.year}';
}

/// 31845.4 -> "31 845" (espace insecable entre les milliers)
String nombre(num? valeur) {
  if (valeur == null) return '–';
  final negatif = valeur < 0;
  final entier = valeur.abs().round().toString();
  final buffer = StringBuffer();
  for (var i = 0; i < entier.length; i++) {
    if (i > 0 && (entier.length - i) % 3 == 0) buffer.write(' ');
    buffer.write(entier[i]);
  }
  return '${negatif ? '−' : ''}$buffer';
}
