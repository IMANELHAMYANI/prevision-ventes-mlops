import 'package:material_ui/material_ui.dart';

import '../etat.dart';
import '../graphique.dart';
import '../libelles.dart';
import '../service.dart';
import '../theme.dart';
import '../widgets.dart';
import 'prevision.dart';

/// Historique : ventes passees du magasin ou d'un rayon, et journal des previsions lancees depuis le telephone.
class EcranHistorique extends StatefulWidget {
  const EcranHistorique({super.key, required this.etat});
  final EtatApp etat;

  @override
  State<EcranHistorique> createState() => _EcranHistoriqueState();
}

const _tousRayons = '*';

class _EcranHistoriqueState extends State<EcranHistorique> {
  EtatApp get etat => widget.etat;

  String _rayon = _tousRayons;
  String? _charge;
  int _versionJournal = -1;
  List<Map<String, dynamic>> _points = [];
  List<Map<String, dynamic>> _journal = [];
  String _filtre = 'tout';
  String? _erreur;
  bool _chargement = false;

  @override
  void initState() {
    super.initState();
    etat.addListener(_surChangement);
    WidgetsBinding.instance.addPostFrameCallback((_) => _surChangement());
  }

  @override
  void dispose() {
    etat.removeListener(_surChangement);
    super.dispose();
  }

  void _surChangement() {
    if (!mounted) return;
    if (etat.versionJournal != _versionJournal) {
      _versionJournal = etat.versionJournal;
      Journal.lire().then((j) {
        if (mounted) setState(() => _journal = j);
      });
    }
    final cle = '${etat.magasin}|$_rayon';
    if (etat.magasin != null && cle != _charge) {
      _charge = cle;
      _charger();
    } else {
      setState(() {});
    }
  }

  Future<void> _charger() async {
    setState(() {
      _chargement = true;
      _erreur = null;
    });
    try {
      final r = _rayon == _tousRayons
          ? await etat.service.historiqueMagasin(etat.magasin!)
          : await etat.service.historiqueRayon(etat.magasin!, _rayon);
      if (!mounted) return;
      setState(() {
        _points = List<Map<String, dynamic>>.from(r.donnees as List);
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

  @override
  Widget build(BuildContext context) {
    final avecHypotheses = _journal.where((c) => c['type'] == 'scenario').length;
    final horsLigne = _journal.where((c) => c['hors_ligne'] == true).length;
    final visibles = _journal.where((c) => _filtre == 'tout' || c['type'] == _filtre).toList();

    return PageOnglet(
      titre: 'Historique',
      sousTitre: 'Ventes passées et prévisions lancées depuis ce téléphone',
      actualiser: () => etat.referentiel == null ? etat.demarrer() : _charger(),
      enfants: [
        if (etat.erreur != null) CarteErreur(message: etat.erreur!, reessayer: etat.demarrer),
        GrilleDeux(enfants: [
          Indicateur(
            icone: Icons.history_rounded,
            teinte: Teinte.vert,
            titre: 'Prévisions lancées',
            valeur: '${_journal.length}',
          ),
          Indicateur(
            icone: Icons.tune_rounded,
            teinte: Teinte.jaune,
            titre: 'Avec hypothèses',
            valeur: '$avecHypotheses',
            pied: horsLigne > 0 ? '$horsLigne servies hors ligne' : null,
          ),
        ]),
        Carte(
          titre: 'Ventes et prévisions',
          sousTitre: '${etat.libelleMagasin(etat.magasin)}, 26 dernières semaines',
          enfant: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
            if (etat.referentiel != null)
              DropdownButtonFormField<String>(
                initialValue: _rayon,
                isExpanded: true,
                decoration: const InputDecoration(labelText: 'Rayon', prefixIcon: Icon(Icons.category_outlined, size: 20)),
                items: [
                  const DropdownMenuItem(value: _tousRayons, child: Text('Tous les rayons')),
                  for (final c in [...etat.rayons]..sort((a, b) => nomRayon(a).compareTo(nomRayon(b))))
                    DropdownMenuItem(value: c, child: Text(nomRayon(c))),
                ],
                onChanged: (v) {
                  if (v == null) return;
                  _rayon = v;
                  _surChangement();
                },
              ),
            const SizedBox(height: 14),
            if (_chargement) const Chargement(),
            if (!_chargement && _erreur != null) Text(_erreur!, style: const TextStyle(color: Couleurs.rouge)),
            if (!_chargement && _erreur == null)
              CourbesVentes(
                points: _points,
                series: _rayon == _tousRayons ? seriesMagasin : seriesRayon,
                semaineChoisie: etat.semaine,
              ),
          ]),
        ),
        Carte(
          titre: 'Journal des prévisions',
          sousTitre: 'Les plus récentes en premier',
          enfant: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
            SingleChildScrollView(
              scrollDirection: Axis.horizontal,
              child: Row(children: [
                _onglet('tout', 'Tout'),
                _onglet('prevision', 'Prévisions'),
                _onglet('scenario', 'Avec hypothèses'),
              ]),
            ),
            const SizedBox(height: 8),
            if (visibles.isEmpty)
              Vide(
                icone: Icons.history_rounded,
                titre: 'Aucune prévision enregistrée',
                texte: 'Les prévisions que vous lancez depuis ce téléphone apparaîtront ici.',
                action: FilledButton.icon(
                  onPressed: () => etat.allerA?.call(2),
                  icon: const Icon(Icons.trending_up_rounded),
                  label: const Text('Lancer une prévision'),
                ),
              ),
            for (var i = 0; i < visibles.length; i++) ...[
              if (i > 0) const Divider(height: 1, color: Couleurs.trait),
              _ligne(visibles[i]),
            ],
          ]),
        ),
      ],
    );
  }

  Widget _onglet(String valeur, String libelle) {
    final choisi = _filtre == valeur;
    return Padding(
      padding: const EdgeInsets.only(right: 6),
      child: ChoiceChip(
        label: Text(libelle),
        selected: choisi,
        showCheckmark: false,
        onSelected: (_) => setState(() => _filtre = valeur),
        selectedColor: Couleurs.vertPale,
        backgroundColor: Colors.white,
        side: BorderSide(color: choisi ? Couleurs.vertMoyen : Couleurs.trait),
        labelStyle: TextStyle(
            fontFamily: police, fontWeight: FontWeight.w700, color: choisi ? Couleurs.vert : Couleurs.encreDouce),
        shape: const StadiumBorder(),
      ),
    );
  }

  String _hypothesesLisibles(Map<String, dynamic> h) => h.entries.map((e) {
        return switch (e.key) {
          'promo_moy' => 'promo ${e.value}',
          'n_jours_ouverts' => '${e.value} j. ouverts',
          _ => '${e.value} férié(s)',
        };
      }).join(', ');

  Widget _ligne(Map<String, dynamic> c) {
    final date = DateTime.tryParse(c['date'] as String? ?? '');
    final heure = date == null ? '' : ' à ${date.hour.toString().padLeft(2, '0')}:${date.minute.toString().padLeft(2, '0')}';
    final hypotheses = Map<String, dynamic>.from((c['hypotheses'] as Map?) ?? const {});
    return InkWell(
      borderRadius: BorderRadius.circular(10),
      onTap: () {
        etat.choisir(magasin: c['magasin'] as int, semaine: c['semaine'] as String);
        Navigator.of(context).push(MaterialPageRoute(
          builder: (_) => EcranPrevision(etat: etat, rayon: c['rayon'] as String, lancer: true),
        ));
      },
      child: Padding(
        padding: const EdgeInsets.symmetric(vertical: 10),
        child: Row(children: [
          PastilleIcone(
            icone: hypotheses.isEmpty ? Icons.trending_up_rounded : Icons.tune_rounded,
            teinte: hypotheses.isEmpty ? Teinte.vert : Teinte.jaune,
            taille: 36,
          ),
          const SizedBox(width: 12),
          Expanded(
            child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
              Text(nomRayon(c['rayon'] as String), style: const TextStyle(fontWeight: FontWeight.w700)),
              Text('Magasin ${c['magasin']}, semaine du ${dateLisible(c['semaine'] as String)}',
                  style: const TextStyle(fontSize: 12, color: Couleurs.encreDouce)),
              if (hypotheses.isNotEmpty)
                Text(_hypothesesLisibles(hypotheses),
                    style: const TextStyle(fontSize: 12, color: Couleurs.jauneFonce, fontWeight: FontWeight.w600)),
              if (date != null)
                Text('Lancée le ${dateLisible(date.toIso8601String())}$heure',
                    style: const TextStyle(fontSize: 11.5, color: Couleurs.encrePale)),
            ]),
          ),
          Column(crossAxisAlignment: CrossAxisAlignment.end, children: [
            Text(nombre(c['commande'] as num?), style: const TextStyle(fontWeight: FontWeight.w800, fontSize: 15.5)),
            const Text('à commander', style: TextStyle(fontSize: 11.5, color: Couleurs.encreDouce)),
          ]),
        ]),
      ),
    );
  }
}
