import 'package:shared_preferences/shared_preferences.dart';

/// Stores non-sensitive user preferences (locale, onboarding completion, audio toggles).
///
/// Never stores bank statements, OTPs, tokens, or raw financial records.
class PreferencesStorage {
  static const String _languageKey = 'nidhara_language_code';
  static const String _onboardingDoneKey = 'nidhara_onboarding_done';
  static const String _consentDoneKey = 'nidhara_consent_done';
  static const String _signedInKey = 'nidhara_signed_in';
  static const String _autoPlayAudioKey = 'nidhara_auto_play_audio';
  static const String _spokenGuidanceKey = 'nidhara_spoken_guidance';
  static const String _consentMapPrefix = 'nidhara_consent_';

  Future<SharedPreferences?> _prefs() async {
    try {
      return await SharedPreferences.getInstance();
    } catch (_) {
      return null;
    }
  }

  Future<String?> getLanguageCode() async {
    final prefs = await _prefs();
    return prefs?.getString(_languageKey);
  }

  Future<void> setLanguageCode(String code) async {
    final prefs = await _prefs();
    await prefs?.setString(_languageKey, code);
  }

  Future<bool> isOnboardingCompleted() async {
    final prefs = await _prefs();
    return prefs?.getBool(_onboardingDoneKey) ?? false;
  }

  Future<void> setOnboardingCompleted(bool value) async {
    final prefs = await _prefs();
    await prefs?.setBool(_onboardingDoneKey, value);
  }

  Future<bool> isSignedIn() async {
    final prefs = await _prefs();
    return prefs?.getBool(_signedInKey) ?? false;
  }

  Future<void> setSignedIn(bool value) async {
    final prefs = await _prefs();
    await prefs?.setBool(_signedInKey, value);
  }

  Future<bool> isConsentCompleted() async {
    final prefs = await _prefs();
    return prefs?.getBool(_consentDoneKey) ?? false;
  }

  Future<void> setConsentCompleted(bool value) async {
    final prefs = await _prefs();
    await prefs?.setBool(_consentDoneKey, value);
  }

  Future<bool> getAutoPlayAudio() async {
    final prefs = await _prefs();
    return prefs?.getBool(_autoPlayAudioKey) ?? true;
  }

  Future<void> setAutoPlayAudio(bool value) async {
    final prefs = await _prefs();
    await prefs?.setBool(_autoPlayAudioKey, value);
  }

  Future<bool> getSpokenGuidance() async {
    final prefs = await _prefs();
    return prefs?.getBool(_spokenGuidanceKey) ?? true;
  }

  Future<void> setSpokenGuidance(bool value) async {
    final prefs = await _prefs();
    await prefs?.setBool(_spokenGuidanceKey, value);
  }

  Future<void> saveConsentFlag(String key, bool granted) async {
    final prefs = await _prefs();
    await prefs?.setBool('$_consentMapPrefix$key', granted);
  }

  Future<bool?> readConsentFlag(String key) async {
    final prefs = await _prefs();
    return prefs?.getBool('$_consentMapPrefix$key');
  }

  Future<void> clearAuthOnly() async {
    final prefs = await _prefs();
    await prefs?.setBool(_signedInKey, false);
  }
}
