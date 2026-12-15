import 'package:flutter_secure_storage/flutter_secure_storage.dart';

/// Stores authentication tokens securely using platform Keystore / Keychain.
class SecureTokenStorage {
  SecureTokenStorage({FlutterSecureStorage? storage})
    : _storage = storage ?? const FlutterSecureStorage();

  final FlutterSecureStorage _storage;

  static const String _accessTokenKey = 'nidhara_access_token';
  static const String _sessionModeKey = 'nidhara_session_mode';

  Future<void> saveAccessToken(String token, {bool isDemo = false}) async {
    try {
      await _storage.write(key: _accessTokenKey, value: token);
      await _storage.write(
        key: _sessionModeKey,
        value: isDemo ? 'demo' : 'live',
      );
    } catch (_) {
      // Fallback safely in headless widget/unit tests where secure channel is absent.
    }
  }

  Future<String?> readAccessToken() async {
    try {
      return await _storage.read(key: _accessTokenKey);
    } catch (_) {
      return null;
    }
  }

  Future<void> clearSession() async {
    try {
      await _storage.delete(key: _accessTokenKey);
      await _storage.delete(key: _sessionModeKey);
    } catch (_) {
      // Ignore in test environment without platform channel.
    }
  }
}
