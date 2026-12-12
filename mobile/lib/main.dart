import 'package:material_ui/material_ui.dart';

import 'assistant.dart';
import 'ecrans/a_propos.dart';
import 'ecrans/commande.dart';
import 'ecrans/discussion.dart';
import 'ecrans/historique.dart';
import 'ecrans/prevision.dart';
import 'ecrans/tableau.dart';
import 'etat.dart';
import 'service.dart';
import 'theme.dart';

void main() => runApp(const ApplicationCommande());

class ApplicationCommande extends StatelessWidget {
  const ApplicationCommande({super.key, this.service});
  final ServicePrevision? service;

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'Commande de la semaine',
      debugShowCheckedModeBanner: false,
      theme: themeApplication(),
      home: Accueil(service: service ?? ServicePrevision()),
    );
  }
}

/// Les memes pages que le menu du site, en barre de navigation, et l'assistant en bulle.
class Accueil extends StatefulWidget {
  const Accueil({super.key, required this.service});
  final ServicePrevision service;

  @override
  State<Accueil> createState() => _AccueilState();
}

class _AccueilState extends State<Accueil> {
  late final EtatApp _etat = EtatApp(widget.service);
  final _discussion = Discussion();
  late final Future<Assistant> _assistant = Assistant.charger(widget.service);
  int _onglet = 0;

  @override
  void initState() {
    super.initState();
    _etat.allerA = (i) => setState(() => _onglet = i);
    _etat.demarrer();
  }

  @override
  void dispose() {
    _etat.dispose();
    _discussion.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      body: IndexedStack(index: _onglet, children: [
        EcranTableau(etat: _etat),
        EcranCommande(etat: _etat),
        EcranPrevision(etat: _etat),
        EcranHistorique(etat: _etat),
        EcranAPropos(service: widget.service),
      ]),
      floatingActionButton: BulleAssistant(
        discussion: _discussion,
        ouvrir: () => ouvrirDiscussion(context, etat: _etat, discussion: _discussion, assistant: _assistant),
      ),
      bottomNavigationBar: DecoratedBox(
        decoration: const BoxDecoration(border: Border(top: BorderSide(color: Couleurs.trait))),
        child: NavigationBar(
          selectedIndex: _onglet,
          onDestinationSelected: (i) => setState(() => _onglet = i),
          destinations: const [
            NavigationDestination(icon: Icon(Icons.space_dashboard_outlined), selectedIcon: Icon(Icons.space_dashboard_rounded), label: 'Accueil'),
            NavigationDestination(icon: Icon(Icons.receipt_long_outlined), selectedIcon: Icon(Icons.receipt_long_rounded), label: 'Commande'),
            NavigationDestination(icon: Icon(Icons.trending_up_rounded), label: 'Prévoir'),
            NavigationDestination(icon: Icon(Icons.history_rounded), label: 'Historique'),
            NavigationDestination(icon: Icon(Icons.info_outline_rounded), selectedIcon: Icon(Icons.info_rounded), label: 'Infos'),
          ],
        ),
      ),
    );
  }
}
