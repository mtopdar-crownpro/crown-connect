import 'package:flutter/foundation.dart';
import 'package:shared_preferences/shared_preferences.dart';

import '../api/client.dart';
import '../api/models.dart';

/// Latest quotes for the chosen market. Shared by the rates screen and the calculators.
class RatesController extends ChangeNotifier {
  RatesController(this._api, this._prefs);

  static const _marketKey = 'crown_connect.market';
  final ApiClient _api;
  final SharedPreferences _prefs;
  int _latestRequest = 0;

  List<Market> markets = [];
  Market? selected;

  /// Null until the chosen market has answered at least once.
  List<Quote>? quotes;
  DateTime? fetchedAt;
  ApiException? error;
  bool loading = false;

  Future<void> select(Market market) async {
    if (market.id == selected?.id) return;
    selected = market;
    quotes = null;
    fetchedAt = null;
    await Future.wait([_prefs.setString(_marketKey, market.code), refresh()]);
  }

  Future<void> refresh() async {
    final request = ++_latestRequest;
    loading = true;
    notifyListeners();
    try {
      if (markets.isEmpty) {
        final found = await _api.markets();
        if (request != _latestRequest) return;
        markets = found;
        selected = _initialMarket();
      }
      final market = selected;
      final latest = market == null ? <Quote>[] : await _api.latestRates(market.id);
      if (request != _latestRequest) return;
      quotes = latest;
      fetchedAt = DateTime.now();
      error = null;
    } on ApiException catch (e) {
      if (request != _latestRequest) return;
      error = e;
    }
    loading = false;
    notifyListeners();
  }

  Market? _initialMarket() {
    final saved = _prefs.getString(_marketKey);
    return markets.where((m) => m.code == saved).firstOrNull ??
        markets.where((m) => !m.isRegional).firstOrNull ??
        markets.firstOrNull;
  }
}
