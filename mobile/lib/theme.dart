import 'package:material_ui/material_ui.dart';

/// Identite visuelle du site web, reprise a l'identique : police Plus Jakarta Sans,
/// vert enseigne, jaune reserve aux promotions, bleu pour l'epicerie.
class Couleurs {
  static const fond = Color(0xFFF4F7F5);
  static const carte = Colors.white;
  static const encre = Color(0xFF142420);
  static const encreDouce = Color(0xFF5B6B66);
  static const encrePale = Color(0xFF93A19C);
  static const trait = Color(0xFFE5ECE8);
  static const piste = Color(0xFFEDF2EF);
  static const vert = Color(0xFF14513A);
  static const vertMoyen = Color(0xFF1F8A5B);
  static const vertVif = Color(0xFF2FB574);
  static const vertPale = Color(0xFFE7F4EC);
  static const bleu = Color(0xFF3366A8);
  static const bleuPale = Color(0xFFE8EFF9);
  static const jaune = Color(0xFFF5C33B);
  static const jaunePale = Color(0xFFFEF5D8);
  static const jauneFonce = Color(0xFF9A7200);
  static const rouge = Color(0xFFC2412D);
  static const rougePale = Color(0xFFFCE9E5);
  static const ambrePale = Color(0xFFFDF0D7);
  static const texteSurVert = Color(0xFFCDE9DA);
  static const texteSurVertClair = Color(0xFFDDF1E6);
}

const police = 'PlusJakartaSans';

/// Degrade des bannieres (comme .banniere du site).
const degradeVert = LinearGradient(
  begin: Alignment.topLeft,
  end: Alignment.bottomRight,
  colors: [Color(0xFF1B6E4C), Couleurs.vert],
);

/// Degrade du bouton de l'assistant (comme .chat-bouton du site).
const degradeAssistant = LinearGradient(
  begin: Alignment.topLeft,
  end: Alignment.bottomRight,
  colors: [Couleurs.vertVif, Color(0xFF17704A)],
);

/// Ombre douce des cartes (variable --ombre du site).
const ombreCarte = [
  BoxShadow(color: Color(0x0A142420), blurRadius: 2, offset: Offset(0, 1)),
  BoxShadow(color: Color(0x0F142420), blurRadius: 24, offset: Offset(0, 8)),
];

ThemeData themeApplication() {
  final base = ThemeData(
    useMaterial3: true,
    fontFamily: police,
    colorScheme: ColorScheme.fromSeed(
      seedColor: Couleurs.vertMoyen,
      primary: Couleurs.vertMoyen,
      surface: Colors.white,
    ),
    scaffoldBackgroundColor: Couleurs.fond,
  );
  return base.copyWith(
    textTheme: base.textTheme.apply(bodyColor: Couleurs.encre, displayColor: Couleurs.encre, fontFamily: police),
    appBarTheme: const AppBarTheme(
      backgroundColor: Couleurs.fond,
      surfaceTintColor: Colors.transparent,
      foregroundColor: Couleurs.encre,
      titleTextStyle: TextStyle(fontFamily: police, fontSize: 18, fontWeight: FontWeight.w800, color: Couleurs.encre),
    ),
    inputDecorationTheme: const InputDecorationTheme(
      filled: true,
      fillColor: Couleurs.fond,
      labelStyle: TextStyle(color: Couleurs.encreDouce, fontWeight: FontWeight.w600),
      border: OutlineInputBorder(borderRadius: BorderRadius.all(Radius.circular(12)), borderSide: BorderSide.none),
      contentPadding: EdgeInsets.symmetric(horizontal: 14, vertical: 12),
    ),
    filledButtonTheme: FilledButtonThemeData(
      style: FilledButton.styleFrom(
        backgroundColor: Couleurs.vertMoyen,
        minimumSize: const Size.fromHeight(52),
        shape: const RoundedRectangleBorder(borderRadius: BorderRadius.all(Radius.circular(12))),
        textStyle: const TextStyle(fontFamily: police, fontWeight: FontWeight.w700, fontSize: 15),
      ),
    ),
    outlinedButtonTheme: OutlinedButtonThemeData(
      style: OutlinedButton.styleFrom(
        foregroundColor: Couleurs.encre,
        side: const BorderSide(color: Couleurs.trait),
        shape: const RoundedRectangleBorder(borderRadius: BorderRadius.all(Radius.circular(12))),
        textStyle: const TextStyle(fontFamily: police, fontWeight: FontWeight.w700),
      ),
    ),
    navigationBarTheme: NavigationBarThemeData(
      backgroundColor: Colors.white,
      surfaceTintColor: Colors.transparent,
      indicatorColor: Couleurs.vertPale,
      height: 68,
      labelTextStyle: WidgetStateProperty.resolveWith((etats) => TextStyle(
            fontFamily: police,
            fontSize: 11.5,
            fontWeight: etats.contains(WidgetState.selected) ? FontWeight.w700 : FontWeight.w600,
            color: etats.contains(WidgetState.selected) ? Couleurs.vert : Couleurs.encreDouce,
          )),
      iconTheme: WidgetStateProperty.resolveWith((etats) => IconThemeData(
            color: etats.contains(WidgetState.selected) ? Couleurs.vertMoyen : Couleurs.encreDouce,
          )),
    ),
    sliderTheme: const SliderThemeData(activeTrackColor: Couleurs.vertMoyen, thumbColor: Couleurs.vertMoyen),
  );
}
