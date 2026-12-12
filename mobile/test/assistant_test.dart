// L'assistant du telephone doit repondre exactement comme celui du site.
// Les scores attendus ont ete calcules avec scikit-learn sur la meme base de connaissances.
import 'dart:io';

import 'package:commande_semaine/assistant.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  final moteur = MoteurReponses.depuisJson(File('assets/base_connaissances.json').readAsStringSync());

  test('normalisation : minuscules, sans accents ni ponctuation', () {
    expect(normaliser("Qu'est-ce qu'une PROMO ?"), 'qu est ce qu une promo');
    expect(normaliser('Prévision, magasin 44 : épicerie'), 'prevision  magasin 44   epicerie');
  });

  test('n-grammes de caracteres comme scikit-learn (char_wb 2-4)', () {
    expect(ngrammes('ab'), [' a', 'ab', 'b ', ' ab', 'ab ', ' ab ']);
    expect(ngrammes('a'), [' a', 'a ', ' a ']);
  });

  const attendus = {
    'pourquoi on commande plus que la prevision': ('commande', 0.6831),
    'comment tester une promo': ('promo', 0.7054),
    'Est-ce fiable ?': ('fiabilite', 1.0),
    'le magasin ferme lundi': ('fermeture', 0.8469),
    'combien on économise': ('gain', 1.0),
    'mise à jour': ('maj', 0.8085),
    'œufs frais': ('frais', 0.8036),
    'quelle version du modèle': ('version', 1.0),
  };
  for (final e in attendus.entries) {
    test('« ${e.key} » -> ${e.value.$1}', () {
      final r = moteur.chercher(e.key);
      expect(r.sujet, e.value.$1);
      expect(r.score, closeTo(e.value.$2, 1e-3));
    });
  }

  test('hors sujet : l\'assistant dit qu\'il ne sait pas', () {
    expect(moteur.chercher('quel temps fait il a Rabat demain').sujet, isNull);
    expect(moteur.chercher("j'ai gagné le match").sujet, isNull);
  });

  test('rayon cite dans la question, le plus long nom d\'abord', () {
    expect(trouverRayon(normaliser('prévision magasin 44 épicerie fine')), 'GROCERY II');
    expect(trouverRayon(normaliser('combien de fruits et légumes')), 'PRODUCE');
    expect(trouverRayon(normaliser('bon de commande magasin 12')), isNull);
  });
}
