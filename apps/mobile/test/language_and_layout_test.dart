import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';

import 'support/fake_api.dart';
import 'support/pump_app.dart';

void main() {
  testWidgets('switches the whole app to Hindi and back', (t) async {
    await pumpApp(t, FakeApi());
    await t.tap(find.byTooltip('Language'));
    await t.pumpAndSettle();
    await t.tap(find.widgetWithText(CheckedPopupMenuItem<Locale>, 'हिन्दी'));
    await t.pumpAndSettle();
    expect(find.text('सोना'), findsOneWidget);
    expect(find.text('Gold'), findsNothing);
    await t.tap(find.byTooltip('भाषा'));
    await t.pumpAndSettle();
    await t.tap(find.widgetWithText(CheckedPopupMenuItem<Locale>, 'English'));
    await t.pumpAndSettle();
    expect(find.text('Gold'), findsOneWidget);
  });

  // An overflowing layout fails the test by itself.
  for (final (language, rates, calculators, tabs, add, account, register) in [
    (
      'en',
      'Rates',
      'Calculators',
      ['Metal value', 'Making charge', 'Jewellery price'],
      'Add stone',
      'Account',
      'Create account',
    ),
    (
      'hi',
      'भाव',
      'कैलकुलेटर',
      ['धातु मूल्य', 'मेकिंग चार्ज', 'आभूषण कीमत'],
      'रत्न जोड़ें',
      'खाता',
      'खाता बनाएँ',
    ),
  ]) {
    for (final (name, size, scale) in [
      ('small phone with double-size text', const Size(320, 640), 2.0),
      ('desktop', const Size(1280, 800), 1.0),
    ]) {
      testWidgets('every screen fits a $name in $language', (t) async {
        final api = FakeApi();
        api.national[0]['stale'] = true;
        await pumpApp(t, api, language: language, size: size, textScale: scale);
        await t.drag(find.byType(Scrollable).first, const Offset(0, -400));
        await t.pumpAndSettle();
        await t.tapText(calculators);
        for (final tab in tabs) {
          await t.tapText(tab);
        }
        await t.tapText(add);
        await t.tapText(account);
        await t.tapText(register);
        await t.tapText(rates);
        await t.tapText('₹920.10');
        await t.drag(find.byType(Scrollable).first, const Offset(0, -400));
        await t.pumpAndSettle();
      });
    }
  }
}
