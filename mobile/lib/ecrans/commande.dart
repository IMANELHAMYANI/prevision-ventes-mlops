import 'package:material_ui/material_ui.dart';

import '../etat.dart';
import '../libelles.dart';
import '../service.dart';
import '../theme.dart';
import '../widgets.dart';
import 'prevision.dart';

/// Bon de commande : quantites conseillees pour chaque rayon du magasin (page Bon de commande du site).
class EcranCommande extends StatefulWidget {
  const EcranCommande({super.key, required this.etat});
  final EtatApp etat;

  @override
  State<EcranCommande> createState() => _EcranCommandeState();
}

class _EcranCommandeState extends State<EcranCommande> {
  EtatApp get etat => widget.etat;

  String? _charge;
  Reponse? _reponse;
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
    final cle = '${etat.magasin}|${etat.semaine}';
    if (etat.magasin != null && etat.semaine != null && cle != _charge) {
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
      final r = await etat.service.magasin(etat.magasin!, etat.semaine!);
      if (!mounted) return;
      setState(() {
        _reponse = r;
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
    return PageOnglet(
      titre: 'Bon de commande',
      sousTitre: 'Quantités conseillées pour chaque rayon du magasin',
      actualiser: () => etat.referentiel == null ? etat.demarrer() : _charger(),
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
    final frais = lignes.where((l) => l['perissable'] == true).toList();
    final epicerie = lignes.where((l) => l['perissable'] != true).toList();
    double somme(List<Map<String, dynamic>> ls) => ls.fold<double>(0, (s, l) => s + (l['commande_conseillee'] as num));
    final haut = lignes.isEmpty ? 1.0 : (lignes.first['commande_conseillee'] as num).toDouble();
    final nbPromos = lignes.where((l) => (l['promo_prevue'] as num) > 0).length;

    return [
      if (_reponse!.horsLigne) BandeauHorsLigne(date: _reponse!.dateCopie),
      Banniere(
        contexte: '${etat.libelleMagasin(etat.magasin)}, semaine du ${dateLisible(etat.semaine!)}',
        titre: 'Commandez ${nombre(d['total_commande'] as num)} unités',
        phrase: 'Frais : ${nombre(somme(frais))} unités. Épicerie et bazar : ${nombre(somme(epicerie))} unités.'
            '${nbPromos > 0 ? ' $nbPromos rayons en promotion.' : ''}',
      ),
      _groupe('Frais', 'Commandé au plus juste : un invendu est jeté.', Couleurs.vertMoyen, frais, haut),
      _groupe('Épicerie et bazar', "Commandé avec une marge : une rupture coûte plus cher qu'un surplus.", Couleurs.bleu,
          epicerie, haut),
      const Padding(
        padding: EdgeInsets.symmetric(horizontal: 4),
        child: Text(
          'La marge de sécurité est la différence entre la quantité commandée et les ventes prévues : positive quand '
          'un surplus se garde, nulle ou négative pour le frais. Touchez un rayon pour sa prévision détaillée.',
          style: TextStyle(fontSize: 12.5, color: Couleurs.encreDouce, height: 1.5),
        ),
      ),
    ];
  }

  Widget _groupe(String titre, String aide, Color couleur, List<Map<String, dynamic>> lignes, double haut) {
    return Carte(
      marge: const EdgeInsets.fromLTRB(16, 16, 16, 6),
      enfant: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        Row(children: [
          Puce(couleur),
          const SizedBox(width: 8),
          Text(titre, style: const TextStyle(fontSize: 17, fontWeight: FontWeight.w800)),
        ]),
        const SizedBox(height: 2),
        Text(aide, style: const TextStyle(fontSize: 12.5, color: Couleurs.encreDouce)),
        const SizedBox(height: 8),
        for (var i = 0; i < lignes.length; i++) ...[
          if (i > 0) const Divider(height: 1, color: Couleurs.trait),
          _ligne(lignes[i], haut),
        ],
      ]),
    );
  }

  Widget _ligne(Map<String, dynamic> l, double haut) {
    final commande = l['commande_conseillee'] as num;
    final marge = commande - (l['prevision'] as num);
    final jours = (l['jours_ouverts'] as num?) ?? 7;
    final texteMarge = marge >= 0.5 ? '+${nombre(marge)}' : (marge <= -0.5 ? '−${nombre(marge.abs())}' : '0');
    return InkWell(
      borderRadius: BorderRadius.circular(10),
      onTap: () => Navigator.of(context).push(MaterialPageRoute(
        builder: (_) => EcranPrevision(etat: etat, rayon: l['family'] as String, lancer: true),
      )),
      child: Padding(
        padding: const EdgeInsets.symmetric(vertical: 11),
        child: Row(children: [
          Expanded(
            child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
              Wrap(crossAxisAlignment: WrapCrossAlignment.center, children: [
                Text(nomRayon(l['family'] as String), style: const TextStyle(fontWeight: FontWeight.w700, fontSize: 14.5)),
                if ((l['promo_prevue'] as num) > 0) const EtiquettePromo(),
                if (jours < 7) Pastille("$jours j. d'ouverture"),
              ]),
              const SizedBox(height: 7),
              MiniBarre(part: 100 * commande / (haut == 0 ? 1 : haut), frais: l['perissable'] == true),
            ]),
          ),
          const SizedBox(width: 14),
          Column(crossAxisAlignment: CrossAxisAlignment.end, children: [
            Text(nombre(commande), style: const TextStyle(fontWeight: FontWeight.w800, fontSize: 16.5)),
            Text('prévu ${nombre(l['prevision'] as num)}', style: const TextStyle(fontSize: 12, color: Couleurs.encreDouce)),
            Text('marge $texteMarge',
                style: TextStyle(
                    fontSize: 12,
                    fontWeight: FontWeight.w700,
                    color: marge >= 0.5 ? Couleurs.vertMoyen : Couleurs.encreDouce)),
          ]),
          const SizedBox(width: 2),
          const Icon(Icons.chevron_right_rounded, color: Couleurs.encrePale),
        ]),
      ),
    );
  }
}
