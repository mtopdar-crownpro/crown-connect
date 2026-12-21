import 'package:crown_connect/app.dart';
import 'package:crown_connect/state/app_state.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:shared_preferences/shared_preferences.dart';

import 'fake_api.dart';

/// Starts the whole app against [api], on a phone-sized screen unless told otherwise.
Future<AppState> pumpApp(
  WidgetTester tester,
  FakeApi api, {
  String language = 'en',
  Size size = const Size(400, 860),
  double textScale = 1,
  bool settle = true,
}) async {
  tester.view.devicePixelRatio = 1;
  tester.view.physicalSize = size;
  tester.platformDispatcher.textScaleFactorTestValue = textScale;
  addTearDown(tester.view.reset);
  addTearDown(tester.platformDispatcher.clearTextScaleFactorTestValue);
  SharedPreferences.setMockInitialValues({'crown_connect.language': language});
  final state = AppState(api: api.client, prefs: await SharedPreferences.getInstance());
  addTearDown(state.dispose);
  await tester.pumpWidget(CrownApp(state: state));
  if (settle) await tester.pumpAndSettle();
  return state;
}

extension AppActions on WidgetTester {
  Finder field(String label) => find.widgetWithText(TextFormField, label);

  Future<void> type(String label, String text, {int at = 0}) async {
    final f = field(label).at(at);
    await ensureVisible(f);
    await enterText(f, text);
    await pumpAndSettle();
  }

  Future<void> tapText(String text) async {
    final f = find.text(text).last;
    await ensureVisible(f);
    await pumpAndSettle();
    await tap(f);
    await pumpAndSettle();
  }

  /// Opens the dropdown with [label] and picks the option containing [option].
  Future<void> choose(String label, String option, {int at = 0}) async {
    final f = find
        .ancestor(
          of: find.text(label),
          matching: find.byWidgetPredicate((w) => w is InputDecorator),
        )
        .at(at);
    await ensureVisible(f);
    await pumpAndSettle();
    await tap(f);
    await pumpAndSettle();
    await tap(find.textContaining(option).last);
    await pumpAndSettle();
  }
}
