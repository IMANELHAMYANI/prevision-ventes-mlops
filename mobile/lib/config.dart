import 'package:flutter/foundation.dart';

/// Configuration de l'application.
///
/// La cle d'API n'est jamais ecrite dans le code : elle est fournie au lancement,
///   flutter run -d chrome --web-port 8082 --dart-define=CLE_API=...
class Config {
  static const String cleApi = String.fromEnvironment('CLE_API');
  static const Duration delai = Duration(seconds: 6);

  /// Adresse de l'API selon l'appareil : le navigateur et l'ordinateur parlent a localhost,
  /// l'emulateur Android a 10.0.2.2 (l'ordinateur vu depuis l'emulateur).
  static String get urlApi {
    const definie = String.fromEnvironment('URL_API');
    if (definie.isNotEmpty) return definie;
    if (kIsWeb) return 'http://localhost:8001';
    if (defaultTargetPlatform == TargetPlatform.android) return 'http://10.0.2.2:8001';
    return 'http://localhost:8001';
  }
}
