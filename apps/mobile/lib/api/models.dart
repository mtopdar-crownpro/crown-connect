typedef Json = Map<String, dynamic>;

class Market {
  Market.fromJson(Json j)
    : id = j['id'] as String,
      code = j['code'] as String,
      name = j['name'] as String,
      timezone = j['timezone'] as String,
      isRegional = j['is_regional'] as bool;

  final String id, code, name, timezone;
  final bool isRegional;
}

class Quote {
  Quote.fromJson(Json j)
    : id = j['id'] as String,
      provider = j['provider'] as String,
      metal = j['metal'] as String,
      fineness = j['fineness'] as int,
      rateType = j['rate_type'] as String,
      currency = j['currency'] as String,
      taxBasis = j['tax_basis'] as String,
      pricePerGram = '${j['price_per_gram']}',
      pricePer10g = '${j['price_per_10g']}',
      rawPrice = '${j['raw_price']}',
      rawUnit = j['raw_unit'] as String,
      asOf = DateTime.parse(j['as_of'] as String),
      isManual = j['is_manual'] as bool,
      stale = j['stale'] as bool;

  final String id, provider, metal, rateType, currency, taxBasis;
  final String pricePerGram, pricePer10g, rawPrice, rawUnit;
  final int fineness;
  final DateTime asOf;
  final bool isManual, stale;

  /// The contract has no flag for sample data, only the provider's display name
  /// ("Sample data (not live)").
  bool get isSample => provider.toLowerCase().startsWith('sample');
  bool get taxInclusive => taxBasis == 'tax_inclusive';
}

class HistoryPoint {
  HistoryPoint.fromJson(Json j)
    : asOf = DateTime.parse(j['as_of'] as String),
      pricePerGram = '${j['price_per_gram']}';

  final DateTime asOf;
  final String pricePerGram;
}

class TaxPreset {
  TaxPreset.fromJson(Json j)
    : version = j['version'] as String,
      lines = [
        for (final l in j['lines'] as List)
          (name: (l as Json)['name'] as String, ratePercent: '${l['rate_percent']}'),
      ];

  final String version;
  final List<({String name, String ratePercent})> lines;
}

class CalculatorConfig {
  CalculatorConfig.fromJson(Json j)
    : commonFineness = {
        for (final e in (j['commonFineness'] as Json).entries) e.key: (e.value as List).cast<int>(),
      },
      taxPresets = [for (final p in j['taxPresets'] as List) TaxPreset.fromJson(p as Json)];

  final Map<String, List<int>> commonFineness;
  final List<TaxPreset> taxPresets;
}

class User {
  User.fromJson(Json j)
    : email = j['email'] as String,
      fullName = j['full_name'] as String,
      language = j['language'] as String;

  final String email, fullName, language;
}

/// A calculator answer: amounts are kept as the exact strings the API returned.
class CalcResult {
  CalcResult(this._json);
  final Json _json;

  String operator [](String field) => '${_json[field]}';
  List<String> get steps => (_json['steps'] as List).cast<String>();
  List<({String name, String ratePercent, String amount})> get taxes => [
    for (final t in (_json['taxes'] as List? ?? const []))
      (
        name: (t as Json)['name'] as String,
        ratePercent: '${t['rate_percent']}',
        amount: '${t['amount']}',
      ),
  ];
}
