import 'dart:convert';

import 'package:material_ui/material_ui.dart';
import 'package:shared_preferences/shared_preferences.dart';

import 'service.dart';

/// Etat partage par les ecrans, comme les filtres du site : magasin et semaine choisis
/// une fois, repris par le tableau de bord, le bon de commande, la prevision et l'historique.
class EtatApp extends ChangeNotifier {
  EtatApp(this.service);
  final ServicePrevision service;

  Map<String, dynamic>? referentiel;
  int? magasin;
  String? semaine;
  String? erreur;
  bool chargement = false;

  /// Augmente a chaque prevision enregistree : les ecrans qui affichent le journal se rechargent.
  int versionJournal = 0;

  /// Demande de changement d'onglet (le tableau de bord ouvre le bon de commande, etc.).
  ValueChanged<int>? allerA;

  List<Map<String, dynamic>> get magasins =>
      List<Map<String, dynamic>>.from((referentiel?['magasins'] as List?) ?? const []);

  /// Semaines de la plus recente a la plus ancienne, comme dans le menu du site.
  List<String> get semaines => List<String>.from((referentiel?['semaines'] as List?) ?? const []).reversed.toList();

  List<String> get rayons => List<String>.from((referentiel?['rayons'] as List?) ?? const []);

  String libelleMagasin(int? numero) {
    final m = magasins.where((m) => m['store_nbr'] == numero);
    return m.isEmpty ? 'Magasin $numero' : 'Magasin $numero, ${m.first['city']}';
  }

  Future<void> demarrer() async {
    chargement = true;
    erreur = null;
    notifyListeners();
    try {
      final ref = (await service.referentiel()).donnees as Map<String, dynamic>;
      referentiel = ref;
      final numeros = magasins.map((m) => m['store_nbr'] as int).toList();
      magasin ??= numeros.contains(44) ? 44 : numeros.first;
      semaine ??= (ref['semaines'] as List).last as String;
    } on ErreurService catch (e) {
      erreur = e.message;
    }
    chargement = false;
    notifyListeners();
  }

  Future<void> noter(Map<String, dynamic> entree) async {
    await Journal.ajouter(entree);
    versionJournal++;
    notifyListeners();
  }

  void choisir({int? magasin, String? semaine}) {
    if (magasin != null) this.magasin = magasin;
    if (semaine != null) this.semaine = semaine;
    notifyListeners();
  }
}

/// Journal des previsions lancees depuis le telephone (equivalent de la page Historique du site).
class Journal {
  static const _cle = 'journal';
  static const taille = 50;

  static Future<List<Map<String, dynamic>>> lire() async {
    final prefs = await SharedPreferences.getInstance();
    final texte = prefs.getString(_cle);
    if (texte == null) return [];
    return List<Map<String, dynamic>>.from(jsonDecode(texte) as List);
  }

  static Future<void> ajouter(Map<String, dynamic> entree) async {
    final prefs = await SharedPreferences.getInstance();
    final liste = await lire();
    liste.insert(0, {'date': DateTime.now().toIso8601String(), ...entree});
    await prefs.setString(_cle, jsonEncode(liste.take(taille).toList()));
  }
}
