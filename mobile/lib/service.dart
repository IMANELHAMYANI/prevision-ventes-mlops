import 'dart:async';
import 'dart:convert';

import 'package:http/http.dart' as http;
import 'package:shared_preferences/shared_preferences.dart';

import 'config.dart';

/// Erreur destinee a l'utilisateur : le message est deja redige en francais simple.
class ErreurService implements Exception {
  ErreurService(this.message);
  final String message;
  @override
  String toString() => message;
}

/// Reponse du service, eventuellement servie depuis la copie gardee sur le telephone.
class Reponse {
  Reponse(this.donnees, {this.horsLigne = false, this.dateCopie});
  final dynamic donnees;
  final bool horsLigne;
  final DateTime? dateCopie;
}

/// Couche service : seul endroit de l'application qui parle a l'API.
///
/// Quand le service ne repond pas (coupe, reseau absent, delai depasse), on renvoie la derniere
/// reponse gardee pour la meme demande, en le signalant (horsLigne = true).
class ServicePrevision {
  ServicePrevision({http.Client? client, String? urlApi, String? cleApi})
      : _client = client ?? http.Client(),
        _url = urlApi ?? Config.urlApi,
        _cle = cleApi ?? Config.cleApi;

  final http.Client _client;
  final String _url;
  final String _cle;

  static const _messages = {
    401: "Accès refusé par le service de prévision. Vérifiez la clé fournie au lancement de l'application.",
    404: 'Aucune donnée pour ce magasin, ce rayon ou cette semaine.',
    422: "Cette demande n'est pas valide.",
    429: 'Trop de demandes en une minute. Patientez un instant.',
  };
  static const _injoignable = 'Le service de prévision ne répond pas.';

  Map<String, String> get _entetes => {'X-API-Key': _cle, 'Content-Type': 'application/json'};

  Future<Reponse> _appel(String methode, String chemin, {Object? corps, String? cleCopie}) async {
    final uri = Uri.parse('$_url$chemin');
    http.Response r;
    try {
      r = methode == 'GET'
          ? await _client.get(uri, headers: _entetes).timeout(Config.delai)
          : await _client.post(uri, headers: _entetes, body: jsonEncode(corps)).timeout(Config.delai);
    } on TimeoutException {
      return _copie(cleCopie);
    } on http.ClientException {
      return _copie(cleCopie);
    }
    if (r.statusCode == 200) {
      final donnees = jsonDecode(utf8.decode(r.bodyBytes));
      if (cleCopie != null) await _garder(cleCopie, donnees);
      return Reponse(donnees);
    }
    if (r.statusCode >= 500) return _copie(cleCopie);
    throw ErreurService(_messages[r.statusCode] ?? 'Réponse inattendue du service (${r.statusCode}).');
  }

  Future<void> _garder(String cle, dynamic donnees) async {
    final prefs = await SharedPreferences.getInstance();
    await prefs.setString('copie:$cle',
        jsonEncode({'date': DateTime.now().toIso8601String(), 'donnees': donnees}));
  }

  Future<Reponse> _copie(String? cle) async {
    if (cle != null) {
      final prefs = await SharedPreferences.getInstance();
      final texte = prefs.getString('copie:$cle');
      if (texte != null) {
        final copie = jsonDecode(texte) as Map<String, dynamic>;
        return Reponse(copie['donnees'], horsLigne: true, dateCopie: DateTime.tryParse(copie['date'] as String));
      }
    }
    throw ErreurService("$_injoignable Aucune copie n'est enregistrée sur ce téléphone pour cette demande.");
  }

  // ---------------------------------------------------------------- appels
  Future<Reponse> info() => _appel('GET', '/v1/model-info', cleCopie: 'info');

  Future<Reponse> referentiel() => _appel('GET', '/v1/referentiel', cleCopie: 'referentiel');

  Future<Reponse> magasin(int magasin, String semaine) => _appel('POST', '/v1/predict/magasin',
      corps: {'store_nbr': magasin, 'semaine': semaine}, cleCopie: 'magasin:$magasin:$semaine');

  /// Ventes reelles, prevision et commande des 26 dernieres semaines, tous rayons du magasin.
  Future<Reponse> historiqueMagasin(int magasin) => _appel('GET', '/v1/historique/magasin?store_nbr=$magasin&nb_semaines=26',
      cleCopie: 'historique:$magasin');

  /// Ventes reelles et prevision des 26 dernieres semaines pour un rayon.
  Future<Reponse> historiqueRayon(int magasin, String rayon) => _appel(
      'GET', '/v1/historique?store_nbr=$magasin&family=${Uri.encodeQueryComponent(rayon)}&nb_semaines=26',
      cleCopie: 'historique:$magasin:$rayon');

  Future<Reponse> prevision(int magasin, String rayon, String semaine, {Map<String, num>? hypotheses}) {
    final corps = <String, dynamic>{'store_nbr': magasin, 'family': rayon, 'semaine': semaine};
    final avecHypotheses = hypotheses != null && hypotheses.isNotEmpty;
    if (avecHypotheses) corps['scenario'] = hypotheses;
    return _appel('POST', '/v1/predict', corps: corps,
        cleCopie: avecHypotheses ? null : 'prevision:$magasin:$rayon:$semaine');
  }
}
