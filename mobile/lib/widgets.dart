import 'package:material_ui/material_ui.dart';

import 'etat.dart';
import 'libelles.dart';
import 'theme.dart';

// =================================================================== structure des pages

/// Logo de l'enseigne (etiquette jaune sur fond vert), dessine comme l'icone du site.
class Logo extends StatelessWidget {
  const Logo({super.key, this.taille = 34});
  final double taille;

  @override
  Widget build(BuildContext context) =>
      CustomPaint(size: Size.square(taille), painter: _PeintreLogo());
}

class _PeintreLogo extends CustomPainter {
  @override
  void paint(Canvas canvas, Size size) {
    final e = size.width / 32;
    canvas.drawRRect(RRect.fromRectAndRadius(Offset.zero & size, Radius.circular(9 * e)), Paint()..color = Couleurs.vert);
    final etiquette = Path()
      ..moveTo(6 * e, 11 * e)
      ..lineTo(20 * e, 11 * e)
      ..lineTo(26 * e, 16 * e)
      ..lineTo(20 * e, 21 * e)
      ..lineTo(6 * e, 21 * e)
      ..close();
    canvas.drawPath(etiquette, Paint()..color = Couleurs.jaune);
    canvas.drawCircle(Offset(19.5 * e, 16 * e), 1.8 * e, Paint()..color = Couleurs.vert);
  }

  @override
  bool shouldRepaint(covariant CustomPainter ancien) => false;
}

/// Page d'un onglet : marque en haut, titre et sous-titre comme l'en-tete du site, contenu defilant.
class PageOnglet extends StatelessWidget {
  const PageOnglet({super.key, required this.titre, required this.sousTitre, required this.enfants, this.actualiser});
  final String titre;
  final String sousTitre;
  final List<Widget> enfants;
  final Future<void> Function()? actualiser;

  @override
  Widget build(BuildContext context) {
    final liste = ListView(
      physics: const AlwaysScrollableScrollPhysics(),
      padding: const EdgeInsets.fromLTRB(16, 10, 16, 110), // place pour la bulle de l'assistant
      children: [
        const Row(children: [
          Logo(taille: 30),
          SizedBox(width: 10),
          Text('Commande de la semaine', style: TextStyle(fontWeight: FontWeight.w800, fontSize: 14.5)),
        ]),
        const SizedBox(height: 18),
        Text(titre, style: const TextStyle(fontSize: 26, fontWeight: FontWeight.w800, letterSpacing: -0.6, height: 1.15)),
        const SizedBox(height: 4),
        Text(sousTitre, style: const TextStyle(color: Couleurs.encreDouce, fontSize: 14)),
        const SizedBox(height: 18),
        ...enfants,
      ],
    );
    return Scaffold(
      body: SafeArea(
        bottom: false,
        child: actualiser == null
            ? liste
            : RefreshIndicator(color: Couleurs.vertMoyen, onRefresh: actualiser!, child: liste),
      ),
    );
  }
}

/// Carte blanche du site : coins arrondis, fin trait, ombre douce ; titre et lien facultatifs.
class Carte extends StatelessWidget {
  const Carte({
    super.key,
    required this.enfant,
    this.titre,
    this.sousTitre,
    this.lien,
    this.surLien,
    this.marge = const EdgeInsets.all(16),
    this.couleur = Couleurs.carte,
  });
  final Widget enfant;
  final String? titre;
  final String? sousTitre;
  final String? lien;
  final VoidCallback? surLien;
  final EdgeInsets marge;
  final Color couleur;

  @override
  Widget build(BuildContext context) {
    return Container(
      width: double.infinity,
      margin: const EdgeInsets.only(bottom: 14),
      decoration: BoxDecoration(
        color: couleur,
        borderRadius: BorderRadius.circular(18),
        border: Border.all(color: Couleurs.trait),
        boxShadow: ombreCarte,
      ),
      padding: marge,
      child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        if (titre != null) ...[
          Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
            Expanded(
              child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                Text(titre!, style: const TextStyle(fontSize: 16.5, fontWeight: FontWeight.w800, letterSpacing: -0.2)),
                if (sousTitre != null) ...[
                  const SizedBox(height: 2),
                  Text(sousTitre!, style: const TextStyle(fontSize: 12.5, color: Couleurs.encreDouce)),
                ],
              ]),
            ),
            if (lien != null)
              TextButton(
                onPressed: surLien,
                style: TextButton.styleFrom(
                  foregroundColor: Couleurs.vertMoyen,
                  padding: const EdgeInsets.symmetric(horizontal: 8),
                  minimumSize: const Size(0, 32),
                  textStyle: const TextStyle(fontFamily: police, fontWeight: FontWeight.w700, fontSize: 13),
                ),
                child: Text(lien!),
              ),
          ]),
          const SizedBox(height: 14),
        ],
        enfant,
      ]),
    );
  }
}

/// Choix du magasin et de la semaine, partages par tous les ecrans (comme les filtres du site).
class Filtres extends StatelessWidget {
  const Filtres({super.key, required this.etat});
  final EtatApp etat;

  @override
  Widget build(BuildContext context) {
    return Carte(
      marge: const EdgeInsets.all(12),
      enfant: Column(children: [
        DropdownButtonFormField<int>(
          key: ValueKey('magasin-${etat.magasin}'),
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
          key: ValueKey('semaine-${etat.semaine}'),
          initialValue: etat.semaine,
          isExpanded: true,
          decoration: const InputDecoration(labelText: 'Semaine', prefixIcon: Icon(Icons.calendar_today_outlined, size: 18)),
          items: [
            for (final s in etat.semaines) DropdownMenuItem(value: s, child: Text('Semaine du ${dateLisible(s)}')),
          ],
          onChanged: (v) => etat.choisir(semaine: v),
        ),
      ]),
    );
  }
}

// =================================================================== composants du tableau de bord

enum Teinte { vert, bleu, jaune, rouge }

extension on Teinte {
  Color get fond => switch (this) {
        Teinte.vert => Couleurs.vertPale,
        Teinte.bleu => Couleurs.bleuPale,
        Teinte.jaune => Couleurs.jaunePale,
        Teinte.rouge => Couleurs.rougePale,
      };
  Color get encre => switch (this) {
        Teinte.vert => Couleurs.vertMoyen,
        Teinte.bleu => Couleurs.bleu,
        Teinte.jaune => Couleurs.jauneFonce,
        Teinte.rouge => Couleurs.rouge,
      };
}

class PastilleIcone extends StatelessWidget {
  const PastilleIcone({super.key, required this.icone, this.teinte = Teinte.vert, this.taille = 38});
  final IconData icone;
  final Teinte teinte;
  final double taille;

  @override
  Widget build(BuildContext context) => Container(
        width: taille,
        height: taille,
        decoration: BoxDecoration(color: teinte.fond, borderRadius: BorderRadius.circular(12)),
        child: Icon(icone, size: taille * .5, color: teinte.encre),
      );
}

/// Indicateur chiffre (comme .indicateur du site) : pastille, nom, valeur, phrase d'explication.
class Indicateur extends StatelessWidget {
  const Indicateur({
    super.key,
    required this.icone,
    required this.teinte,
    required this.titre,
    required this.valeur,
    this.sur,
    this.tendance,
    this.pied,
  });
  final IconData icone;
  final Teinte teinte;
  final String titre;
  final String valeur;
  final String? sur;
  final String? tendance;
  final String? pied;

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.all(14),
      decoration: BoxDecoration(
        color: Couleurs.carte,
        borderRadius: BorderRadius.circular(18),
        border: Border.all(color: Couleurs.trait),
        boxShadow: ombreCarte,
      ),
      child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        PastilleIcone(icone: icone, teinte: teinte, taille: 34),
        const SizedBox(height: 10),
        Text(titre, style: const TextStyle(fontSize: 12.5, fontWeight: FontWeight.w700, color: Couleurs.encreDouce)),
        const SizedBox(height: 2),
        Text.rich(TextSpan(children: [
          TextSpan(text: valeur, style: const TextStyle(fontSize: 23, fontWeight: FontWeight.w800, letterSpacing: -0.6)),
          if (sur != null)
            TextSpan(text: sur, style: const TextStyle(fontSize: 14, fontWeight: FontWeight.w600, color: Couleurs.encrePale)),
        ])),
        if (pied != null) ...[
          const SizedBox(height: 4),
          Text.rich(
            TextSpan(children: [
              if (tendance != null)
                TextSpan(text: '$tendance ', style: const TextStyle(fontWeight: FontWeight.w800, color: Couleurs.vertMoyen)),
              TextSpan(text: pied),
            ]),
            style: const TextStyle(fontSize: 11.5, color: Couleurs.encreDouce, height: 1.4),
          ),
        ],
      ]),
    );
  }
}

/// Deux colonnes de meme hauteur sur telephone.
class GrilleDeux extends StatelessWidget {
  const GrilleDeux({super.key, required this.enfants});
  final List<Widget> enfants;

  @override
  Widget build(BuildContext context) {
    final lignes = <Widget>[];
    for (var i = 0; i < enfants.length; i += 2) {
      lignes.add(IntrinsicHeight(
        child: Row(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
          Expanded(child: enfants[i]),
          const SizedBox(width: 12),
          Expanded(child: i + 1 < enfants.length ? enfants[i + 1] : const SizedBox()),
        ]),
      ));
      lignes.add(const SizedBox(height: 12));
    }
    return Column(children: lignes);
  }
}

/// Bouton de la banniere verte : blanc plein ou transparent borde.
class BoutonBanniere extends StatelessWidget {
  const BoutonBanniere({super.key, required this.libelle, required this.icone, required this.surAppui, this.plein = true});
  final String libelle;
  final IconData icone;
  final VoidCallback surAppui;
  final bool plein;

  @override
  Widget build(BuildContext context) {
    return TextButton.icon(
      onPressed: surAppui,
      icon: Icon(icone, size: 18),
      label: Text(libelle),
      style: TextButton.styleFrom(
        foregroundColor: plein ? Couleurs.vert : Colors.white,
        backgroundColor: plein ? Colors.white : Colors.white.withValues(alpha: .12),
        side: plein ? null : BorderSide(color: Colors.white.withValues(alpha: .3)),
        padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 12),
        shape: const RoundedRectangleBorder(borderRadius: BorderRadius.all(Radius.circular(12))),
        textStyle: const TextStyle(fontFamily: police, fontWeight: FontWeight.w700, fontSize: 13.5),
      ),
    );
  }
}

/// Banniere verte du site : contexte, grand titre, phrase, encart et actions.
class Banniere extends StatelessWidget {
  const Banniere({super.key, required this.contexte, required this.titre, this.phrase, this.encart, this.actions = const []});
  final String contexte;
  final String titre;
  final String? phrase;
  final Widget? encart;
  final List<Widget> actions;

  @override
  Widget build(BuildContext context) {
    return Container(
      width: double.infinity,
      margin: const EdgeInsets.only(bottom: 14),
      clipBehavior: Clip.antiAlias,
      decoration: BoxDecoration(
        gradient: degradeVert,
        borderRadius: BorderRadius.circular(22),
        boxShadow: const [BoxShadow(color: Color(0x3314513A), blurRadius: 24, offset: Offset(0, 10))],
      ),
      child: Stack(children: [
        // anneau decoratif, comme .banniere::after
        Positioned(
          right: -70,
          bottom: -90,
          child: Container(
            width: 220,
            height: 220,
            decoration: BoxDecoration(
              shape: BoxShape.circle,
              border: Border.all(color: Colors.white.withValues(alpha: .06), width: 36),
            ),
          ),
        ),
        Positioned(
          right: -40,
          top: -60,
          child: Container(
            width: 160,
            height: 160,
            decoration: BoxDecoration(
              shape: BoxShape.circle,
              gradient: RadialGradient(colors: [Couleurs.vertVif.withValues(alpha: .45), Colors.transparent]),
            ),
          ),
        ),
        Padding(
          padding: const EdgeInsets.all(20),
          child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
            Text(contexte,
                style: const TextStyle(color: Couleurs.texteSurVert, fontSize: 13, fontWeight: FontWeight.w600)),
            const SizedBox(height: 8),
            Text(titre,
                style: const TextStyle(
                    color: Colors.white, fontSize: 30, fontWeight: FontWeight.w800, height: 1.08, letterSpacing: -0.9)),
            if (phrase != null) ...[
              const SizedBox(height: 10),
              Text(phrase!, style: const TextStyle(color: Couleurs.texteSurVertClair, fontSize: 13.5, height: 1.5)),
            ],
            if (encart != null) ...[const SizedBox(height: 16), encart!],
            if (actions.isNotEmpty) ...[
              const SizedBox(height: 16),
              Wrap(spacing: 8, runSpacing: 8, children: actions),
            ],
          ]),
        ),
      ]),
    );
  }
}

/// Encart translucide dans la banniere (comme .banniere-carte du site).
class EncartBanniere extends StatelessWidget {
  const EncartBanniere({super.key, required this.nom, required this.valeur, required this.unite, this.pied});
  final String nom;
  final String valeur;
  final String unite;
  final String? pied;

  @override
  Widget build(BuildContext context) {
    return Container(
      width: double.infinity,
      padding: const EdgeInsets.all(14),
      decoration: BoxDecoration(
        color: Colors.white.withValues(alpha: .1),
        borderRadius: BorderRadius.circular(16),
        border: Border.all(color: Colors.white.withValues(alpha: .18)),
      ),
      child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        Text(nom, style: const TextStyle(color: Couleurs.texteSurVert, fontSize: 12.5, fontWeight: FontWeight.w600)),
        const SizedBox(height: 2),
        Text.rich(TextSpan(children: [
          TextSpan(
              text: valeur,
              style: const TextStyle(color: Colors.white, fontSize: 26, fontWeight: FontWeight.w800, letterSpacing: -0.7)),
          TextSpan(
              text: ' $unite',
              style: const TextStyle(color: Couleurs.texteSurVert, fontSize: 14, fontWeight: FontWeight.w600)),
        ])),
        if (pied != null) ...[
          const SizedBox(height: 4),
          Text(pied!, style: const TextStyle(color: Couleurs.texteSurVert, fontSize: 12, height: 1.4)),
        ],
      ]),
    );
  }
}

/// Anneau de repartition frais / epicerie (comme .anneau du site).
class Anneau extends StatelessWidget {
  const Anneau({super.key, required this.part, required this.libelle, this.taille = 150});
  final double part; // 0 a 100
  final String libelle;
  final double taille;

  @override
  Widget build(BuildContext context) {
    return SizedBox.square(
      dimension: taille,
      child: Stack(alignment: Alignment.center, children: [
        SizedBox.square(
          dimension: taille,
          child: CircularProgressIndicator(
            value: part / 100,
            strokeWidth: taille * .13,
            color: Couleurs.vertMoyen,
            backgroundColor: Couleurs.bleu,
            strokeCap: StrokeCap.butt,
          ),
        ),
        Column(mainAxisSize: MainAxisSize.min, children: [
          Text('${part.round()} %', style: const TextStyle(fontSize: 26, fontWeight: FontWeight.w800, letterSpacing: -0.7)),
          Text(libelle, style: const TextStyle(fontSize: 12, color: Couleurs.encreDouce, fontWeight: FontWeight.w600)),
        ]),
      ]),
    );
  }
}

/// Petite barre de proportion (verte pour le frais, bleue pour l'epicerie).
class MiniBarre extends StatelessWidget {
  const MiniBarre({super.key, required this.part, required this.frais});
  final double part; // 0 a 100
  final bool frais;

  @override
  Widget build(BuildContext context) {
    return ClipRRect(
      borderRadius: BorderRadius.circular(99),
      child: Container(
        height: 7,
        color: Couleurs.piste,
        alignment: Alignment.centerLeft,
        child: FractionallySizedBox(
          widthFactor: (part / 100).clamp(0.02, 1.0),
          child: Container(
            decoration: BoxDecoration(
              borderRadius: BorderRadius.circular(99),
              gradient: LinearGradient(
                colors: frais ? const [Couleurs.vertVif, Couleurs.vertMoyen] : const [Color(0xFF5B8FD1), Couleurs.bleu],
              ),
            ),
          ),
        ),
      ),
    );
  }
}

// =================================================================== petits elements

/// Etiquette jaune en forme d'etiquette de prix, comme en rayon.
class EtiquettePromo extends StatelessWidget {
  const EtiquettePromo({super.key});

  @override
  Widget build(BuildContext context) {
    return Container(
      margin: const EdgeInsets.only(left: 8),
      padding: const EdgeInsets.symmetric(horizontal: 7, vertical: 3),
      decoration: BoxDecoration(color: Couleurs.jaune, borderRadius: BorderRadius.circular(5)),
      child: const Text('Promo', style: TextStyle(fontSize: 11, fontWeight: FontWeight.w800, color: Color(0xFF5A4300))),
    );
  }
}

/// Pastille grise (« 5 j. d'ouverture »).
class Pastille extends StatelessWidget {
  const Pastille(this.texte, {super.key});
  final String texte;

  @override
  Widget build(BuildContext context) => Container(
        margin: const EdgeInsets.only(left: 6),
        padding: const EdgeInsets.symmetric(horizontal: 7, vertical: 2),
        decoration: BoxDecoration(color: Couleurs.fond, borderRadius: BorderRadius.circular(99)),
        child: Text(texte, style: const TextStyle(fontSize: 11, fontWeight: FontWeight.w600, color: Couleurs.encreDouce)),
      );
}

class Puce extends StatelessWidget {
  const Puce(this.couleur, {super.key});
  final Color couleur;

  @override
  Widget build(BuildContext context) =>
      Container(width: 10, height: 10, decoration: BoxDecoration(color: couleur, shape: BoxShape.circle));
}

/// Petite tuile chiffree (ventes prevues, marge, ventes reelles, coefficient).
class Tuile extends StatelessWidget {
  const Tuile({super.key, required this.titre, required this.valeur});
  final String titre;
  final String valeur;

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.all(12),
      decoration: BoxDecoration(color: Couleurs.fond, borderRadius: BorderRadius.circular(12)),
      child: Column(crossAxisAlignment: CrossAxisAlignment.start, mainAxisAlignment: MainAxisAlignment.center, children: [
        Text(titre, style: const TextStyle(fontSize: 12, color: Couleurs.encreDouce, fontWeight: FontWeight.w600)),
        const SizedBox(height: 4),
        Text(valeur, style: const TextStyle(fontSize: 20, fontWeight: FontWeight.w800, letterSpacing: -0.4)),
      ]),
    );
  }
}

/// Bandeau affiche quand les donnees viennent de la copie gardee sur le telephone.
class BandeauHorsLigne extends StatelessWidget {
  const BandeauHorsLigne({super.key, this.date});
  final DateTime? date;

  @override
  Widget build(BuildContext context) {
    final quand = date == null
        ? ''
        : ', du ${dateLisible(date!.toIso8601String())} à ${date!.hour.toString().padLeft(2, '0')}:${date!.minute.toString().padLeft(2, '0')}';
    return Container(
      margin: const EdgeInsets.only(bottom: 14),
      padding: const EdgeInsets.all(12),
      decoration: BoxDecoration(color: Couleurs.ambrePale, borderRadius: BorderRadius.circular(12)),
      child: Row(children: [
        const Icon(Icons.cloud_off_rounded, color: Color(0xFF94600B)),
        const SizedBox(width: 10),
        Expanded(child: Text('Mode hors ligne : dernière version enregistrée$quand.', style: const TextStyle(fontSize: 13))),
      ]),
    );
  }
}

/// Carte d'erreur avec un bouton pour reessayer.
class CarteErreur extends StatelessWidget {
  const CarteErreur({super.key, required this.message, required this.reessayer, this.titre = 'Les prévisions ne sont pas disponibles'});
  final String message;
  final String titre;
  final VoidCallback reessayer;

  @override
  Widget build(BuildContext context) {
    return Carte(
      couleur: Couleurs.rougePale,
      enfant: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        Text(titre, style: const TextStyle(fontWeight: FontWeight.w800, color: Couleurs.rouge, fontSize: 16)),
        const SizedBox(height: 6),
        Text(message),
        const SizedBox(height: 12),
        OutlinedButton.icon(onPressed: reessayer, icon: const Icon(Icons.refresh_rounded), label: const Text('Réessayer')),
      ]),
    );
  }
}

class Chargement extends StatelessWidget {
  const Chargement({super.key});

  @override
  Widget build(BuildContext context) => const Padding(
        padding: EdgeInsets.all(40),
        child: Center(child: CircularProgressIndicator(color: Couleurs.vertMoyen)),
      );
}

/// Message d'attente quand rien n'est encore affiche (comme .vide-carte du site).
class Vide extends StatelessWidget {
  const Vide({super.key, required this.icone, required this.titre, required this.texte, this.action});
  final IconData icone;
  final String titre;
  final String texte;
  final Widget? action;

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 12),
      child: Column(children: [
        PastilleIcone(icone: icone, taille: 48),
        const SizedBox(height: 12),
        Text(titre, textAlign: TextAlign.center, style: const TextStyle(fontWeight: FontWeight.w800, fontSize: 15.5)),
        const SizedBox(height: 4),
        Text(texte, textAlign: TextAlign.center, style: const TextStyle(color: Couleurs.encreDouce, fontSize: 13.5)),
        if (action != null) ...[const SizedBox(height: 14), action!],
      ]),
    );
  }
}
