import 'package:material_ui/material_ui.dart';

import '../etat.dart';
import '../graphique.dart';
import '../libelles.dart';
import '../service.dart';
import '../theme.dart';
import '../widgets.dart';

/// Nouvelle prevision (page du site) : magasin, rayon, semaine, hypotheses facultatives, puis resultat
/// et historique du rayon. Ouvert depuis un rayon (lancer = true), l'ecran calcule tout de suite.
class EcranPrevision extends StatefulWidget {
  const EcranPrevision({super.key, required this.etat, this.rayon, this.lancer = false});
  final EtatApp etat;
  final String? rayon;
  final bool lancer;

  @override
  State<EcranPrevision> createState() => _EcranPrevisionState();
}

class _EcranPrevisionState extends State<EcranPrevision> {
  EtatApp get etat => widget.etat;

  late String _rayon = widget.rayon ?? 'PRODUCE';

  // hypotheses : null = « Prevu » (ce qui est planifie pour la semaine)
  int? _promo;
  int? _jours;
  int? _feries;
  Map<String, int>? _prevues;

  String? _cleResultat;
  Reponse? _resultat;
  Map<String, dynamic>? _base;
  Map<String, num> _hypotheses = {};
  List<Map<String, dynamic>> _historique = [];
  String? _erreur;
  bool _chargement = false;

  String get _cle => '${etat.magasin}|${etat.semaine}|$_rayon';

  @override
  void initState() {
    super.initState();
    etat.addListener(_surChangement);
    if (widget.lancer) WidgetsBinding.instance.addPostFrameCallback((_) => _lancer());
  }

  @override
  void dispose() {
    etat.removeListener(_surChangement);
    super.dispose();
  }

  void _surChangement() {
    if (!mounted) return;
    setState(() {
      if (_cleResultat != null && _cleResultat != _cle) _effacer();
    });
  }

  void _effacer() {
    _resultat = null;
    _cleResultat = null;
    _prevues = null;
    _promo = _jours = _feries = null;
  }

  Future<void> _lancer() async {
    if (etat.magasin == null || etat.semaine == null) return;
    final magasin = etat.magasin!;
    final semaine = etat.semaine!;
    final rayon = _rayon;
    setState(() {
      _chargement = true;
      _erreur = null;
    });
    try {
      final base = await etat.service.prevision(magasin, rayon, semaine);
      final b = base.donnees as Map<String, dynamic>;
      final prevues = {
        'promo_moy': (b['promo_prevue'] as num).round(),
        'n_jours_ouverts': (b['jours_ouverts'] as num).toInt(),
        'nb_feries': (b['feries'] as num).toInt(),
      };
      final saisies = {'promo_moy': _promo, 'n_jours_ouverts': _jours, 'nb_feries': _feries};
      final hypotheses = <String, num>{
        for (final e in saisies.entries)
          if (e.value != null && e.value != prevues[e.key]) e.key: e.value!,
      };
      final resultat = hypotheses.isEmpty
          ? base
          : await etat.service.prevision(magasin, rayon, semaine, hypotheses: hypotheses);
      List<Map<String, dynamic>> hist = [];
      try {
        hist = List<Map<String, dynamic>>.from((await etat.service.historiqueRayon(magasin, rayon)).donnees as List);
      } on ErreurService {
        hist = [];
      }
      final r = resultat.donnees as Map<String, dynamic>;
      await etat.noter({
        'type': hypotheses.isEmpty ? 'prevision' : 'scenario',
        'magasin': magasin,
        'rayon': rayon,
        'semaine': semaine,
        'prevision': r['prevision'],
        'commande': r['commande_conseillee'],
        'hypotheses': hypotheses,
        'hors_ligne': resultat.horsLigne,
      });
      if (!mounted) return;
      setState(() {
        _base = b;
        _resultat = resultat;
        _hypotheses = hypotheses;
        _prevues = prevues;
        _historique = hist;
        _cleResultat = '$magasin|$semaine|$rayon';
        _chargement = false;
      });
    } on ErreurService catch (e) {
      if (!mounted) return;
      setState(() {
        _erreur = e.message;
        _chargement = false;
      });
    }
  }

  void _revenirAuPrevu() {
    setState(() => _promo = _jours = _feries = null);
    _lancer();
  }

  void _voirBonDeCommande() {
    if (widget.lancer) Navigator.of(context).pop();
    etat.allerA?.call(1);
  }

  @override
  Widget build(BuildContext context) {
    final enfants = [
      if (etat.erreur != null) CarteErreur(message: etat.erreur!, reessayer: etat.demarrer),
      if (etat.referentiel != null) _formulaire(),
      if (_chargement) const Chargement(),
      if (!_chargement && _erreur != null)
        CarteErreur(titre: "La prévision n'a pas pu être calculée", message: _erreur!, reessayer: _lancer),
      if (!_chargement && _erreur == null && _resultat == null)
        const Carte(
          enfant: Vide(
            icone: Icons.trending_up_rounded,
            titre: "Votre prévision s'affichera ici",
            texte: 'Choisissez un magasin, un rayon et une semaine, puis lancez la prévision. Vous obtiendrez la '
                "quantité à commander, les ventes attendues et l'historique du rayon.",
          ),
        ),
      if (!_chargement && _erreur == null && _resultat != null) ..._affichageResultat(),
    ];

    if (!widget.lancer) {
      return PageOnglet(
        titre: 'Nouvelle prévision',
        sousTitre: 'Choisissez un rayon et une semaine, ajustez les hypothèses, puis lancez la prévision',
        enfants: enfants,
      );
    }
    return Scaffold(
      appBar: AppBar(title: Text(nomRayon(_rayon))),
      body: ListView(padding: const EdgeInsets.fromLTRB(16, 4, 16, 32), children: enfants),
    );
  }

  // ------------------------------------------------------------------ formulaire
  Widget _formulaire() {
    final codes = etat.rayons;
    final perissables = Set<String>.from((etat.referentiel!['perissables'] as List?) ?? const []);
    int parNom(String a, String b) => nomRayon(a).compareTo(nomRayon(b));
    final frais = codes.where(perissables.contains).toList()..sort(parNom);
    final autres = codes.where((c) => !perissables.contains(c)).toList()..sort(parNom);
    DropdownMenuItem<String> groupe(String nom) => DropdownMenuItem(
          value: '#$nom',
          enabled: false,
          child: Text(nom,
              style: const TextStyle(fontWeight: FontWeight.w800, color: Couleurs.encrePale, fontSize: 12.5)),
        );

    return Carte(
      titre: 'Paramètres',
      sousTitre: 'Ce que vous voulez prévoir',
      enfant: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        DropdownButtonFormField<int>(
          key: ValueKey('p-magasin-${etat.magasin}'),
          initialValue: etat.magasin,
          isExpanded: true,
          decoration: const InputDecoration(labelText: 'Magasin', prefixIcon: Icon(Icons.storefront_outlined, size: 20)),
          items: [
            for (final m in etat.magasins)
              DropdownMenuItem(value: m['store_nbr'] as int, child: Text('Magasin ${m['store_nbr']}, ${m['city']}')),
          ],
          onChanged: (v) => etat.choisir(magasin: v),
        ),
        const SizedBox(height: 10),
        DropdownButtonFormField<String>(
          key: ValueKey('p-rayon-$_rayon'),
          initialValue: codes.contains(_rayon) ? _rayon : null,
          isExpanded: true,
          decoration: const InputDecoration(labelText: 'Rayon', prefixIcon: Icon(Icons.category_outlined, size: 20)),
          items: [
            groupe('Frais'),
            for (final c in frais) DropdownMenuItem(value: c, child: Text(nomRayon(c))),
            groupe('Épicerie et bazar'),
            for (final c in autres) DropdownMenuItem(value: c, child: Text(nomRayon(c))),
          ],
          onChanged: (v) {
            if (v == null || v.startsWith('#')) return;
            setState(() {
              _rayon = v;
              if (_cleResultat != null && _cleResultat != _cle) _effacer();
            });
          },
        ),
        const SizedBox(height: 10),
        DropdownButtonFormField<String>(
          key: ValueKey('p-semaine-${etat.semaine}'),
          initialValue: etat.semaine,
          isExpanded: true,
          decoration:
              const InputDecoration(labelText: 'Semaine', prefixIcon: Icon(Icons.calendar_today_outlined, size: 18)),
          items: [for (final s in etat.semaines) DropdownMenuItem(value: s, child: Text('Semaine du ${dateLisible(s)}'))],
          onChanged: (v) => etat.choisir(semaine: v),
        ),
        const SizedBox(height: 18),
        const Text('Hypothèses de la semaine', style: TextStyle(fontWeight: FontWeight.w800, fontSize: 15)),
        const SizedBox(height: 4),
        const Text(
          '« Prévu » reprend ce qui est planifié pour la semaine choisie. Changez une valeur pour simuler une autre situation.',
          style: TextStyle(fontSize: 12.5, color: Couleurs.encreDouce, height: 1.45),
        ),
        const SizedBox(height: 14),
        _nomChamp('Articles en promotion (moyenne par jour)'),
        Row(children: [
          _segment(_libellePrevu('promo_moy'), _promo == null, () => setState(() => _promo = null)),
          Expanded(
            child: Slider(
              value: (_promo ?? _prevues?['promo_moy'] ?? 0).clamp(0, 60).toDouble(),
              min: 0,
              max: 60,
              divisions: 60,
              label: '${_promo ?? _prevues?['promo_moy'] ?? 0}',
              onChanged: (v) => setState(() => _promo = v.round()),
            ),
          ),
          SizedBox(
            width: 30,
            child: Text('${_promo ?? _prevues?['promo_moy'] ?? 0}',
                textAlign: TextAlign.right, style: const TextStyle(fontWeight: FontWeight.w800)),
          ),
        ]),
        const SizedBox(height: 10),
        _nomChamp("Jours d'ouverture"),
        _segments(_libellePrevu('n_jours_ouverts'), 7, _jours, (v) => setState(() => _jours = v)),
        const SizedBox(height: 12),
        _nomChamp('Jours fériés'),
        _segments(_libellePrevu('nb_feries'), 3, _feries, (v) => setState(() => _feries = v)),
        const SizedBox(height: 18),
        FilledButton.icon(
          onPressed: _chargement || etat.magasin == null ? null : _lancer,
          icon: const Icon(Icons.play_arrow_rounded),
          label: Text(_chargement ? 'Calcul en cours…' : 'Lancer la prévision'),
        ),
        if (_resultat != null && _hypotheses.isNotEmpty) ...[
          const SizedBox(height: 8),
          SizedBox(
            width: double.infinity,
            child: OutlinedButton(onPressed: _revenirAuPrevu, child: const Text('Revenir aux valeurs prévues')),
          ),
        ],
      ]),
    );
  }

  String _libellePrevu(String cle) => _prevues == null ? 'Prévu' : 'Prévu (${_prevues![cle]})';

  Widget _nomChamp(String texte) => Padding(
        padding: const EdgeInsets.only(bottom: 6),
        child: Text(texte, style: const TextStyle(fontWeight: FontWeight.w700, fontSize: 13, color: Couleurs.encreDouce)),
      );

  Widget _segment(String libelle, bool choisi, VoidCallback surAppui) => Padding(
        padding: const EdgeInsets.only(right: 6, bottom: 6),
        child: ChoiceChip(
          label: Text(libelle),
          selected: choisi,
          onSelected: (_) => surAppui(),
          showCheckmark: false,
          selectedColor: Couleurs.vertPale,
          backgroundColor: Colors.white,
          side: BorderSide(color: choisi ? Couleurs.vertMoyen : Couleurs.trait),
          labelStyle: TextStyle(
              fontFamily: police, fontWeight: FontWeight.w700, color: choisi ? Couleurs.vert : Couleurs.encreDouce),
          shape: const RoundedRectangleBorder(borderRadius: BorderRadius.all(Radius.circular(10))),
          visualDensity: VisualDensity.compact,
        ),
      );

  Widget _segments(String prevu, int max, int? valeur, ValueChanged<int?> choisir) => Wrap(children: [
        _segment(prevu, valeur == null, () => choisir(null)),
        for (var j = 0; j <= max; j++) _segment('$j', valeur == j, () => choisir(j)),
      ]);

  // ------------------------------------------------------------------ resultat
  List<Widget> _affichageResultat() {
    final r = _resultat!.donnees as Map<String, dynamic>;
    final commande = r['commande_conseillee'] as num;
    final prevision = r['prevision'] as num;
    final marge = commande - prevision;
    final ecartBase = _base == null ? 0 : commande - (_base!['commande_conseillee'] as num);
    final perissable = r['perissable'] == true;
    final coefficient = (r['coefficient_commande'] as num).toDouble();
    final promo = (r['promo_prevue'] as num?) ?? 0;
    final rayon = r['family'] as String? ?? _rayon;

    var explication = perissable
        ? 'Produit frais : la commande suit la prévision au plus près, pour limiter ce qui sera jeté.'
        : coefficient > 1
            ? 'La commande dépasse la prévision : pour ce rayon, manquer une vente coûte plus cher que garder un surplus en réserve.'
            : 'La commande suit la prévision.';
    if (promo > 0 && _hypotheses.isEmpty) {
      explication += ' Une promotion est prévue (${promo.toStringAsFixed(1).replaceAll('.', ',')} articles en moyenne).';
    }

    return [
      if (_resultat!.horsLigne) BandeauHorsLigne(date: _resultat!.dateCopie),
      Banniere(
        contexte: '${nomRayon(rayon)}, ${etat.libelleMagasin(etat.magasin)}, semaine du ${dateLisible(etat.semaine!)}',
        titre: 'Commandez ${nombre(commande)} unités',
      ),
      Carte(
        enfant: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          if (_hypotheses.isNotEmpty) ...[
            Container(
              width: double.infinity,
              padding: const EdgeInsets.all(12),
              decoration: BoxDecoration(color: Couleurs.jaunePale, borderRadius: BorderRadius.circular(12)),
              child: Text(
                'Avec vos hypothèses : ${nombre(ecartBase.abs())} ${ecartBase >= 0 ? 'de plus' : 'de moins'} '
                'que pour la semaine prévue (${nombre(_base!['commande_conseillee'] as num)}).',
                style: const TextStyle(fontWeight: FontWeight.w700, color: Color(0xFF5E4700)),
              ),
            ),
            const SizedBox(height: 12),
          ],
          GrilleDeux(enfants: [
            Tuile(titre: 'Ventes prévues', valeur: nombre(prevision)),
            Tuile(titre: 'Marge de sécurité', valeur: '${marge >= 0 ? '+' : '−'}${nombre(marge.abs())}'),
            Tuile(titre: 'Ventes réelles', valeur: nombre(r['ventes_reelles'] as num?)),
            Tuile(titre: 'Coefficient', valeur: '× ${coefficient.toStringAsFixed(2).replaceAll('.', ',')}'),
          ]),
          Text(explication, style: const TextStyle(color: Couleurs.encreDouce, height: 1.5)),
          const SizedBox(height: 6),
          TextButton(
            onPressed: _voirBonDeCommande,
            style: TextButton.styleFrom(
              foregroundColor: Couleurs.vertMoyen,
              padding: EdgeInsets.zero,
              textStyle: const TextStyle(fontFamily: police, fontWeight: FontWeight.w700),
            ),
            child: const Text('Voir tout le bon de commande du magasin'),
          ),
        ]),
      ),
      Carte(
        titre: 'Historique du rayon',
        sousTitre: '26 dernières semaines. Touchez le graphique pour le détail.',
        enfant: CourbesVentes(points: _historique, series: seriesRayon, semaineChoisie: etat.semaine),
      ),
    ];
  }
}
