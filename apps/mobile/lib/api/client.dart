import 'dart:async';
import 'dart:convert';

import 'package:http/http.dart' as http;

import 'models.dart';
import 'token_store.dart';

class ApiException implements Exception {
  const ApiException(this.code, {this.fields = const []});

  static const offline = 'OFFLINE';
  static const server = 'SERVER_ERROR';
  static const unauthenticated = 'UNAUTHENTICATED';

  /// The API's error code, or one of the constants above.
  final String code;

  /// Names of the request fields the API complained about.
  final List<String> fields;

  @override
  String toString() => 'ApiException($code, $fields)';
}

class ApiClient {
  ApiClient({required this.baseUrl, required this.tokens, http.Client? httpClient})
    : _http = httpClient ?? http.Client();

  final Uri baseUrl;
  final TokenStore tokens;
  final http.Client _http;
  static const _timeout = Duration(seconds: 15);

  Future<String>? _refreshing;

  /// Goes up on sign-out, so that a refresh still in flight cannot sign back in.
  int _epoch = 0;

  Future<List<Market>> markets() async => [
    for (final j in await _call('GET', '/v1/markets') as List) Market.fromJson(j as Json),
  ];

  Future<List<Quote>> latestRates(String marketId) async => [
    for (final j in await _call('GET', '/v1/rates/latest', query: {'marketId': marketId}) as List)
      Quote.fromJson(j as Json),
  ];

  Future<List<HistoryPoint>> rateHistory({
    required String marketId,
    required String metal,
    required int fineness,
    required String period,
  }) async => [
    for (final j in await _call(
      'GET',
      '/v1/rates/history',
      query: {'marketId': marketId, 'metal': metal, 'fineness': '$fineness', 'period': period},
    ) as List)
      HistoryPoint.fromJson(j as Json),
  ];

  Future<CalculatorConfig> calculatorConfig() async =>
      CalculatorConfig.fromJson(await _call('GET', '/v1/calculator-config') as Json);

  Future<CalcResult> calculateMetal(Json body) => _calculate('metal', body);
  Future<CalcResult> calculateMaking(Json body) => _calculate('making', body);
  Future<CalcResult> calculateJewellery(Json body) => _calculate('jewellery', body);

  Future<CalcResult> _calculate(String kind, Json body) async =>
      CalcResult(await _call('POST', '/v1/calculations/$kind', body: body) as Json);

  Future<void> register({
    required String email,
    required String password,
    required String fullName,
    required String language,
    required bool marketingConsent,
    String? phone,
  }) async => _storeTokens(
    await _call(
      'POST',
      '/v1/auth/register',
      body: {
        'email': email,
        'password': password,
        'full_name': fullName,
        'phone': ?phone,
        'language': language,
        'marketing_consent': marketingConsent,
      },
    ) as Json,
  );

  Future<void> login({required String email, required String password}) async => _storeTokens(
    await _call('POST', '/v1/auth/login', body: {'email': email, 'password': password}) as Json,
  );

  Future<User> me() async => User.fromJson(await _call('GET', '/v1/me', auth: true) as Json);

  Future<User> updateLanguage(String language) async => User.fromJson(
    await _call('PUT', '/v1/me/preferences', body: {'language': language}, auth: true) as Json,
  );

  Future<void> signOut() async {
    _epoch++;
    _refreshing = null;
    await tokens.clear();
  }

  Future<String> _storeTokens(Json j) async {
    final t = Tokens(j['access_token'] as String, j['refresh_token'] as String);
    await tokens.write(t);
    return t.access;
  }

  Future<Object?> _call(
    String method,
    String path, {
    Map<String, String>? query,
    Json? body,
    bool auth = false,
  }) async {
    if (!auth) return _send(method, path, query: query, body: body);
    final stored = await tokens.read();
    if (stored == null) throw const ApiException(ApiException.unauthenticated);
    try {
      return await _send(method, path, query: query, body: body, token: stored.access);
    } on ApiException catch (e) {
      if (e.code != ApiException.unauthenticated) rethrow;
    }
    final access = await (_refreshing ??= _refresh(stored.refresh));
    return _send(method, path, query: query, body: body, token: access);
  }

  Future<String> _refresh(String refreshToken) async {
    final epoch = _epoch;
    try {
      final j = await _send('POST', '/v1/auth/refresh', body: {'refresh_token': refreshToken});
      if (epoch != _epoch) throw const ApiException(ApiException.unauthenticated);
      return await _storeTokens(j as Json);
    } on ApiException catch (e) {
      if (e.code == ApiException.unauthenticated && epoch == _epoch) await tokens.clear();
      rethrow;
    } finally {
      if (epoch == _epoch) _refreshing = null;
    }
  }

  Future<Object?> _send(
    String method,
    String path, {
    Map<String, String>? query,
    Json? body,
    String? token,
  }) async {
    final request = http.Request(
      method,
      Uri.parse('$baseUrl$path').replace(queryParameters: query),
    );
    request.headers['Accept'] = 'application/json';
    if (token != null) request.headers['Authorization'] = 'Bearer $token';
    if (body != null) {
      request.headers['Content-Type'] = 'application/json';
      request.body = jsonEncode(body);
    }

    final http.Response response;
    try {
      response = await http.Response.fromStream(await _http.send(request)).timeout(_timeout);
    } on Exception {
      throw const ApiException(ApiException.offline);
    }

    final Object? decoded;
    try {
      decoded = jsonDecode(utf8.decode(response.bodyBytes));
    } on FormatException {
      throw const ApiException(ApiException.server);
    }
    if (response.statusCode < 300) return decoded;

    final error = decoded is Json ? decoded['error'] : null;
    if (error is! Json) throw const ApiException(ApiException.server);
    final details = error['details'];
    throw ApiException(
      '${error['code']}',
      fields: [
        if (details is List)
          for (final d in details)
            if (d is Json) '${d['field']}',
      ],
    );
  }
}
