import 'package:flutter/foundation.dart';

/// Build-time and runtime configuration for NIDHARA.
///
/// Use `--dart-define=NIDHARA_API_BASE_URL=https://api.example.in` and
/// `--dart-define=NIDHARA_DEMO_MODE=false` when connecting to a live FastAPI
/// backend. No API keys or service secrets are stored in the client app.
abstract final class AppConfig {
  static const String _rawApiBaseUrl = String.fromEnvironment(
    'NIDHARA_API_BASE_URL',
    defaultValue: '',
  );

  static const bool demoModeEnabled = bool.fromEnvironment(
    'NIDHARA_DEMO_MODE',
    defaultValue: false,
  );

  /// Optional development-only gateway headers (only sent when explicitly
  /// provided via `--dart-define`).
  static const String devSubjectId = String.fromEnvironment(
    'NIDHARA_SUBJECT_ID',
    defaultValue: '',
  );

  static const String devRole = String.fromEnvironment(
    'NIDHARA_ROLE',
    defaultValue: '',
  );

  static const String devBusinessIds = String.fromEnvironment(
    'NIDHARA_BUSINESS_IDS',
    defaultValue: '',
  );

  /// Resolved backend base URL:
  /// 1. Explicit `--dart-define=NIDHARA_API_BASE_URL=...` if non-empty.
  /// 2. Defaults to `http://127.0.0.1:8000` on Web/Desktop and `http://10.0.2.2:8000` on
  ///    Android Emulator.
  static String get apiBaseUrl {
    final trimmed = _rawApiBaseUrl.trim();
    if (trimmed.isNotEmpty) {
      return trimmed.endsWith('/')
          ? trimmed.substring(0, trimmed.length - 1)
          : trimmed;
    }
    if (demoModeEnabled) return '';
    if (kIsWeb) return 'http://127.0.0.1:8000';
    if (defaultTargetPlatform == TargetPlatform.android) {
      return 'http://10.0.2.2:8000';
    }
    return 'http://127.0.0.1:8000';
  }

  static bool get hasLiveBackend => apiBaseUrl.trim().isNotEmpty;

  /// Seeded PostgreSQL business UUID for Lakshmi Tailoring & Boutique
  /// (`backend/tests/data/*.pdf`).
  static const String lakshmiDemoUserId =
      '11111111-1111-4111-8111-111111111101';

  static const Duration connectTimeout = Duration(seconds: 12);
  static const Duration receiveTimeout = Duration(seconds: 25);
  static const Duration longReceiveTimeout = Duration(seconds: 90);

  /// Safe file upload boundaries per security requirements.
  static const int maxDocumentSizeBytes = 10 * 1024 * 1024; // 10 MB
  static const Set<String> allowedDocumentExtensions = <String>{
    'pdf',
    'jpg',
    'jpeg',
    'png',
  };
}
