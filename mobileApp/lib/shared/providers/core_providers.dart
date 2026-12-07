import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../core/config/app_config.dart';
import '../../core/localization/supported_language.dart';
import '../../core/network/api_client.dart';
import '../../core/permissions/permission_service.dart';
import '../../core/storage/preferences_storage.dart';
import '../../core/storage/secure_token_storage.dart';

final preferencesStorageProvider = Provider<PreferencesStorage>((ref) {
  return PreferencesStorage();
});

final secureTokenStorageProvider = Provider<SecureTokenStorage>((ref) {
  return SecureTokenStorage();
});

final permissionServiceProvider = Provider<PermissionService>((ref) {
  return PermissionService();
});

final apiClientProvider = Provider<ApiClient>((ref) {
  return ApiClient(tokenStorage: ref.watch(secureTokenStorageProvider));
});

/// Global connectivity simulation / state flag so offline fallback UI can be
/// exercised reliably even when the live device has or lacks internet.
final isOfflineProvider = NotifierProvider<OfflineNotifier, bool>(
  OfflineNotifier.new,
);

class OfflineNotifier extends Notifier<bool> {
  @override
  bool build() => false;

  void setOffline(bool offline) => state = offline;
}

/// Tracks visit counts per bottom-navigation tab index so StatefulShellRoute
/// tabs can replay entrance animations when entered without replaying on rebuilds.
final tabVisitProvider = NotifierProvider<TabVisitNotifier, Map<int, int>>(
  TabVisitNotifier.new,
);

class TabVisitNotifier extends Notifier<Map<int, int>> {
  @override
  Map<int, int> build() => const <int, int>{0: 1, 1: 0, 2: 0, 3: 0};

  void recordVisit(int index) {
    state = <int, int>{...state, index: (state[index] ?? 0) + 1};
  }
}

/// Manages active language across the whole app and persists selection.
final languageProvider = NotifierProvider<LanguageNotifier, SupportedLanguage>(
  LanguageNotifier.new,
);

class LanguageNotifier extends Notifier<SupportedLanguage> {
  @override
  SupportedLanguage build() => SupportedLanguage.english;

  Future<void> hydrate() async {
    final code = await ref.read(preferencesStorageProvider).getLanguageCode();
    if (code != null) {
      state = SupportedLanguage.fromCode(code);
    }
  }

  Future<void> selectLanguage(SupportedLanguage language) async {
    state = language;
    await ref.read(preferencesStorageProvider).setLanguageCode(language.code);
  }
}

/// Persisted session & onboarding progression flags.
@immutable
class AppSessionState {
  const AppSessionState({
    this.initialized = false,
    this.languageSelected = false,
    this.onboardingCompleted = false,
    this.signedIn = false,
    this.consentCompleted = false,
    this.isDemoMode = true,
    this.autoPlayVoiceResponses = true,
    this.spokenGuidanceEnabled = true,
    this.highContrastMode = false,
    this.phoneMasked,
  });

  final bool initialized;
  final bool languageSelected;
  final bool onboardingCompleted;
  final bool signedIn;
  final bool consentCompleted;
  final bool isDemoMode;
  final bool autoPlayVoiceResponses;
  final bool spokenGuidanceEnabled;
  final bool highContrastMode;
  final String? phoneMasked;

  AppSessionState copyWith({
    bool? initialized,
    bool? languageSelected,
    bool? onboardingCompleted,
    bool? signedIn,
    bool? consentCompleted,
    bool? isDemoMode,
    bool? autoPlayVoiceResponses,
    bool? spokenGuidanceEnabled,
    bool? highContrastMode,
    String? phoneMasked,
  }) {
    return AppSessionState(
      initialized: initialized ?? this.initialized,
      languageSelected: languageSelected ?? this.languageSelected,
      onboardingCompleted: onboardingCompleted ?? this.onboardingCompleted,
      signedIn: signedIn ?? this.signedIn,
      consentCompleted: consentCompleted ?? this.consentCompleted,
      isDemoMode: isDemoMode ?? this.isDemoMode,
      autoPlayVoiceResponses:
          autoPlayVoiceResponses ?? this.autoPlayVoiceResponses,
      spokenGuidanceEnabled:
          spokenGuidanceEnabled ?? this.spokenGuidanceEnabled,
      highContrastMode: highContrastMode ?? this.highContrastMode,
      phoneMasked: phoneMasked ?? this.phoneMasked,
    );
  }
}

final appSessionProvider =
    NotifierProvider<AppSessionNotifier, AppSessionState>(
      AppSessionNotifier.new,
    );

class AppSessionNotifier extends Notifier<AppSessionState> {
  @override
  AppSessionState build() =>
      AppSessionState(isDemoMode: !AppConfig.hasLiveBackend);

  Future<void> initialize() async {
    final prefs = ref.read(preferencesStorageProvider);
    final savedLang = await prefs.getLanguageCode();
    if (savedLang != null) {
      ref
          .read(languageProvider.notifier)
          .selectLanguage(SupportedLanguage.fromCode(savedLang));
    }
    final onboarding = await prefs.isOnboardingCompleted();
    final signedIn = await prefs.isSignedIn();
    final consent = await prefs.isConsentCompleted();
    final autoPlay = await prefs.getAutoPlayAudio();
    final spokenGuidance = await prefs.getSpokenGuidance();

    state = state.copyWith(
      initialized: true,
      languageSelected: savedLang != null,
      onboardingCompleted: onboarding,
      signedIn: signedIn,
      consentCompleted: consent,
      autoPlayVoiceResponses: autoPlay,
      spokenGuidanceEnabled: spokenGuidance,
    );
  }

  Future<void> markLanguageSelected() async {
    state = state.copyWith(languageSelected: true);
  }

  Future<void> completeOnboarding() async {
    await ref.read(preferencesStorageProvider).setOnboardingCompleted(true);
    state = state.copyWith(onboardingCompleted: true);
  }

  Future<void> completeDemoSignIn(String mobileNumber) async {
    final masked = mobileNumber.length >= 4
        ? '******${mobileNumber.substring(mobileNumber.length - 4)}'
        : '******';
    await ref
        .read(secureTokenStorageProvider)
        .saveAccessToken('demo-session-token', isDemo: true);
    await ref.read(preferencesStorageProvider).setSignedIn(true);
    state = state.copyWith(signedIn: true, phoneMasked: masked);
  }

  Future<void> completeConsent() async {
    await ref.read(preferencesStorageProvider).setConsentCompleted(true);
    state = state.copyWith(consentCompleted: true);
  }

  Future<void> setAutoPlayVoice(bool enabled) async {
    await ref.read(preferencesStorageProvider).setAutoPlayAudio(enabled);
    state = state.copyWith(autoPlayVoiceResponses: enabled);
  }

  Future<void> setSpokenGuidance(bool enabled) async {
    await ref.read(preferencesStorageProvider).setSpokenGuidance(enabled);
    state = state.copyWith(spokenGuidanceEnabled: enabled);
  }

  Future<void> setHighContrast(bool enabled) async {
    state = state.copyWith(highContrastMode: enabled);
  }

  Future<void> enterInstantDemoSession() async {
    await ref
        .read(languageProvider.notifier)
        .selectLanguage(SupportedLanguage.tamil);
    await ref.read(preferencesStorageProvider).setOnboardingCompleted(true);
    await ref.read(preferencesStorageProvider).setSignedIn(true);
    await ref.read(preferencesStorageProvider).setConsentCompleted(true);
    await ref
        .read(secureTokenStorageProvider)
        .saveAccessToken('demo-sri-lakshmi-tailoring', isDemo: true);
    state = state.copyWith(
      initialized: true,
      languageSelected: true,
      onboardingCompleted: true,
      signedIn: true,
      consentCompleted: true,
      isDemoMode: true,
      phoneMasked: '******4812',
    );
  }

  Future<void> signOut() async {
    await ref.read(secureTokenStorageProvider).clearSession();
    await ref.read(preferencesStorageProvider).clearAuthOnly();
    state = state.copyWith(signedIn: false, phoneMasked: null);
  }
}
