// Tests des formats d'affichage, du graphique et de composants, sans reseau.
import 'package:commande_semaine/graphique.dart';
import 'package:commande_semaine/libelles.dart';
import 'package:commande_semaine/widgets.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';

void main() {
  test('nombres a la francaise', () {
    expect(nombre(319748.4), '319\u00a0748');
    expect(nombre(950), '950');
    expect(nombre(-1236), '−1\u00a0236');
    expect(nombre(null), '–');
  });

  test('dates lisibles et noms de rayons', () {
    expect(dateLisible('2017-06-05'), '5 juin 2017');
    expect(nomRayon('PRODUCE'), 'Fruits et légumes');
    expect(nomRayon('INCONNU'), 'INCONNU');
  });

  test('axe du graphique : memes graduations que le site', () {
    final a = Axe.pour([250000, 330000]);
    expect([a.vmin, a.vmax, a.pas], [225000, 350000, 25000]);
    final b = Axe.pour([12.5, 40]);
    expect([b.vmin, b.vmax, b.pas], [10, 50, 10]);
    expect(nombreAxe(325000), '325 k');
    expect(nombreAxe(2500), nombre(2500));
  });

  testWidgets('le bandeau hors ligne explique la situation', (tester) async {
    await tester.pumpWidget(MaterialApp(home: Scaffold(body: BandeauHorsLigne(date: DateTime(2017, 6, 5, 9, 30)))));
    expect(find.textContaining('Mode hors ligne'), findsOneWidget);
    expect(find.textContaining('5 juin 2017 à 09:30'), findsOneWidget);
  });

  testWidgets('le graphique affiche le detail de la semaine choisie', (tester) async {
    final points = [
      for (var i = 0; i < 6; i++)
        {
          'semaine': DateTime(2017, 6, 5 + 7 * i).toIso8601String().substring(0, 10),
          'prevision': 1000.0 + 50 * i,
          'ventes_reelles': i < 5 ? 990.0 + 40 * i : null,
        },
    ];
    await tester.pumpWidget(MaterialApp(
      home: Scaffold(
        body: SizedBox(width: 400, child: CourbesVentes(points: points, series: seriesRayon, semaineChoisie: '2017-06-12')),
      ),
    ));
    expect(find.text('Semaine du 12 juin 2017'), findsOneWidget);
    expect(find.text(nombre(1050)), findsOneWidget);
    expect(find.text('Semaine choisie'), findsOneWidget);
  });
}
