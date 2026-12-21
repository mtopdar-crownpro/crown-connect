import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';

import '../support/fake_api.dart';
import '../support/pump_app.dart';

void main() {
  for (final brightness in Brightness.values) {
    testWidgets('contrast, tap sizes and labels meet the guidelines in ${brightness.name} mode', (
      t,
    ) async {
      final handle = t.ensureSemantics();
      t.platformDispatcher.platformBrightnessTestValue = brightness;
      addTearDown(t.platformDispatcher.clearPlatformBrightnessTestValue);
      final api = FakeApi();
      api.national[0]['stale'] = true;
      api.national[1]['is_manual'] = true;
      // Tall enough that nothing is cut off by the edge of the screen.
      await pumpApp(t, api, size: const Size(600, 2400));

      Future<void> check() async {
        await expectLater(t, meetsGuideline(textContrastGuideline));
        await expectLater(t, meetsGuideline(androidTapTargetGuideline));
        await expectLater(t, meetsGuideline(labeledTapTargetGuideline));
      }

      await check();
      await t.tapText('Calculators');
      await check();
      await t.tapText('Jewellery price');
      await t.tapText('Add stone');
      await check();
      await t.tapText('Account');
      await t.tapText('Create account');
      await check();
      await t.tapText('Rates');
      await t.tapText('₹74,531.54');
      await check();
      handle.dispose();
    });
  }
}
