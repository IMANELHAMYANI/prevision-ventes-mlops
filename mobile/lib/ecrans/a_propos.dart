import 'package:material_ui/material_ui.dart';

import '../libelles.dart';
import '../service.dart';
import '../theme.dart';
import '../widgets.dart';

/// Comment ca marche (page du site) : resultats du modele, etapes du calcul, donnees utilisees.
class EcranAPropos extends StatefulWidget {
  const EcranAPropos({super.key, required this.service});
  final ServicePrevision service;

  @override
  State<EcranAPropos> createState() => _EcranAProposState();
}

class _EcranAProposState extends State<EcranAPropos> {
  Map<String, dynamic>? _info;

  @override
  void initState() {
    super.initState();
    _charger();
  }

  Future<void> _charger() async {
    try {
      final r = await widget.service.info();
      if (mounted) setState(() => _info = r.donnees as Map<String, dynamic>);
    } on ErreurService {
      // les explications restent lisibles sans le service
    }
  }

  String _pct(num? fraction) => fraction == null ? '–' : (100 * fraction).toStringAsFixed(1).replaceAll('.', ',');

  @override
  Widget build(BuildContext context) {
    final m = Map<String, dynamic>.from((_info?['metriques'] as Map?) ?? const {});
    final date = (_info?['date_export'] as String?)?.substring(0, 10);
    final gain = m['gain_annuel_mad'] as num?;

    return PageOnglet(
      titre: 'Comment ça marche',
      sousTitre: 'Comment les quantités sont calculées, et avec quels résultats',
      actualiser: _charger,
      enfants: [
        if (_info != null)
          GrilleDeux(enfants: [
            Indicateur(
              icone: Icons.update_rounded,
              teinte: Teinte.vert,
              titre: 'Dernière mise à jour',
              valeur: date == null ? '–' : dateLisible(date).replaceFirst(RegExp(r' \d{4}$'), ''),
              pied: date == null ? null : 'Le modèle se met à jour chaque lundi',
            ),
            Indicateur(
              icone: Icons.trending_up_rounded,
              teinte: Teinte.vert,
              titre: 'Erreur de prévision',
              valeur: _pct(m['wape_test'] as num?),
              sur: ' %',
              pied: 'des volumes, en moyenne (ancienne méthode : ${_pct((m['wape_test_regle_actuelle'] as num?) ?? 0.0903)} %)',
            ),
            Indicateur(
              icone: Icons.compare_arrows_rounded,
              teinte: Teinte.bleu,
              titre: 'Coût des erreurs',
              valeur: '−${((m['gain_cout_pct'] as num?) ?? 0).round()}',
              sur: ' %',
              pied: "ruptures et invendus, comparé à l'ancienne méthode",
            ),
            Indicateur(
              icone: Icons.payments_outlined,
              teinte: Teinte.jaune,
              titre: 'Gain estimé',
              valeur: gain == null ? '–' : (gain / 1e6).toStringAsFixed(1).replaceAll('.', ','),
              sur: ' M MAD / an',
              pied: 'pour les 54 magasins',
            ),
          ]),
        Carte(
          titre: 'Comment sont calculées les quantités',
          enfant: Column(children: [
            _etape(1, 'Prévoir les ventes',
                "Un modèle d'apprentissage automatique estime les ventes de la semaine à partir du niveau habituel du "
                    'rayon, des promotions prévues, des jours fériés et des fermetures, de la saison et de la météo des '
                    'semaines précédentes. Il a appris sur les ventes de 54 magasins entre 2013 et 2016.'),
            _etape(2, 'Décider de la commande',
                "La prévision est multipliée par un coefficient propre au rayon : au-dessus de 1 pour l'épicerie et le "
                    'bazar (jusqu\'à 1,30), proche de 1 pour le frais, où un invendu est jeté.'),
            _etape(3, 'Se mettre à jour',
                'Chaque lundi, le modèle est réentraîné avec la semaine écoulée. Une nouvelle version n\'est mise en '
                    'service que si elle fait mieux que celle en place.',
                dernier: true),
            const SizedBox(height: 6),
            const Text(
              "Résultats mesurés sur 23 semaines (mars à août 2017) que le modèle n'avait jamais vues. Les montants en "
              "dirhams reposent sur des hypothèses de prix et de marges par rayon, l'enseigne ne publiant pas ses prix ; "
              'ils indiquent un ordre de grandeur.',
              style: TextStyle(fontSize: 12.5, color: Couleurs.encreDouce, height: 1.5),
            ),
          ]),
        ),
        Carte(
          titre: 'Données utilisées',
          enfant: Column(children: [
            _source('Ventes, promotions, magasins, jours fériés', 'Favorita (Kaggle)'),
            _source('Température et pluie par ville', 'NASA POWER'),
            _source('Commerces autour de chaque ville', 'OpenStreetMap'),
            _source('Cours du dollar en dirhams', 'Bank Al-Maghrib', dernier: true),
          ]),
        ),
        const Carte(
          titre: 'Données personnelles',
          enfant: Text(
            "L'application ne traite aucune donnée personnelle : les ventes sont agrégées par magasin et par rayon. "
            "Elle n'est pas concernée par une déclaration à la CNDP au titre de la loi 09-08.",
            style: TextStyle(height: 1.5),
          ),
        ),
      ],
    );
  }

  Widget _etape(int numero, String titre, String texte, {bool dernier = false}) {
    return Padding(
      padding: EdgeInsets.only(bottom: dernier ? 8 : 16),
      child: Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
        Container(
          width: 30,
          height: 30,
          alignment: Alignment.center,
          decoration: BoxDecoration(color: Couleurs.vertPale, borderRadius: BorderRadius.circular(10)),
          child: Text('$numero', style: const TextStyle(color: Couleurs.vertMoyen, fontWeight: FontWeight.w800)),
        ),
        const SizedBox(width: 12),
        Expanded(
          child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
            Text(titre, style: const TextStyle(fontWeight: FontWeight.w800, fontSize: 15)),
            const SizedBox(height: 3),
            Text(texte, style: const TextStyle(color: Couleurs.encreDouce, height: 1.5, fontSize: 13.5)),
          ]),
        ),
      ]),
    );
  }

  Widget _source(String quoi, String source, {bool dernier = false}) {
    return Container(
      padding: const EdgeInsets.symmetric(vertical: 10),
      decoration: BoxDecoration(border: dernier ? null : const Border(bottom: BorderSide(color: Couleurs.trait))),
      child: Row(children: [
        Expanded(child: Text(quoi, style: const TextStyle(fontSize: 13.5))),
        const SizedBox(width: 10),
        Text(source, style: const TextStyle(fontWeight: FontWeight.w700, fontSize: 13.5)),
      ]),
    );
  }
}
