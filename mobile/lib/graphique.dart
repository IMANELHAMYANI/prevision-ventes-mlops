import 'dart:math' as math;

import 'package:material_ui/material_ui.dart';

import 'libelles.dart';
import 'theme.dart';

/// Une courbe du graphique : cle dans les donnees de l'API, nom et couleur (memes que le site).
class SerieCourbe {
  const SerieCourbe(this.cle, this.libelle, this.couleur, {this.epaisseur = 2.2, this.aire = false});
  final String cle;
  final String libelle;
  final Color couleur;
  final double epaisseur;
  final bool aire;
}

const serieReel = SerieCourbe('ventes_reelles', 'Ventes réelles', Couleurs.encre, epaisseur: 2);
const seriePrevision = SerieCourbe('prevision', 'Prévision', Couleurs.vertVif, epaisseur: 2.6, aire: true);
const serieCommande = SerieCourbe('commande_conseillee', 'Commande conseillée', Couleurs.bleu, epaisseur: 2);

const seriesMagasin = [serieCommande, seriePrevision, serieReel];
const seriesRayon = [seriePrevision, serieReel];

const _moisCourts = ['janv.', 'févr.', 'mars', 'avr.', 'mai', 'juin', 'juil.', 'août', 'sept.', 'oct.', 'nov.', 'déc.'];

/// Axe resserre autour des valeurs, graduations rondes (meme calcul que web/commandes/graphique.py).
class Axe {
  Axe(this.vmin, this.vmax, this.pas);
  final double vmin;
  final double vmax;
  final double pas;

  static double pasRond(double etendue) {
    final brut = math.max(etendue, 1e-9) / 4;
    final puissance = math.pow(10, (math.log(brut) / math.ln10).floor()).toDouble();
    for (final m in const [1.0, 2.0, 2.5, 5.0, 10.0]) {
      if (m * puissance >= brut) return m * puissance;
    }
    return 10 * puissance;
  }

  factory Axe.pour(List<double> valeurs) {
    final bas = valeurs.reduce(math.min);
    final haut = valeurs.reduce(math.max);
    final etendue = (haut - bas) * 1.15;
    final pas = pasRond(etendue != 0 ? etendue : (haut != 0 ? haut : 1));
    final plancher = (bas / pas).floorToDouble() * pas;
    final vmin = math.max(0.0, plancher - (bas - plancher < pas * .2 ? pas : 0));
    var vmax = vmin + 4 * pas;
    while (vmax < haut) {
      vmax += pas;
    }
    return Axe(vmin, vmax, pas);
  }

  List<double> get graduations => [for (var k = 0; k <= ((vmax - vmin) / pas).round(); k++) vmin + pas * k];
}

/// Nombre court pour l'axe : 320000 -> "320 k", 2500 -> "2 500".
String nombreAxe(double v) {
  if (v.abs() >= 10000) {
    final k = v / 1000;
    final texte = k == k.roundToDouble() ? nombre(k) : k.toStringAsFixed(1).replaceAll('.', ',');
    return '$texte k';
  }
  return nombre(v);
}

/// Courbes des 26 dernieres semaines. Toucher ou glisser sur le graphique affiche le detail d'une semaine,
/// comme l'infobulle du site au survol.
class CourbesVentes extends StatefulWidget {
  const CourbesVentes({super.key, required this.points, required this.series, this.semaineChoisie, this.hauteur = 210});
  final List<Map<String, dynamic>> points;
  final List<SerieCourbe> series;
  final String? semaineChoisie;
  final double hauteur;

  @override
  State<CourbesVentes> createState() => _CourbesVentesState();
}

class _CourbesVentesState extends State<CourbesVentes> {
  int? _index;

  static const _gauche = 46.0;
  static const _droite = 8.0;

  int get _indexChoisi {
    final i = widget.points.indexWhere((p) => p['semaine'].toString() == widget.semaineChoisie);
    return i >= 0 ? i : widget.points.length - 1;
  }

  void _toucher(double x, double largeur) {
    final n = widget.points.length;
    if (n == 0) return;
    final rel = ((x - _gauche) / (largeur - _gauche - _droite)).clamp(0.0, 1.0);
    setState(() => _index = (rel * (n - 1)).round());
  }

  @override
  void didUpdateWidget(CourbesVentes ancien) {
    super.didUpdateWidget(ancien);
    if (ancien.points != widget.points) _index = null;
  }

  @override
  Widget build(BuildContext context) {
    if (widget.points.isEmpty) {
      return const Padding(
        padding: EdgeInsets.symmetric(vertical: 24),
        child: Text('Pas encore d\'historique pour ce choix.', style: TextStyle(color: Couleurs.encreDouce)),
      );
    }
    final index = _index ?? _indexChoisi;
    final point = widget.points[index];
    return Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
      _Detail(point: point, series: widget.series),
      const SizedBox(height: 10),
      LayoutBuilder(builder: (context, contraintes) {
        final largeur = contraintes.maxWidth;
        return GestureDetector(
          behavior: HitTestBehavior.opaque,
          onTapDown: (d) => _toucher(d.localPosition.dx, largeur),
          onHorizontalDragUpdate: (d) => _toucher(d.localPosition.dx, largeur),
          child: Semantics(
            label: 'Graphique des ventes des ${widget.points.length} dernières semaines',
            child: CustomPaint(
              size: Size(largeur, widget.hauteur),
              painter: _Peintre(
                points: widget.points,
                series: widget.series,
                indexSurligne: widget.semaineChoisie == null ? null : _indexChoisi,
                indexCurseur: index,
                gauche: _gauche,
                droite: _droite,
              ),
            ),
          ),
        );
      }),
      const SizedBox(height: 12),
      Wrap(spacing: 14, runSpacing: 6, children: [
        for (final s in widget.series) _Cle(couleur: s.couleur, libelle: s.libelle),
        if (widget.semaineChoisie != null)
          const _Cle(couleur: Color(0x99F5C33B), libelle: 'Semaine choisie', carre: true),
      ]),
    ]);
  }
}

class _Detail extends StatelessWidget {
  const _Detail({required this.point, required this.series});
  final Map<String, dynamic> point;
  final List<SerieCourbe> series;

  @override
  Widget build(BuildContext context) {
    final jour = DateTime.parse(point['semaine'].toString());
    return Container(
      width: double.infinity,
      padding: const EdgeInsets.fromLTRB(12, 10, 12, 10),
      decoration: BoxDecoration(color: Couleurs.fond, borderRadius: BorderRadius.circular(12)),
      child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        Text('Semaine du ${jour.day} ${_moisCourts[jour.month - 1]} ${jour.year}',
            style: const TextStyle(fontSize: 12.5, fontWeight: FontWeight.w700, color: Couleurs.encreDouce)),
        const SizedBox(height: 6),
        Wrap(spacing: 16, runSpacing: 4, children: [
          for (final s in series)
            Row(mainAxisSize: MainAxisSize.min, children: [
              Container(width: 8, height: 8, decoration: BoxDecoration(color: s.couleur, shape: BoxShape.circle)),
              const SizedBox(width: 6),
              Text(nombre(point[s.cle] as num?), style: const TextStyle(fontWeight: FontWeight.w800, fontSize: 14.5)),
            ]),
        ]),
      ]),
    );
  }
}

class _Cle extends StatelessWidget {
  const _Cle({required this.couleur, required this.libelle, this.carre = false});
  final Color couleur;
  final String libelle;
  final bool carre;

  @override
  Widget build(BuildContext context) {
    return Row(mainAxisSize: MainAxisSize.min, children: [
      Container(
        width: carre ? 10 : 16,
        height: carre ? 10 : 4,
        decoration: BoxDecoration(color: couleur, borderRadius: BorderRadius.circular(carre ? 3 : 99)),
      ),
      const SizedBox(width: 6),
      Text(libelle, style: const TextStyle(fontSize: 12, color: Couleurs.encreDouce, fontWeight: FontWeight.w600)),
    ]);
  }
}

class _Peintre extends CustomPainter {
  _Peintre({
    required this.points,
    required this.series,
    required this.indexSurligne,
    required this.indexCurseur,
    required this.gauche,
    required this.droite,
  });

  final List<Map<String, dynamic>> points;
  final List<SerieCourbe> series;
  final int? indexSurligne;
  final int indexCurseur;
  final double gauche;
  final double droite;

  static const _haut = 8.0;
  static const _bas = 24.0;

  double? _valeur(Map<String, dynamic> p, String cle) => (p[cle] as num?)?.toDouble();

  void _texte(Canvas canvas, String texte, Offset position, {TextAlign alignement = TextAlign.left}) {
    final tp = TextPainter(
      text: TextSpan(
          text: texte,
          style: const TextStyle(fontFamily: police, fontSize: 10.5, color: Couleurs.encrePale, fontWeight: FontWeight.w600)),
      textDirection: TextDirection.ltr,
    )..layout();
    final dx = switch (alignement) {
      TextAlign.right => position.dx - tp.width,
      TextAlign.center => position.dx - tp.width / 2,
      _ => position.dx,
    };
    tp.paint(canvas, Offset(dx, position.dy - tp.height / 2));
  }

  @override
  void paint(Canvas canvas, Size size) {
    final valeurs = [
      for (final p in points)
        for (final s in series)
          if (_valeur(p, s.cle) != null) _valeur(p, s.cle)!,
    ];
    if (valeurs.isEmpty) return;
    final axe = Axe.pour(valeurs);
    final n = points.length;
    final largeurUtile = size.width - gauche - droite;
    final hauteurUtile = size.height - _haut - _bas;
    double x(int i) => gauche + largeurUtile * (n > 1 ? i / (n - 1) : 0.5);
    double y(double v) => _haut + hauteurUtile * (1 - (v - axe.vmin) / (axe.vmax - axe.vmin));

    // semaine choisie (bande jaune, comme .semaine-choisie du site)
    if (indexSurligne != null) {
      canvas.drawRRect(
        RRect.fromRectAndRadius(Rect.fromLTWH(x(indexSurligne!) - 6, _haut, 12, hauteurUtile), const Radius.circular(3)),
        Paint()..color = const Color(0x59F5C33B),
      );
    }

    // grille horizontale et graduations
    final grille = Paint()
      ..color = Couleurs.trait
      ..strokeWidth = 1;
    for (final v in axe.graduations) {
      canvas.drawLine(Offset(gauche, y(v)), Offset(size.width - droite, y(v)), grille);
      _texte(canvas, nombreAxe(v), Offset(gauche - 6, y(v)), alignement: TextAlign.right);
    }

    // un repere par mois, en sautant un mois sur deux si la place manque
    int? moisVu;
    var dernierX = -100.0;
    for (var i = 0; i < n; i++) {
      final jour = DateTime.parse(points[i]['semaine'].toString());
      if (jour.month != moisVu) {
        moisVu = jour.month;
        if (x(i) - dernierX >= 38) {
          _texte(canvas, _moisCourts[jour.month - 1], Offset(x(i), size.height - 9), alignement: TextAlign.center);
          dernierX = x(i);
        }
      }
    }

    // aire en degrade sous la prevision
    for (final s in series.where((s) => s.aire)) {
      final indices = [for (var i = 0; i < n; i++) if (_valeur(points[i], s.cle) != null) i];
      if (indices.length < 2) continue;
      final aire = Path()..moveTo(x(indices.first), y(axe.vmin));
      for (final i in indices) {
        aire.lineTo(x(i), y(_valeur(points[i], s.cle)!));
      }
      aire
        ..lineTo(x(indices.last), y(axe.vmin))
        ..close();
      canvas.drawPath(
        aire,
        Paint()
          ..shader = LinearGradient(
            begin: Alignment.topCenter,
            end: Alignment.bottomCenter,
            colors: [Couleurs.vertMoyen.withValues(alpha: .22), Couleurs.vertMoyen.withValues(alpha: 0)],
          ).createShader(Rect.fromLTWH(0, _haut, size.width, hauteurUtile)),
      );
    }

    // courbes (interrompues quand une valeur manque, par exemple les ventes d'une semaine a venir)
    for (final s in series) {
      final chemin = Path();
      var leve = true;
      for (var i = 0; i < n; i++) {
        final v = _valeur(points[i], s.cle);
        if (v == null) {
          leve = true;
          continue;
        }
        if (leve) {
          chemin.moveTo(x(i), y(v));
          leve = false;
        } else {
          chemin.lineTo(x(i), y(v));
        }
      }
      canvas.drawPath(
        chemin,
        Paint()
          ..color = s.couleur
          ..style = PaintingStyle.stroke
          ..strokeWidth = s.epaisseur
          ..strokeCap = StrokeCap.round
          ..strokeJoin = StrokeJoin.round,
      );
    }

    // curseur de la semaine touchee
    final xc = x(indexCurseur);
    canvas.drawLine(
      Offset(xc, _haut),
      Offset(xc, _haut + hauteurUtile),
      Paint()
        ..color = Couleurs.encrePale
        ..strokeWidth = 1,
    );
    for (final s in series) {
      final v = _valeur(points[indexCurseur], s.cle);
      if (v == null) continue;
      canvas.drawCircle(Offset(xc, y(v)), 4.5, Paint()..color = Colors.white);
      canvas.drawCircle(
        Offset(xc, y(v)),
        4.5,
        Paint()
          ..color = s.couleur
          ..style = PaintingStyle.stroke
          ..strokeWidth = 2.2,
      );
    }
  }

  @override
  bool shouldRepaint(_Peintre ancien) =>
      ancien.points != points || ancien.indexCurseur != indexCurseur || ancien.indexSurligne != indexSurligne;
}
