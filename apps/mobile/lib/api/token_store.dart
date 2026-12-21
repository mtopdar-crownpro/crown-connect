import 'package:flutter_secure_storage/flutter_secure_storage.dart';

class Tokens {
  const Tokens(this.access, this.refresh);
  final String access;
  final String refresh;
}

abstract interface class TokenStore {
  Future<Tokens?> read();
  Future<void> write(Tokens tokens);
  Future<void> clear();
}

class MemoryTokenStore implements TokenStore {
  Tokens? value;

  @override
  Future<Tokens?> read() async => value;
  @override
  Future<void> write(Tokens tokens) async => value = tokens;
  @override
  Future<void> clear() async => value = null;
}

/// Keychain on iOS, Keystore on Android, encrypted browser storage on the web.
class SecureTokenStore implements TokenStore {
  static const _access = 'crown_connect.access_token';
  static const _refresh = 'crown_connect.refresh_token';
  static const _storage = FlutterSecureStorage(
    // The site is shared with another product, so keep our own storage names.
    webOptions: WebOptions(dbName: 'crown_connect', publicKey: 'crown_connect'),
  );

  @override
  Future<Tokens?> read() async {
    try {
      final access = await _storage.read(key: _access);
      final refresh = await _storage.read(key: _refresh);
      return access == null || refresh == null ? null : Tokens(access, refresh);
    } on Exception {
      // Unreadable storage (for example after a device restore) means signing in again.
      return null;
    }
  }

  @override
  Future<void> write(Tokens tokens) async {
    await _storage.write(key: _access, value: tokens.access);
    await _storage.write(key: _refresh, value: tokens.refresh);
  }

  @override
  Future<void> clear() async {
    await _storage.delete(key: _access);
    await _storage.delete(key: _refresh);
  }
}
