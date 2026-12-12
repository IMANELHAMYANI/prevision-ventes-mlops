import 'package:material_ui/material_ui.dart';

import '../etat.dart';
import '../graphique.dart';
import '../libelles.dart';
import '../service.dart';
import '../theme.dart';
import '../widgets.dart';
import 'prevision.dart';

/// Tableau de bord : vue d'ensemble de la commande de la semaine (page d'accueil du site).
class EcranTableau extends StatefulWidget {
  const EcranTableau({super.key, required this.etat});
  final EtatApp etat;

  @override
  State<EcranTableau> createState() => _EcranTableauState();
}

class _EcranTableauState extends State<EcranTableau> {
  EtatApp get etat => widget.etat;

  String? _charge; // magasin et semaine deja affiches
  int _versionJournal = -1;
  Reponse? _reponse;
  List<Map<String, dynamic>> _historique = [];
  List<Map<String, dynamic>> _recentes = [];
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
        if (mounted) setState(() => _recentes = j.take(5).toList());
      });
    }
    final cle = '${etat.magasin}|${etat.semaine}';
    if (etat.magasin != null && etat.semaine != null && cle != _charge) {
      _charge = cle;
      _charger();
    } else if (mounted) {
      setState(() {});
    }
  }

  Future<void> _charger() async {
    setState(() {
      _chargement = true;
      _erreur = null;
    });
    try {
      final r = await etat.service.magasin(etat.magasin!, etat.semaine!);
      List<Map<String, dynamic>> hist = [];
      try {
        hist = List<Map<String, dynamic>>.from((await etat.service.historiqueMagasin(etat.magasin!)).donnees as List);
      } on ErreurService {
        hist = []; // le graphique est facultatif : la commande reste affichee
      }
      if (!mounted) return;
      setState(() {
        _reponse = r;
        _historique = hist;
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

  Future<void> _actualiser() async {
    if (etat.referentiel == null) return etat.demarrer();
    await _charger();
  }

  void _ouvrirRayon(String rayon) {
    Navigator.of(context).push(MaterialPageRoute(
      builder: (_) => EcranPrevision(etat: etat, rayon: rayon, lancer: true),
    ));
  }

  @override
  Widget build(BuildContext context) {
    return PageOnglet(
      titre: 'Tableau de bord',
      sousTitre: "Vue d'ensemble de la commande de la semaine",
      actualiser: _actualiser,
      enfants: [
        if (etat.erreur != null) CarteErreur(message: etat.erreur!, reessayer: etat.demarrer),
        if (etat.referentiel != null) Filtres(etat: etat),
        if (_chargement || etat.chargement) const Chargement(),
        if (!_chargement && _erreur != null) CarteErreur(message: _erreur!, reessayer: _charger),
        if (!_chargement && _erreur == null && _reponse != null) ..._contenu(),
      ],
    );
  }

  List<Widget> _contenu() {
    final d = _reponse!.donnees as Map<String, dynamic>;
    final lignes = List<Map<String, dynamic>>.from(d['lignes'] as List);
    final total = (d['total_commande'] as num).toDouble();
    final totalPrevision = lignes.fold<double>(0, (s, l) => s + (l['prevision'] as num));
    final frais = lignes.where((l) => l['perissable'] == true).fold<double>(0, (s, l) => s + (l['commande_conseillee'] as num));
    final epicerie = total - frais;
    final partFrais = total > 0 ? (100 * frais / total).round() : 0;
    final marge = total - totalPrevision;
    final margePct = totalPrevision > 0 ? 100 * marge / totalPrevision : 0.0;
    final promos = lignes.where((l) => (l['promo_prevue'] as num) > 0).toList();
    final haut = lignes.isEmpty ? 1.0 : (lignes.first['commande_conseillee'] as num).toDouble();

    return [
      if (_reponse!.horsLigne) BandeauHorsLigne(date: _reponse!.dateCopie),
      Banniere(
        contexte: 'Semaine du ${dateLisible(etat.semaine!)}, ${etat.libelleMagasin(etat.magasin)}',
        titre: '${nombre(total)} unités à commander',
        phrase: 'Réparties sur ${lignes.length} rayons, dont ${nombre(frais)} en produits frais. La quantité tient compte '
            'des promotions, des jours fériés et des fermetures prévus.',
        encart: EncartBanniere(
          nom: 'Ventes prévues cette semaine',
          valeur: nombre(totalPrevision),
          unite: 'unités',
          pied: 'La commande ajoute une marge de sécurité de ${nombre(marge)} unités sur les rayons où un surplus se garde.',
        ),
        actions: [
          BoutonBanniere(
              libelle: 'Voir le bon de commande', icone: Icons.receipt_long_rounded, surAppui: () => etat.allerA?.call(1)),
          BoutonBanniere(
              libelle: 'Lancer une prévision',
              icone: Icons.trending_up_rounded,
              plein: false,
              surAppui: () => etat.allerA?.call(2)),
        ],
      ),
      GrilleDeux(enfants: [
        Indicateur(
          icone: Icons.shield_outlined,
          teinte: Teinte.vert,
          titre: 'Marge de sécurité',
          valeur: '+${nombre(marge)}',
          tendance: '+${margePct.toStringAsFixed(1).replaceAll('.', ',')} %',
          pied: "d'unités au-dessus des ventes prévues, pour éviter les ruptures",
        ),
        Indicateur(
          icone: Icons.eco_outlined,
          teinte: Teinte.vert,
          titre: 'Produits frais',
          valeur: nombre(frais),
          pied: '$partFrais % de la commande, commandés au plus juste',
        ),
        Indicateur(
          icone: Icons.inventory_2_outlined,
          teinte: Teinte.bleu,
          titre: 'Épicerie et bazar',
          valeur: nombre(epicerie),
          pied: '${100 - partFrais} % de la commande, avec une marge de sécurité',
        ),
        Indicateur(
          icone: Icons.sell_outlined,
          teinte: Teinte.jaune,
          titre: 'Rayons en promotion',
          valeur: '${promos.length}',
          sur: ' / ${lignes.length}',
          pied: 'Pris en compte dans les quantités',
        ),
      ]),
      Carte(
        titre: 'Ventes et commandes du magasin',
        sousTitre: '26 dernières semaines, tous rayons. Touchez le graphique pour le détail.',
        enfant: CourbesVentes(points: _historique, series: seriesMagasin, semaineChoisie: etat.semaine),
      ),
      Carte(
        titre: 'Répartition',
        sousTitre: 'De la commande de la semaine',
        enfant: Column(children: [
          Center(child: Anneau(part: partFrais.toDouble(), libelle: 'de frais')),
          const SizedBox(height: 16),
          _ligneRepartition(Couleurs.vertMoyen, 'Frais', frais),
          const Divider(height: 18, color: Couleurs.trait),
          _ligneRepartition(Couleurs.bleu, 'Épicerie et bazar', epicerie),
        ]),
      ),
      Carte(
        titre: 'Plus gros rayons',
        sousTitre: 'Quantités à commander',
        lien: 'Tout voir',
        surLien: () => etat.allerA?.call(1),
        enfant: Column(children: [
          for (final l in lignes.take(6))
            InkWell(
              borderRadius: BorderRadius.circular(10),
              onTap: () => _ouvrirRayon(l['family'] as String),
              child: Padding(
                padding: const EdgeInsets.symmetric(vertical: 8),
                child: Column(children: [
                  Row(children: [
                    Expanded(
                        child: Text(nomRayon(l['family'] as String), style: const TextStyle(fontWeight: FontWeight.w600))),
                    Text(nombre(l['commande_conseillee'] as num), style: const TextStyle(fontWeight: FontWeight.w800)),
                  ]),
                  const SizedBox(height: 6),
                  MiniBarre(
                      part: 100 * (l['commande_conseillee'] as num) / (haut == 0 ? 1 : haut),
                      frais: l['perissable'] == true),
                ]),
              ),
            ),
        ]),
      ),
      Carte(
        titre: 'Promotions de la semaine',
        sousTitre: 'Articles en promotion par jour',
        enfant: promos.isEmpty
            ? const Text('Aucune promotion prévue cette semaine.', style: TextStyle(color: Couleurs.encreDouce))
            : Column(children: [
                for (final l in promos.take(6))
                  _ligneListe(
                    debut: const Padding(padding: EdgeInsets.only(right: 10), child: _Promo()),
                    titre: nomRayon(l['family'] as String),
                    droite: (l['promo_prevue'] as num).toStringAsFixed(1).replaceAll('.', ','),
                    surAppui: () => _ouvrirRayon(l['family'] as String),
                  ),
              ]),
      ),
      Carte(
        titre: 'Dernières prévisions',
        sousTitre: "Lancées depuis l'application",
        lien: 'Historique',
        surLien: () => etat.allerA?.call(3),
        enfant: _recentes.isEmpty
            ? Vide(
                icone: Icons.trending_up_rounded,
                titre: 'Aucune prévision lancée pour l\'instant',
                texte: 'Lancez une prévision pour un rayon : elle apparaîtra ici.',
                action: FilledButton.icon(
                  onPressed: () => etat.allerA?.call(2),
                  icon: const Icon(Icons.trending_up_rounded),
                  label: const Text('Lancer une prévision'),
                ),
              )
            : Column(children: [
                for (final c in _recentes)
                  _ligneListe(
                    debut: const Padding(
                      padding: EdgeInsets.only(right: 10),
                      child: PastilleIcone(icone: Icons.trending_up_rounded, taille: 34),
                    ),
                    titre: nomRayon(c['rayon'] as String),
                    sousTitre: 'Magasin ${c['magasin']}',
                    droite: nombre(c['commande'] as num?),
                  ),
              ]),
      ),
    ];
  }

  Widget _ligneRepartition(Color couleur, String nom, double valeur) => Row(children: [
        Puce(couleur),
        const SizedBox(width: 10),
        Expanded(child: Text(nom, style: const TextStyle(fontWeight: FontWeight.w600))),
        Text(nombre(valeur), style: const TextStyle(fontWeight: FontWeight.w800, fontSize: 15)),
      ]);

  Widget _ligneListe({required Widget debut, required String titre, String? sousTitre, required String droite, VoidCallback? surAppui}) {
    return InkWell(
      borderRadius: BorderRadius.circular(10),
      onTap: surAppui,
      child: Padding(
        padding: const EdgeInsets.symmetric(vertical: 8),
        child: Row(children: [
          debut,
          Expanded(
            child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
              Text(titre, style: const TextStyle(fontWeight: FontWeight.w600)),
              if (sousTitre != null) Text(sousTitre, style: const TextStyle(fontSize: 12, color: Couleurs.encreDouce)),
            ]),
          ),
          Text(droite, style: const TextStyle(fontWeight: FontWeight.w800)),
        ]),
      ),
    );
  }
}

class _Promo extends StatelessWidget {
  const _Promo();

  @override
  Widget build(BuildContext context) => Container(
        padding: const EdgeInsets.symmetric(horizontal: 7, vertical: 3),
        decoration: BoxDecoration(color: Couleurs.jaune, borderRadius: BorderRadius.circular(5)),
        child: const Text('Promo', style: TextStyle(fontSize: 11, fontWeight: FontWeight.w800, color: Color(0xFF5A4300))),
      );
}
