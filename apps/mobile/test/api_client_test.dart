import 'dart:async';
import 'dart:convert';
import 'dart:io';

import 'package:crown_connect/api/client.dart';
import 'package:crown_connect/api/token_store.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;

import 'support/fake_api.dart';

void main() {
  late FakeApi api;
  setUp(() => api = FakeApi());

  Matcher failsWith(String code) =>
      throwsA(isA<ApiException>().having((e) => e.code, 'code', code));

  test('keeps the base path and sends the market', () async {
    await api.client.latestRates('m-mum');
    expect(
      api.requests.single.url.toString(),
      'https://api.test/crown/v1/rates/latest?marketId=m-mum',
    );
  });

  test('reads the error envelope', () async {
    api.overrides['POST /v1/calculations/metal'] = (_) async =>
        FakeApi.error(422, 'CALCULATION_INVALID', field: 'metal_lines');
    await expectLater(
      api.client.calculateMetal({}),
      throwsA(
        isA<ApiException>().having((e) => e.code, 'code', 'CALCULATION_INVALID').having(
          (e) => e.fields,
          'fields',
          ['metal_lines'],
        ),
      ),
    );
  });

  test('reports a proxy HTML page as a server error, not a crash', () async {
    api.overrides['GET /v1/markets'] = (_) async => http.Response('<html>Bad gateway', 502);
    await expectLater(api.client.markets(), failsWith('SERVER_ERROR'));
  });

  test('reports an HTML page served with status 200 as a server error', () async {
    api.overrides['GET /v1/markets'] = (_) async => http.Response('<html>other app', 200);
    await expectLater(api.client.markets(), failsWith('SERVER_ERROR'));
  });

  test('reports a lost connection as offline', () async {
    api.offline = true;
    await expectLater(api.client.markets(), failsWith('OFFLINE'));
  });

  group('expired access token', () {
    setUp(() {
      api.tokens.value = const Tokens('a-old', 'r-old');
      api.overrides['GET /v1/me'] = (r) async => r.headers['Authorization'] == 'Bearer a-new'
          ? FakeApi.json(FakeApi.user())
          : FakeApi.error(401, 'UNAUTHENTICATED');
    });

    test('is refreshed once and the call retried', () async {
      expect((await api.client.me()).fullName, 'Asha Verma');
      expect(api.lastBody('POST /v1/auth/refresh'), {'refresh_token': 'r-old'});
      expect(api.tokens.value!.access, 'a-new');
    });

    test('is refreshed only once for simultaneous calls', () async {
      await Future.wait([api.client.me(), api.client.me()]);
      expect(api.to('POST /v1/auth/refresh'), hasLength(1));
    });

    test('ends the session when the refresh token is refused', () async {
      api.overrides['POST /v1/auth/refresh'] = (_) async => FakeApi.error(401, 'UNAUTHENTICATED');
      await expectLater(api.client.me(), failsWith('UNAUTHENTICATED'));
      expect(api.tokens.value, isNull);
    });

    test('keeps the session when the refresh fails for lack of connection', () async {
      api.overrides['POST /v1/auth/refresh'] = (_) async => throw http.ClientException('down');
      await expectLater(api.client.me(), failsWith('OFFLINE'));
      expect(api.tokens.value, isNotNull);
    });

    test('does not sign back in when the person signs out during the refresh', () async {
      final gate = Completer<void>();
      api.overrides['POST /v1/auth/refresh'] = (_) async {
        await gate.future;
        return FakeApi.json({'access_token': 'a-new', 'refresh_token': 'r-new'});
      };
      final call = expectLater(api.client.me(), failsWith('UNAUTHENTICATED'));
      await pumpEventQueue();
      await api.client.signOut();
      gate.complete();
      await call;
      expect(api.tokens.value, isNull);
    });
  });

  test('every endpoint the app calls is in contracts/openapi.json', () async {
    final paths =
        (jsonDecode(File('../../contracts/openapi.json').readAsStringSync()) as Map)['paths']
            as Map<String, dynamic>;
    final c = api.client;
    await c.markets();
    await c.latestRates('m-in');
    await c.rateHistory(marketId: 'm-in', metal: 'gold', fineness: 999, period: '30d');
    await c.calculatorConfig();
    await c.calculateMetal({});
    await c.calculateMaking({});
    await c.calculateJewellery({});
    await c.register(
      email: 'a@b.co',
      password: 'longenough',
      fullName: 'A',
      language: 'en',
      marketingConsent: false,
    );
    await c.login(email: 'a@b.co', password: 'longenough');
    await c.me();
    await c.updateLanguage('hi');
    api.overrides['GET /v1/me'] = (r) async => FakeApi.error(401, 'UNAUTHENTICATED');
    await c.me().then((_) {}, onError: (_) {});
    expect(api.to('POST /v1/auth/refresh'), isNotEmpty);

    for (final r in api.requests) {
      final path = r.url.path.replaceFirst('/crown', '');
      final op = (paths[path] as Map?)?[r.method.toLowerCase()] as Map?;
      expect(op, isNotNull, reason: '${r.method} $path');
      final allowed = [for (final p in (op!['parameters'] as List? ?? [])) (p as Map)['name']];
      expect(allowed, containsAll(r.url.queryParameters.keys), reason: path);
    }
  });
}
