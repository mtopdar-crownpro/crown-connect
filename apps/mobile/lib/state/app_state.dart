import 'package:flutter/widgets.dart';
import 'package:shared_preferences/shared_preferences.dart';

import '../api/client.dart';
import '../api/models.dart';
import 'rates_controller.dart';

enum SessionStatus {
  loading,
  signedOut,
  signedIn,

  /// Tokens are stored, but the account could not be loaded (for example offline).
  unavailable,
}

class AppState extends ChangeNotifier {
  AppState({required this.api, required SharedPreferences prefs})
    : _prefs = prefs,
      rates = RatesController(api, prefs) {
    final saved = prefs.getString(_localeKey);
    if (saved != null) locale = Locale(saved);
  }

  static const _localeKey = 'crown_connect.language';
  static const supportedLocales = [Locale('en'), Locale('hi')];

  final ApiClient api;
  final SharedPreferences _prefs;
  final RatesController rates;

  /// Null means follow the device.
  Locale? locale;
  SessionStatus session = SessionStatus.loading;
  User? user;

  Future<void> restoreSession() async {
    session = SessionStatus.loading;
    notifyListeners();
    if (await api.tokens.read() == null) {
      _setSignedOut();
      return;
    }
    try {
      await _loadUser();
    } on ApiException {
      // Already signed out if the server refused the tokens; unavailable otherwise.
    }
  }

  Future<void> signIn(String email, String password) async {
    await api.login(email: email, password: password);
    await _loadUser();
  }

  Future<void> register({
    required String email,
    required String password,
    required String fullName,
    required String language,
    required bool marketingConsent,
    String? phone,
  }) async {
    await api.register(
      email: email,
      password: password,
      fullName: fullName,
      language: language,
      marketingConsent: marketingConsent,
      phone: phone,
    );
    await _loadUser();
  }

  Future<void> signOut() async {
    await api.signOut();
    _setSignedOut();
  }

  Future<void> setLocale(Locale value) async {
    locale = value;
    notifyListeners();
    await _prefs.setString(_localeKey, value.languageCode);
    if (session != SessionStatus.signedIn) return;
    try {
      user = await api.updateLanguage(value.languageCode);
    } on ApiException catch (e) {
      // The choice still holds on this device; only a refused session matters here.
      if (e.code == ApiException.unauthenticated) _setSignedOut();
    }
  }

  Future<void> _loadUser() async {
    try {
      final loaded = user = await api.me();
      session = SessionStatus.signedIn;
      final accountLocale = Locale(loaded.language);
      if (_prefs.getString(_localeKey) == null && supportedLocales.contains(accountLocale)) {
        locale = accountLocale;
      }
      notifyListeners();
    } on ApiException catch (e) {
      if (e.code == ApiException.unauthenticated) {
        await api.signOut();
        _setSignedOut();
      } else {
        session = SessionStatus.unavailable;
        notifyListeners();
      }
      rethrow;
    }
  }

  void _setSignedOut() {
    user = null;
    session = SessionStatus.signedOut;
    notifyListeners();
  }

  @override
  void dispose() {
    rates.dispose();
    super.dispose();
  }
}

/// Gives every screen the [AppState] and rebuilds it when the state changes.
class AppScope extends InheritedNotifier<AppState> {
  const AppScope({super.key, required AppState state, required super.child})
    : super(notifier: state);

  static AppState of(BuildContext context) =>
      context.dependOnInheritedWidgetOfExactType<AppScope>()!.notifier!;
}
