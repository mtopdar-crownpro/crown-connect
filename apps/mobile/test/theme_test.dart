import 'package:crown_connect/theme.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';

void main() {
  testWidgets('text has no letter spacing, which misplaces Hindi vowel signs', (t) async {
    late TextTheme text;
    await t.pumpWidget(
      MaterialApp(
        theme: buildTheme(Brightness.light),
        home: Builder(
          builder: (context) {
            text = Theme.of(context).textTheme;
            return const SizedBox();
          },
        ),
      ),
    );
    for (final style in [text.bodySmall, text.bodyMedium, text.bodyLarge, text.labelLarge]) {
      expect(style!.letterSpacing ?? 0, 0);
    }
  });
}
