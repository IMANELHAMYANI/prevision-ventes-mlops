import 'dart:convert';
import 'dart:math' as math;

import 'package:flutter/services.dart' show rootBundle;

import 'libelles.dart';
import 'service.dart';

/// Assistant sans modele de langage, identique a celui du site (web/commandes/assistant.py) :
///
/// 1. Questions sur les donnees (« prevision magasin 44 boissons », « bon de commande magasin 12 ») :
///    reperees par des regles simples, la reponse vient du service de prevision.
/// 2. Autres questions : comparees aux questions de la base de connaissances par similarite TF-IDF,
///    moyenne de deux vues (mots reduits a 6 lettres ; n-grammes de 2 a 4 caracteres, robustes aux fautes).
///    Sous le seuil, ou sans aucun mot en commun, l'assistant dit qu'il ne sait pas plutot qu'inventer.
/// Le calcul reproduit exactement scikit-learn (idf lisse, normalisation L2) : memes reponses que le site.

const double seuil = 0.40;

const Set<String> _motsVides = {
  'a', 'au', 'aux', 'avec', 'ce', 'ces', 'c', 'cest', 'd', 'de', 'des', 'du', 'elle', 'en', 'est', 'et', 'il', 'je',
  'l', 'la', 'le', 'les', 'leur', 'mais', 'me', 'mon', 'ne', 'nous', 'on', 'ou', 'par', 'pas', 'pour', 'qu', 'que',
  'quel', 'quelle', 'quels', 'qui', 'sa', 'se', 'ses', 'son', 'sur', 'ta', 'te', 'tes', 'ton', 'tu', 'un', 'une',
  'vos', 'votre', 'vous', 'y', 'ca', 'cela', 'fait', 'faire', 'etre', 'avoir', 'dans', 'plus', 'moins', 'tres',
  'quoi', 'comment', 'pourquoi', 'combien', 'quand', 'est-ce', 'donne', 'moi',
};

const Map<String, String> _sansAccent = {
  'à': 'a', 'â': 'a', 'ä': 'a', 'á': 'a', 'ã': 'a', 'å': 'a', 'ç': 'c', 'é': 'e', 'è': 'e', 'ê': 'e', 'ë': 'e',
  'î': 'i', 'ï': 'i', 'í': 'i', 'ì': 'i', 'ô': 'o', 'ö': 'o', 'ó': 'o', 'ò': 'o', 'õ': 'o', 'ù': 'u', 'û': 'u',
  'ü': 'u', 'ú': 'u', 'ÿ': 'y', 'ý': 'y', 'ñ': 'n',
};

/// Minuscules, sans accents ni ponctuation : "Qu'est-ce qu'une Promo ?" -> "qu est ce qu une promo"
String normaliser(String texte) {
  final sans = texte.toLowerCase().split('').map((c) => _sansAccent[c] ?? c).join();
  return sans.replaceAll(RegExp(r'[^a-z0-9 ]+'), ' ').trim();
}

/// Mots significatifs reduits a leurs 6 premieres lettres (promotion, promotions -> promot).
List<String> racines(String texteNorme) => [
      for (final m in texteNorme.split(RegExp(r'\s+')))
        if (m.length > 1 && !_motsVides.contains(m)) m.length > 6 ? m.substring(0, 6) : m,
    ];

/// N-grammes de 2 a 4 caracteres a l'interieur des mots, bordes d'espaces (analyzer="char_wb").
List<String> ngrammes(String texteNorme) {
  final sortie = <String>[];
  for (final mot in texteNorme.split(RegExp(r'\s+'))) {
    if (mot.isEmpty) continue;
    final w = ' $mot ';
    for (var n = 2; n <= 4; n++) {
      var decalage = 0;
      sortie.add(w.substring(0, math.min(n, w.length)));
      while (decalage + n < w.length) {
        decalage++;
        sortie.add(w.substring(decalage, decalage + n));
      }
      if (decalage == 0) break; // mot court : compte une seule fois
    }
  }
  return sortie;
}

/// Une vue TF-IDF : vocabulaire et poids appris sur les questions connues.
class _Vue {
  _Vue(List<String> documents, this._analyse, {required this.sublineaire}) {
    final df = <String, int>{};
    for (final d in documents) {
      for (final t in _analyse(d).toSet()) {
        df[t] = (df[t] ?? 0) + 1;
      }
    }
    final n = documents.length;
    df.forEach((t, v) => _idf[t] = math.log((1 + n) / (1 + v)) + 1);
    _matrice = [for (final d in documents) vecteur(d)];
  }

  final List<String> Function(String) _analyse;
  final bool sublineaire;
  final Map<String, double> _idf = {};
  late final List<Map<String, double>> _matrice;

  Map<String, double> vecteur(String texte) {
    final compte = <String, int>{};
    for (final t in _analyse(texte)) {
      if (_idf.containsKey(t)) compte[t] = (compte[t] ?? 0) + 1;
    }
    final v = <String, double>{
      for (final e in compte.entries) e.key: (sublineaire ? 1 + math.log(e.value) : e.value.toDouble()) * _idf[e.key]!,
    };
    final norme = math.sqrt(v.values.fold<double>(0, (s, x) => s + x * x));
    return norme == 0 ? {} : v.map((t, x) => MapEntry(t, x / norme));
  }

  List<double> similarites(String texte) {
    final q = vecteur(texte);
    return [
      for (final ligne in _matrice) q.entries.fold<double>(0, (s, e) => s + e.value * (ligne[e.key] ?? 0)),
    ];
  }
}

/// Moteur de reponses : ne depend ni de Flutter ni du reseau (teste dans test/assistant_test.dart).
class MoteurReponses {
  MoteurReponses(List<Map<String, dynamic>> base) {
    final questions = <String>[];
    for (final entree in base) {
      _base[entree['id'] as String] = entree;
      for (final q in entree['questions'] as List) {
        questions.add(normaliser(q as String));
        _ids.add(entree['id'] as String);
      }
    }
    _caracteres = _Vue(questions, ngrammes, sublineaire: true);
    _mots = _Vue(questions, racines, sublineaire: false);
  }

  factory MoteurReponses.depuisJson(String texte) =>
      MoteurReponses(List<Map<String, dynamic>>.from(jsonDecode(texte) as List));

  final Map<String, Map<String, dynamic>> _base = {};
  final List<String> _ids = [];
  late final _Vue _caracteres;
  late final _Vue _mots;

  /// Sujet de la base le plus proche de la question, ou null si l'assistant n'est pas sur.
  ({String? sujet, double score}) chercher(String question) {
    final q = normaliser(question);
    final sMots = _mots.similarites(q);
    final sCar = _caracteres.similarites(q);
    var meilleur = 0;
    var score = -1.0;
    for (var i = 0; i < sMots.length; i++) {
      final s = 0.5 * sCar[i] + 0.5 * sMots[i];
      if (s > score) {
        score = s;
        meilleur = i;
      }
    }
    final sur = score >= seuil && sMots[meilleur] > 0;
    return (sujet: sur ? _ids[meilleur] : null, score: score);
  }

  String reponse(String sujet) => _base[sujet]!['reponse'] as String;
}

/// Ce qu'on peut ouvrir depuis une reponse : la prevision d'un rayon ou le bon de commande.
class ActionAssistant {
  const ActionAssistant({required this.libelle, required this.magasin, required this.semaine, this.rayon});
  final String libelle;
  final int magasin;
  final String semaine;
  final String? rayon; // null : bon de commande du magasin
}

class ReponseAssistant {
  const ReponseAssistant(this.texte, {this.action, this.inconnue = false});
  final String texte;
  final ActionAssistant? action;
  final bool inconnue;
}

/// Rayon cite dans la question (nom francais ou code), le plus long d'abord pour eviter les confusions
/// (« epicerie fine » avant « epicerie »).
String? trouverRayon(String texteNorme) {
  final noms = [for (final e in rayons.entries) (normaliser(e.value), e.key)];
  final codes = [for (final code in rayons.keys) (normaliser(code), code)];
  int parLongueur((String, String) a, (String, String) b) => b.$1.length.compareTo(a.$1.length);
  final candidats = [..._trieStable(noms, parLongueur), ..._trieStable(codes, parLongueur)];
  for (final (nom, code) in candidats) {
    if (nom.isNotEmpty && RegExp('\\b${RegExp.escape(nom)}\\b').hasMatch(texteNorme)) return code;
  }
  return null;
}

List<T> _trieStable<T>(List<T> liste, int Function(T, T) comparer) {
  final indexes = List<int>.generate(liste.length, (i) => i);
  indexes.sort((a, b) {
    final c = comparer(liste[a], liste[b]);
    return c != 0 ? c : a.compareTo(b);
  });
  return [for (final i in indexes) liste[i]];
}

String _decimal(num v) => v.toStringAsFixed(1).replaceAll('.', ',');

/// Assistant complet : regles pour les questions sur les donnees, puis base de connaissances.
class Assistant {
  Assistant(this.service, this.moteur);
  final ServicePrevision service;
  final MoteurReponses moteur;

  static Future<Assistant> charger(ServicePrevision service) async {
    final texte = await rootBundle.loadString('assets/base_connaissances.json');
    return Assistant(service, MoteurReponses.depuisJson(texte));
  }

  static const _exemples =
      "Je n'ai pas de réponse sûre à cette question. Essayez « pourquoi commander plus que prévu ? », "
      '« comment tester une promotion ? » ou « prévision magasin 44 boissons ».';

  Future<ReponseAssistant> repondre(String question, {required String semaine, int? magasinParDefaut}) async {
    final q = normaliser(question);
    if (q.isEmpty) return const ReponseAssistant('Posez votre question sur une commande, un rayon ou le modèle.');

    final m = RegExp(r'\b(?:magasin|mag|store)\s*(?:n\s*)?(\d{1,2})\b').firstMatch(q);
    var magasin = m == null ? null : int.parse(m.group(1)!);
    final rayon = trouverRayon(q);
    final veutDonnees = RegExp(r'\b(prevision|prevoir|combien|commande|commander|quantite|bon)\b').hasMatch(q);

    if (veutDonnees && (magasin != null || rayon != null)) {
      magasin ??= magasinParDefaut;
      if (magasin == null) {
        return const ReponseAssistant('Précisez le magasin, par exemple « prévision magasin 44 fruits et légumes ».');
      }
      try {
        if (rayon != null) {
          final r = await service.prevision(magasin, rayon, semaine);
          final d = r.donnees as Map<String, dynamic>;
          var texte = 'Magasin $magasin, ${nomRayon(rayon).toLowerCase()} : commandez ${nombre(d['commande_conseillee'] as num)} '
              'unités, pour des ventes prévues de ${nombre(d['prevision'] as num)}.';
          final promo = (d['promo_prevue'] as num?) ?? 0;
          if (promo > 0) texte += ' Une promotion est prévue cette semaine (${_decimal(promo)} articles en moyenne).';
          if (r.horsLigne) texte += ' (Réponse enregistrée : le service ne répond pas.)';
          return ReponseAssistant(texte,
              action: ActionAssistant(
                  libelle: 'Ouvrir la prévision détaillée', magasin: magasin, semaine: semaine, rayon: rayon));
        }
        final r = await service.magasin(magasin, semaine);
        final d = r.donnees as Map<String, dynamic>;
        final lignes = List<Map<String, dynamic>>.from(d['lignes'] as List);
        final premiers = lignes
            .take(3)
            .map((l) => '${nomRayon(l['family'] as String).toLowerCase()} (${nombre(l['commande_conseillee'] as num)})')
            .join(', ');
        return ReponseAssistant(
            'Magasin $magasin : commandez ${nombre(d['total_commande'] as num)} unités au total cette semaine. '
            'Les plus gros postes : $premiers.',
            action: ActionAssistant(libelle: 'Ouvrir le bon de commande', magasin: magasin, semaine: semaine));
      } on ErreurService catch (e) {
        return ReponseAssistant(e.message);
      }
    }

    final trouve = moteur.chercher(question);
    if (trouve.sujet == null) return const ReponseAssistant(_exemples, inconnue: true);
    return ReponseAssistant(moteur.reponse(trouve.sujet!));
  }
}
