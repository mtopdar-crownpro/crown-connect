import 'package:material_ui/material_ui.dart';

/// Garnet, so that the gold and silver markers are the only metallic colours on screen.
const _seed = Color(0xFF8E2A4B);

ThemeData buildTheme(Brightness brightness) {
  final seeded = ColorScheme.fromSeed(seedColor: _seed, brightness: brightness);
  // Neutral surfaces, so garnet marks actions and blue marks information.
  final scheme = brightness == Brightness.light
      ? seeded.copyWith(
          secondaryContainer: seeded.primaryContainer,
          onSecondaryContainer: seeded.onPrimaryContainer,
          surfaceTint: Colors.transparent,
          primary: _seed,
          surface: const Color(0xFFF7F7F9),
          onSurfaceVariant: const Color(0xFF4B4B54),
          surfaceContainerLow: const Color(0xFFFFFFFF),
          surfaceContainer: const Color(0xFFFFFFFF),
          surfaceContainerHigh: const Color(0xFFEDEDF1),
          surfaceContainerHighest: const Color(0xFFE4E4E9),
          outlineVariant: const Color(0xFFD5D5DC),
          tertiaryContainer: const Color(0xFFDCE7F5),
          onTertiaryContainer: const Color(0xFF16304E),
        )
      : seeded.copyWith(
          secondaryContainer: seeded.primaryContainer,
          onSecondaryContainer: seeded.onPrimaryContainer,
          surfaceTint: Colors.transparent,
          surface: const Color(0xFF131316),
          onSurfaceVariant: const Color(0xFFC7C7D0),
          surfaceContainerLow: const Color(0xFF1C1C20),
          surfaceContainer: const Color(0xFF1C1C20),
          surfaceContainerHigh: const Color(0xFF2A2A30),
          surfaceContainerHighest: const Color(0xFF35353B),
          outlineVariant: const Color(0xFF45454D),
          tertiaryContainer: const Color(0xFF263B54),
          onTertiaryContainer: const Color(0xFFD9E6F5),
        );
  return ThemeData(
    colorScheme: scheme,
    textTheme: _noLetterSpacing,
    fontFamily: 'NotoSans',
    fontFamilyFallback: const ['NotoSansDevanagari'],
    inputDecorationTheme: const InputDecorationThemeData(border: OutlineInputBorder()),
    cardTheme: CardThemeData(
      elevation: 0,
      margin: EdgeInsets.zero,
      color: scheme.surfaceContainerLow,
      shape: RoundedRectangleBorder(
        borderRadius: BorderRadius.circular(12),
        side: BorderSide(color: scheme.outlineVariant),
      ),
    ),
  );
}

Color metalColor(String metal) => switch (metal) {
  'gold' => const Color(0xFFC9A227),
  'silver' => const Color(0xFFA9B0B7),
  _ => const Color(0xFF6F8391),
};

/// Letter spacing pulls Hindi vowel signs away from their consonants.
const _plain = TextStyle(letterSpacing: 0);
const _noLetterSpacing = TextTheme(
  displayLarge: _plain,
  displayMedium: _plain,
  displaySmall: _plain,
  headlineLarge: _plain,
  headlineMedium: _plain,
  headlineSmall: _plain,
  titleLarge: _plain,
  titleMedium: _plain,
  titleSmall: _plain,
  bodyLarge: _plain,
  bodyMedium: _plain,
  bodySmall: _plain,
  labelLarge: _plain,
  labelMedium: _plain,
  labelSmall: _plain,
);
