/// Build-time and runtime configuration for NIDHARA.
///
/// Use `--dart-define=NIDHARA_API_BASE_URL=https://api.example.in` and
/// `--dart-define=NIDHARA_DEMO_MODE=false` when connecting to a live FastAPI
/// backend. No API keys or service secrets are stored in the client app.
abstract final class AppConfig {
  static const String apiBaseUrl = String.fromEnvironment(
    'NIDHARA_API_BASE_URL',
    defaultValue: '',
  );

  static const bool demoModeEnabled = bool.fromEnvironment(
    'NIDHARA_DEMO_MODE',
    defaultValue: true,
  );

  static bool get hasLiveBackend =>
      apiBaseUrl.trim().isNotEmpty && !demoModeEnabled;

  static const Duration connectTimeout = Duration(seconds: 12);
  static const Duration receiveTimeout = Duration(seconds: 25);

  /// Safe file upload boundaries per security requirements.
  static const int maxDocumentSizeBytes = 10 * 1024 * 1024; // 10 MB
  static const Set<String> allowedDocumentExtensions = <String>{
    'pdf',
    'jpg',
    'jpeg',
    'png',
  };
}
