// Tests sans ecran de la couche service : le serveur est simule, aucun reseau n'est utilise.
//   flutter test
import 'dart:convert';

import 'package:commande_semaine/service.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:shared_preferences/shared_preferences.dart';

final bonDeCommande = {
  'store_nbr': 44,
  'semaine': '2017-06-05',
  'total_commande': 319748.0,
  'lignes': [
    {'family': 'PRODUCE', 'commande_conseillee': 65551.0, 'prevision': 66889.0, 'perissable': true, 'promo_prevue': 32.9},
  ],
};

ServicePrevision service(http.Client client) =>
    ServicePrevision(client: client, urlApi: 'http://test', cleApi: 'cle-test');

http.Response json(Object corps, [int code = 200]) =>
    http.Response.bytes(utf8.encode(jsonEncode(corps)), code, headers: {'content-type': 'application/json'});

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();
  setUp(() => SharedPreferences.setMockInitialValues({}));

  test('1. succes : donnees recues, cle envoyee, copie gardee', () async {
    String? cleRecue;
    final client = MockClient((requete) async {
      cleRecue = requete.headers['X-API-Key'];
      return json(bonDeCommande);
    });
    final r = await service(client).magasin(44, '2017-06-05');
    expect(cleRecue, 'cle-test');
    expect(r.horsLigne, isFalse);
    expect((r.donnees as Map)['total_commande'], 319748.0);
    final prefs = await SharedPreferences.getInstance();
    expect(prefs.getString('copie:magasin:44:2017-06-05'), isNotNull);
  });

  test('2. cle refusee : message clair', () async {
    final client = MockClient((_) async => json({'detail': 'Cle invalide'}, 401));
    await expectLater(
      service(client).magasin(44, '2017-06-05'),
      throwsA(isA<ErreurService>().having((e) => e.message, 'message', contains('Accès refusé'))),
    );
  });

  test('3. donnee introuvable : message clair', () async {
    final client = MockClient((_) async => json({'detail': 'Aucune donnee'}, 404));
    await expectLater(
      service(client).prevision(44, 'INCONNU', '2017-06-05'),
      throwsA(isA<ErreurService>().having((e) => e.message, 'message', contains('Aucune donnée'))),
    );
  });

  test('4. service coupe avec copie : la copie est servie et signalee', () async {
    await service(MockClient((_) async => json(bonDeCommande))).magasin(44, '2017-06-05');
    final coupe = MockClient((_) async => throw http.ClientException('connexion refusee'));
    final r = await service(coupe).magasin(44, '2017-06-05');
    expect(r.horsLigne, isTrue);
    expect(r.dateCopie, isNotNull);
    expect((r.donnees as Map)['total_commande'], 319748.0);
  });

  test('5. service coupe sans copie : message clair', () async {
    final coupe = MockClient((_) async => throw http.ClientException('connexion refusee'));
    await expectLater(
      service(coupe).magasin(12, '2017-06-05'),
      throwsA(isA<ErreurService>().having((e) => e.message, 'message', contains('ne répond pas'))),
    );
  });

  test('6. erreur du serveur : la copie prend le relais', () async {
    await service(MockClient((_) async => json(bonDeCommande))).magasin(44, '2017-06-05');
    final r = await service(MockClient((_) async => http.Response('erreur', 500))).magasin(44, '2017-06-05');
    expect(r.horsLigne, isTrue);
  });

  test('7. hypotheses : envoyees a l\'API et jamais gardees en copie', () async {
    Map<String, dynamic>? corps;
    final client = MockClient((requete) async {
      corps = jsonDecode(requete.body) as Map<String, dynamic>;
      return json({'prevision': 1.0, 'commande_conseillee': 1.0});
    });
    await service(client).prevision(44, 'PRODUCE', '2017-06-05', hypotheses: {'promo_moy': 40});
    expect(corps?['scenario'], {'promo_moy': 40});
    final prefs = await SharedPreferences.getInstance();
    expect(prefs.getKeys().where((k) => k.startsWith('copie:prevision')), isEmpty);
  });
}
