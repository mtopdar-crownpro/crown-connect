import 'dart:convert';

import 'package:crown_connect/api/client.dart';
import 'package:crown_connect/api/token_store.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';

/// In-memory stand-in for the backend. Payload shapes were copied from the running API.
class FakeApi {
  FakeApi() {
    client = ApiClient(
      baseUrl: Uri.parse('https://api.test/crown'),
      tokens: tokens,
      httpClient: MockClient(_handle),
    );
  }

  late final ApiClient client;
  final tokens = MemoryTokenStore();
  final requests = <http.Request>[];

  /// When true every call fails as if the device had no connection.
  bool offline = false;

  /// "METHOD /path" (without the /crown prefix) to handler. Overrides the defaults below.
  final Map<String, Future<http.Response> Function(http.Request)> overrides = {};

  List<Map<String, dynamic>> national = [
    quote(id: 'q-gold-999', fineness: 999, per10g: '74531.54', perGram: '7453.15'),
    quote(id: 'q-gold-916', fineness: 916, per10g: '68339.26', perGram: '6833.93'),
    quote(id: 'q-silver', metal: 'silver', fineness: 999, per10g: '920.10', perGram: '92.01'),
  ];
  List<Map<String, dynamic>> mumbai = [
    quote(id: 'q-mum', market: 'm-mum', fineness: 999, per10g: '75000.00', perGram: '7500.00'),
  ];

  static Map<String, dynamic> quote({
    required String id,
    String market = 'm-in',
    String metal = 'gold',
    required int fineness,
    required String per10g,
    required String perGram,
    String provider = 'Sample data (not live)',
    String taxBasis = 'tax_exclusive',
    bool stale = false,
    bool manual = false,
  }) => {
    'id': id,
    'market_id': market,
    'market_code': market,
    'provider': provider,
    'metal': metal,
    'fineness': fineness,
    'rate_type': 'indicative',
    'currency': 'INR',
    'tax_basis': taxBasis,
    'price_per_gram': perGram,
    'price_per_10g': per10g,
    'raw_price': '${per10g}0000',
    'raw_unit': '10g',
    'as_of': '2026-12-21T20:00:00Z',
    'received_at': '2026-12-21T20:17:47.894346Z',
    'is_manual': manual,
    'stale': stale,
  };

  static Map<String, dynamic> market(String id, String name, {bool regional = true}) => {
    'id': id,
    'code': id,
    'name': name,
    'country': 'IN',
    'state': null,
    'city': null,
    'timezone': 'Asia/Kolkata',
    'is_regional': regional,
  };

  static Map<String, dynamic> user({String language = 'en'}) => {
    'id': 'u-1',
    'email': 'asha@example.com',
    'full_name': 'Asha Verma',
    'phone': null,
    'language': language,
    'platform_role': 'member',
    'marketing_consent': false,
    'preferences': <String, dynamic>{},
  };

  static http.Response json(Object body, [int status = 200]) => http.Response.bytes(
    utf8.encode(jsonEncode(body)),
    status,
    headers: {'content-type': 'application/json'},
  );

  static http.Response error(int status, String code, {String? field}) => json({
    'error': {
      'code': code,
      'message': 'server text for $code',
      'details': field == null
          ? null
          : [
              {'field': field, 'message': 'server text'},
            ],
      'correlationId': 'c-1',
    },
  }, status);

  Iterable<http.Request> to(String key) => requests.where((r) => _key(r) == key);
  Map<String, dynamic> lastBody(String key) =>
      jsonDecode(to(key).last.body) as Map<String, dynamic>;

  static String _key(http.Request r) =>
      '${r.method} ${r.url.path.replaceFirst(RegExp('^/crown'), '')}';

  Future<http.Response> _handle(http.Request r) async {
    requests.add(r);
    if (offline) throw http.ClientException('no connection');
    final custom = overrides[_key(r)];
    if (custom != null) return custom(r);
    switch (_key(r)) {
      case 'GET /v1/markets':
        return json([market('m-in', 'India', regional: false), market('m-mum', 'Mumbai')]);
      case 'GET /v1/rates/latest':
        return json(r.url.queryParameters['marketId'] == 'm-mum' ? mumbai : national);
      case 'GET /v1/rates/history':
        return json([
          {'as_of': '2026-12-19T20:00:00Z', 'price_per_gram': '7400.00'},
          {'as_of': '2026-12-20T20:00:00Z', 'price_per_gram': '7500.50'},
          {'as_of': '2026-12-21T20:00:00Z', 'price_per_gram': '7453.15'},
        ]);
      case 'GET /v1/calculator-config':
        return json({
          'units': ['g', '10g', 'kg', 'troy_oz'],
          'commonFineness': {
            'gold': [999, 916, 750],
            'silver': [999, 925],
            'platinum': [950],
          },
          'makingMethods': ['fixed', 'per_gram', 'percentage'],
          'taxPresets': [
            {
              'version': 'IN-GST-2024',
              'lines': [
                {'name': 'GST', 'rate_percent': '3'},
              ],
              'note': 'Configurable preset; verify before use',
            },
          ],
        });
      case 'POST /v1/calculations/metal':
        return json({
          'rate_per_gram_reference': '7000.000000',
          'rate_per_gram_target': '6412.000000',
          'net_weight_g': '10.000',
          'fine_weight_g': '9.160',
          'metal_value': '64120.00',
          'purity_adjusted': true,
          'rate_source': 'manual',
          'steps': ['Metal value = 64120.00'],
        });
      case 'POST /v1/calculations/making':
        return json({
          'method': 'percentage',
          'making_charge': '5129.60',
          'wastage_charge': '0.00',
          'discount': '0.00',
          'total': '5129.60',
          'steps': ['Making = 5129.60'],
        });
      case 'POST /v1/calculations/jewellery':
        return json({
          'metal_value': '64120.00',
          'stone_value': '8000.00',
          'making': '5000.00',
          'other_charges': '0.00',
          'discount': '1000.00',
          'subtotal': '76120.00',
          'taxes': [
            {'name': 'GST', 'rate_percent': '3', 'base': '76120.00', 'amount': '2283.60'},
          ],
          'total': '78403.60',
          'disclaimer': 'Indicative estimate only.',
          'steps': ['Subtotal = 76120.00'],
        });
      case 'POST /v1/auth/register':
      case 'POST /v1/auth/login':
      case 'POST /v1/auth/refresh':
        return json({'access_token': 'a-new', 'refresh_token': 'r-new', 'token_type': 'bearer'});
      case 'GET /v1/me':
      case 'PUT /v1/me/preferences':
        return json(user());
    }
    return error(404, 'NOT_FOUND');
  }
}
