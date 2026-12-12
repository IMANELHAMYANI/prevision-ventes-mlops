import 'package:material_ui/material_ui.dart';

import '../assistant.dart';
import '../etat.dart';
import '../theme.dart';
import 'prevision.dart';

/// Un message de la discussion.
class Message {
  Message(this.texte, {this.deMoi = false, this.action, this.inconnue = false});
  final String texte;
  final bool deMoi;
  final ActionAssistant? action;
  final bool inconnue;
}

/// Messages gardes tant que l'application est ouverte (comme la fenetre du site, gardee pendant la session).
class Discussion extends ChangeNotifier {
  final messages = <Message>[
    Message('Bonjour ! Je peux vous donner une prévision (« prévision magasin 44 boissons ») ou expliquer comment '
        'les quantités sont calculées.'),
  ];
  bool enAttente = false;
  bool vue = false;

  void ajouter(Message m) {
    messages.add(m);
    notifyListeners();
  }

  void marquerVue() {
    vue = true;
    notifyListeners();
  }

  void attendre(bool oui) {
    enAttente = oui;
    notifyListeners();
  }
}

/// Bulle ronde en bas a droite ; un point jaune signale l'assistant tant qu'il n'a pas ete ouvert.
class BulleAssistant extends StatelessWidget {
  const BulleAssistant({super.key, required this.discussion, required this.ouvrir});
  final Discussion discussion;
  final VoidCallback ouvrir;

  @override
  Widget build(BuildContext context) {
    return ListenableBuilder(
      listenable: discussion,
      builder: (context, _) => Semantics(
        button: true,
        label: "Ouvrir l'assistant",
        child: GestureDetector(
          onTap: ouvrir,
          child: Container(
            width: 58,
            height: 58,
            decoration: const BoxDecoration(
              shape: BoxShape.circle,
              gradient: degradeAssistant,
              boxShadow: [BoxShadow(color: Color(0x7317704A), blurRadius: 22, offset: Offset(0, 8))],
            ),
            child: Stack(children: [
              const Center(child: Icon(Icons.chat_bubble_rounded, color: Colors.white, size: 26)),
              if (!discussion.vue)
                Positioned(
                  top: 5,
                  right: 5,
                  child: Container(
                    width: 13,
                    height: 13,
                    decoration: BoxDecoration(
                      color: Couleurs.jaune,
                      shape: BoxShape.circle,
                      border: Border.all(color: Colors.white, width: 2),
                    ),
                  ),
                ),
            ]),
          ),
        ),
      ),
    );
  }
}

/// Ouvre la fenetre de discussion par-dessus l'ecran courant.
Future<void> ouvrirDiscussion(BuildContext context, {required EtatApp etat, required Discussion discussion, required Future<Assistant> assistant}) {
  discussion.marquerVue();
  return showModalBottomSheet<void>(
    context: context,
    isScrollControlled: true,
    useSafeArea: true,
    backgroundColor: Colors.transparent,
    builder: (_) => FractionallySizedBox(
      heightFactor: .9,
      child: _Fenetre(etat: etat, discussion: discussion, assistant: assistant, contexteApp: context),
    ),
  );
}

class _Fenetre extends StatefulWidget {
  const _Fenetre({required this.etat, required this.discussion, required this.assistant, required this.contexteApp});
  final EtatApp etat;
  final Discussion discussion;
  final Future<Assistant> assistant;
  final BuildContext contexteApp;

  @override
  State<_Fenetre> createState() => _FenetreState();
}

class _FenetreState extends State<_Fenetre> {
  final _saisie = TextEditingController();
  final _defilement = ScrollController();

  static const _suggestions = [
    'Pourquoi commander plus que prévu ?',
    'Comment tester une promotion ?',
    'Est-ce fiable ?',
    'Prévision magasin 44 boissons',
  ];

  @override
  void dispose() {
    _saisie.dispose();
    _defilement.dispose();
    super.dispose();
  }

  void _enBas() {
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (_defilement.hasClients) {
        _defilement.animateTo(_defilement.position.maxScrollExtent,
            duration: const Duration(milliseconds: 250), curve: Curves.easeOut);
      }
    });
  }

  Future<void> _envoyer(String texte) async {
    final question = texte.trim();
    if (question.isEmpty || widget.discussion.enAttente) return;
    _saisie.clear();
    widget.discussion.ajouter(Message(question, deMoi: true));
    widget.discussion.attendre(true);
    _enBas();
    ReponseAssistant r;
    try {
      final assistant = await widget.assistant;
      r = await assistant.repondre(question,
          semaine: widget.etat.semaine ?? '', magasinParDefaut: widget.etat.magasin);
    } catch (_) {
      r = const ReponseAssistant("L'assistant n'est pas disponible pour le moment.", inconnue: true);
    }
    widget.discussion.attendre(false);
    widget.discussion.ajouter(Message(r.texte, action: r.action, inconnue: r.inconnue));
    _enBas();
  }

  void _agir(ActionAssistant a) {
    Navigator.of(context).pop();
    widget.etat.choisir(magasin: a.magasin, semaine: a.semaine);
    if (a.rayon == null) {
      widget.etat.allerA?.call(1);
    } else {
      Navigator.of(widget.contexteApp).push(MaterialPageRoute(
        builder: (_) => EcranPrevision(etat: widget.etat, rayon: a.rayon, lancer: true),
      ));
    }
  }

  @override
  Widget build(BuildContext context) {
    return ClipRRect(
      borderRadius: const BorderRadius.vertical(top: Radius.circular(24)),
      child: Material(
        color: Couleurs.fond,
        child: Column(children: [
          _entete(),
          Expanded(
            child: ListenableBuilder(
              listenable: widget.discussion,
              builder: (context, _) {
                final messages = widget.discussion.messages;
                return ListView.builder(
                  controller: _defilement,
                  padding: const EdgeInsets.all(16),
                  itemCount: messages.length + (widget.discussion.enAttente ? 1 : 0),
                  itemBuilder: (context, i) =>
                      i == messages.length ? const _Attente() : _bulle(messages[i]),
                );
              },
            ),
          ),
          _suggestionsDefilantes(),
          _zoneSaisie(),
        ]),
      ),
    );
  }

  Widget _entete() {
    return Container(
      padding: const EdgeInsets.fromLTRB(16, 14, 12, 14),
      decoration: const BoxDecoration(gradient: degradeVert),
      child: Row(children: [
        Container(
          width: 42,
          height: 42,
          decoration: BoxDecoration(color: Colors.white.withValues(alpha: .15), borderRadius: BorderRadius.circular(14)),
          child: const Icon(Icons.chat_bubble_rounded, color: Colors.white, size: 21),
        ),
        const SizedBox(width: 12),
        Expanded(
          child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
            const Text('Assistant commandes',
                style: TextStyle(color: Colors.white, fontWeight: FontWeight.w800, fontSize: 16)),
            Row(children: [
              Container(
                width: 8,
                height: 8,
                decoration: const BoxDecoration(color: Couleurs.vertVif, shape: BoxShape.circle),
              ),
              const SizedBox(width: 6),
              const Text('Répond tout de suite', style: TextStyle(color: Couleurs.texteSurVert, fontSize: 12.5)),
            ]),
          ]),
        ),
        IconButton(
          onPressed: () => Navigator.of(context).pop(),
          tooltip: "Fermer l'assistant",
          style: IconButton.styleFrom(
            backgroundColor: Colors.white.withValues(alpha: .12),
            shape: const RoundedRectangleBorder(borderRadius: BorderRadius.all(Radius.circular(10))),
          ),
          icon: const Icon(Icons.close_rounded, color: Colors.white),
        ),
      ]),
    );
  }

  Widget _bulle(Message m) {
    return Align(
      alignment: m.deMoi ? Alignment.centerRight : Alignment.centerLeft,
      child: Container(
        constraints: BoxConstraints(maxWidth: MediaQuery.sizeOf(context).width * .8),
        margin: const EdgeInsets.only(bottom: 10),
        padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 10),
        decoration: BoxDecoration(
          color: m.deMoi ? Couleurs.vertMoyen : Colors.white,
          borderRadius: BorderRadius.only(
            topLeft: const Radius.circular(16),
            topRight: const Radius.circular(16),
            bottomLeft: Radius.circular(m.deMoi ? 16 : 5),
            bottomRight: Radius.circular(m.deMoi ? 5 : 16),
          ),
          boxShadow: const [BoxShadow(color: Color(0x0D142420), blurRadius: 2, offset: Offset(0, 1))],
        ),
        child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          Text(
            m.texte,
            style: TextStyle(
              color: m.deMoi ? Colors.white : (m.inconnue ? Couleurs.encreDouce : Couleurs.encre),
              fontSize: 14.5,
              height: 1.45,
            ),
          ),
          if (m.action != null)
            Padding(
              padding: const EdgeInsets.only(top: 6),
              child: GestureDetector(
                onTap: () => _agir(m.action!),
                child: Text(m.action!.libelle,
                    style: const TextStyle(color: Couleurs.vertMoyen, fontWeight: FontWeight.w800, fontSize: 14)),
              ),
            ),
        ]),
      ),
    );
  }

  Widget _suggestionsDefilantes() {
    return Container(
      decoration: const BoxDecoration(border: Border(top: BorderSide(color: Couleurs.trait))),
      height: 50,
      child: ListView(
        scrollDirection: Axis.horizontal,
        padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
        children: [
          for (final s in _suggestions)
            Padding(
              padding: const EdgeInsets.only(right: 6),
              child: ActionChip(
                label: Text(s),
                onPressed: () => _envoyer(s),
                backgroundColor: Colors.white,
                side: const BorderSide(color: Color(0xFFCFE6D8)),
                shape: const StadiumBorder(),
                labelStyle:
                    const TextStyle(fontFamily: police, color: Couleurs.vert, fontWeight: FontWeight.w600, fontSize: 12.5),
              ),
            ),
        ],
      ),
    );
  }

  Widget _zoneSaisie() {
    return Container(
      color: Colors.white,
      padding: EdgeInsets.fromLTRB(12, 10, 12, 10 + MediaQuery.viewInsetsOf(context).bottom),
      child: SafeArea(
        top: false,
        child: Row(children: [
          Expanded(
            child: TextField(
              controller: _saisie,
              maxLength: 300,
              textInputAction: TextInputAction.send,
              onSubmitted: _envoyer,
              decoration: const InputDecoration(
                hintText: 'Écrivez votre message…',
                counterText: '',
                border: OutlineInputBorder(borderRadius: BorderRadius.all(Radius.circular(99)), borderSide: BorderSide.none),
                contentPadding: EdgeInsets.symmetric(horizontal: 18, vertical: 12),
              ),
            ),
          ),
          const SizedBox(width: 8),
          IconButton.filled(
            onPressed: () => _envoyer(_saisie.text),
            tooltip: 'Envoyer',
            style: IconButton.styleFrom(backgroundColor: Couleurs.vertMoyen, fixedSize: const Size(46, 46)),
            icon: const Icon(Icons.arrow_forward_rounded, color: Colors.white),
          ),
        ]),
      ),
    );
  }
}

/// Trois points qui clignotent pendant que l'assistant prepare sa reponse.
class _Attente extends StatefulWidget {
  const _Attente();

  @override
  State<_Attente> createState() => _AttenteState();
}

class _AttenteState extends State<_Attente> with SingleTickerProviderStateMixin {
  late final _anim = AnimationController(vsync: this, duration: const Duration(milliseconds: 900))..repeat();

  @override
  void dispose() {
    _anim.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return Align(
      alignment: Alignment.centerLeft,
      child: Container(
        margin: const EdgeInsets.only(bottom: 10),
        padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 14),
        decoration: BoxDecoration(color: Colors.white, borderRadius: BorderRadius.circular(16)),
        child: AnimatedBuilder(
          animation: _anim,
          builder: (context, _) => Row(mainAxisSize: MainAxisSize.min, children: [
            for (var i = 0; i < 3; i++)
              Container(
                margin: const EdgeInsets.symmetric(horizontal: 2),
                width: 7,
                height: 7,
                decoration: BoxDecoration(
                  shape: BoxShape.circle,
                  color: Couleurs.encrePale.withValues(alpha: ((_anim.value * 3 - i) % 3) < 1 ? 1 : .35),
                ),
              ),
          ]),
        ),
      ),
    );
  }
}
