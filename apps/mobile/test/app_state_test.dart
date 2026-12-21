import 'dart:async';

import 'package:crown_connect/api/token_store.dart';
import 'package:crown_connect/state/app_state.dart';
import 'package:flutter/widgets.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:shared_preferences/shared_preferences.dart';

import 'support/fake_api.dart';

void main() {
  late FakeApi api;
  late AppState state;

  Future<AppState> start([Map<String, Object> prefs = const {}]) async {
    SharedPreferences.setMockInitialValues(prefs);
    return AppState(api: api.client, prefs: await SharedPreferences.getInstance());
  }

  setUp(() async {
    api = FakeApi();
    state = await start();
  });

  group('rates', () {
    test('start on the national market', () async {
      await state.rates.refresh();
      expect(state.rates.selected!.name, 'India');
      expect(state.rates.quotes, hasLength(3));
    });

    test('remember the chosen market on the next start', () async {
      await state.rates.refresh();
      await state.rates.select(state.rates.markets.last);
      final next = AppState(api: api.client, prefs: await SharedPreferences.getInstance());
      await next.rates.refresh();
      expect(next.rates.selected!.name, 'Mumbai');
    });

    test('keep the last quotes but report the error when a refresh fails', () async {
      await state.rates.refresh();
      api.offline = true;
      await state.rates.refresh();
      expect(state.rates.quotes, hasLength(3));
      expect(state.rates.error!.code, 'OFFLINE');
    });

    test('never show the old market\'s quotes under a new market', () async {
      await state.rates.refresh();
      api.offline = true;
      await state.rates.select(state.rates.markets.last);
      expect(state.rates.quotes, isNull);
    });

    test('ignore a slow answer for a market the person has left', () async {
      await state.rates.refresh();
      final slow = Completer<void>();
      api.overrides['GET /v1/rates/latest'] = (r) async {
        if (r.url.queryParameters['marketId'] == 'm-mum') {
          await slow.future;
          return FakeApi.json(api.mumbai);
        }
        return FakeApi.json(api.national);
      };
      final first = state.rates.select(state.rates.markets.last);
      await state.rates.select(state.rates.markets.first);
      slow.complete();
      await first;
      expect(state.rates.selected!.name, 'India');
      expect(state.rates.quotes, hasLength(3));
    });
  });

  group('session', () {
    test('is signed out with no stored tokens', () async {
      await state.restoreSession();
      expect(state.session, SessionStatus.signedOut);
    });

    test('is restored from stored tokens', () async {
      api.tokens.value = const Tokens('a', 'r');
      await state.restoreSession();
      expect(state.session, SessionStatus.signedIn);
      expect(state.user!.email, 'asha@example.com');
    });

    test('is not thrown away when the app starts offline', () async {
      api.tokens.value = const Tokens('a', 'r');
      api.offline = true;
      await state.restoreSession();
      expect(state.session, SessionStatus.unavailable);
      expect(api.tokens.value, isNotNull);
    });

    test('sign-out removes the tokens', () async {
      await state.signIn('asha@example.com', 'secret');
      expect(state.session, SessionStatus.signedIn);
      await state.signOut();
      expect(state.session, SessionStatus.signedOut);
      expect(api.tokens.value, isNull);
    });
  });

  group('language', () {
    test('follows the account when nothing was chosen on this device', () async {
      api.overrides['GET /v1/me'] = (_) async => FakeApi.json(FakeApi.user(language: 'hi'));
      await state.signIn('asha@example.com', 'secret');
      expect(state.locale, const Locale('hi'));
    });

    test('chosen on this device is kept and saved to the account', () async {
      await state.signIn('asha@example.com', 'secret');
      await state.setLocale(const Locale('hi'));
      expect(api.lastBody('PUT /v1/me/preferences'), {'language': 'hi'});
      final next = AppState(api: api.client, prefs: await SharedPreferences.getInstance());
      expect(next.locale, const Locale('hi'));
    });

    test('ignores a language the app does not have yet', () async {
      api.overrides['GET /v1/me'] = (_) async => FakeApi.json(FakeApi.user(language: 'bn'));
      await state.signIn('asha@example.com', 'secret');
      expect(state.locale, isNull);
    });
  });
}
