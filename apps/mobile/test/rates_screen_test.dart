import 'dart:async';

import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:material_ui/material_ui.dart';

import 'support/fake_api.dart';
import 'support/pump_app.dart';

const _sampleBanner =
    "These are sample rates, not live market prices. Don't use them for "
    'buying or selling.';

void main() {
  late FakeApi api;
  setUp(() => api = FakeApi());

  testWidgets('shows price, purity, tax basis, source and time without signing in', (t) async {
    await pumpApp(t, api);
    expect(find.text('₹74,531.54'), findsOneWidget);
    expect(find.text('₹7,453.15 per g'), findsOneWidget);
    expect(find.text('999 · 24K'), findsOneWidget);
    expect(find.textContaining('Excl. tax'), findsWidgets);
    expect(find.text('Source: Sample data (not live)'), findsWidgets);
    expect(find.text('As of 22 Dec 2026, 1:30 AM IST'), findsWidgets);
  });

  testWidgets('labels sample data in a banner and on every sample rate', (t) async {
    await pumpApp(t, api);
    expect(find.text(_sampleBanner), findsOneWidget);
    expect(find.text('Sample data'), findsNWidgets(3));
  });

  testWidgets('does not call a licensed rate sample data', (t) async {
    api.national = [
      FakeApi.quote(id: 'q', fineness: 999, per10g: '1.00', perGram: '0.10', provider: 'IBJA'),
    ];
    await pumpApp(t, api);
    expect(find.text(_sampleBanner), findsNothing);
    expect(find.text('Sample data'), findsNothing);
  });

  testWidgets('badges only the stale rate as stale, and a manual one as manual', (t) async {
    api.national[0]['stale'] = true;
    api.national[1]['is_manual'] = true;
    await pumpApp(t, api);
    expect(find.text('Stale'), findsOneWidget);
    expect(find.text('Manual'), findsOneWidget);
  });

  testWidgets('switches market', (t) async {
    await pumpApp(t, api);
    await t.choose('Market', 'Mumbai');
    expect(find.text('₹75,000.00'), findsOneWidget);
    expect(find.text('₹74,531.54'), findsNothing);
  });

  testWidgets('says when a market has no rate instead of showing another one', (t) async {
    api.mumbai = [];
    await pumpApp(t, api);
    await t.choose('Market', 'Mumbai');
    expect(find.text('No rate is available for this market.'), findsOneWidget);
    expect(find.textContaining('₹'), findsNothing);
  });

  testWidgets('offers a retry when the first load fails', (t) async {
    api.offline = true;
    await pumpApp(t, api);
    expect(find.textContaining("Can't reach Crown Connect"), findsOneWidget);
    api.offline = false;
    await t.tapText('Try again');
    expect(find.text('₹74,531.54'), findsOneWidget);
  });

  testWidgets('keeps the last rates with a warning when an update fails', (t) async {
    await pumpApp(t, api);
    api.offline = true;
    await t.tap(find.byTooltip('Refresh'));
    await t.pumpAndSettle();
    expect(find.text('₹74,531.54'), findsOneWidget);
    expect(find.textContaining("Couldn't update. Showing rates fetched at"), findsOneWidget);
  });

  testWidgets('updates by itself every minute', (t) async {
    await pumpApp(t, api);
    api.national[0]['price_per_10g'] = '80000.00';
    await t.pump(const Duration(seconds: 61));
    await t.pumpAndSettle();
    expect(find.text('₹80,000.00'), findsOneWidget);
  });

  testWidgets('shows progress while the first rates load', (t) async {
    final gate = Completer<http.Response>();
    api.overrides['GET /v1/rates/latest'] = (_) => gate.future;
    await pumpApp(t, api, settle: false);
    await t.pump(const Duration(milliseconds: 100));
    expect(find.byType(CircularProgressIndicator), findsOneWidget);
    gate.complete(FakeApi.json(api.national));
    await t.pumpAndSettle();
    expect(find.byType(CircularProgressIndicator), findsNothing);
  });

  group('history', () {
    testWidgets('opens for the tapped rate with highest, lowest and latest', (t) async {
      await pumpApp(t, api);
      await t.tapText('₹68,339.26');
      expect(find.text('Rate history'), findsOneWidget);
      final query = api.to('GET /v1/rates/history').last.url.queryParameters;
      expect(query, {'marketId': 'm-in', 'metal': 'gold', 'fineness': '916', 'period': '30d'});
      expect(find.text('₹7,500.50'), findsWidgets);
      expect(find.text('₹7,400.00'), findsWidgets);
      expect(find.text(_sampleBanner), findsOneWidget);
    });

    testWidgets('reloads for another period', (t) async {
      await pumpApp(t, api);
      await t.tapText('₹68,339.26');
      await t.tapText('7 days');
      expect(api.to('GET /v1/rates/history').last.url.queryParameters['period'], '7d');
    });

    testWidgets('says when the period is empty', (t) async {
      api.overrides['GET /v1/rates/history'] = (_) async => FakeApi.json([]);
      await pumpApp(t, api);
      await t.tapText('₹68,339.26');
      expect(find.text('No rates were recorded in this period.'), findsOneWidget);
    });

    testWidgets('offers a retry after a failure', (t) async {
      await pumpApp(t, api);
      api.offline = true;
      await t.tapText('₹68,339.26');
      api.offline = false;
      await t.tapText('Try again');
      expect(find.text('₹7,500.50'), findsWidgets);
    });
  });
}
