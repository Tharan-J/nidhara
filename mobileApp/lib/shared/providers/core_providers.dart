import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../core/config/app_config.dart';
import '../../core/localization/supported_language.dart';
import '../../core/logging/app_logger.dart';
import '../../core/network/api_client.dart';
import '../../core/network/nidhara_backend_service.dart';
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

final nidharaBackendServiceProvider = Provider<NidharaBackendService>((ref) {
  return NidharaBackendService(apiClient: ref.watch(apiClientProvider));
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
    this.isDemoMode = false,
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
  bool _isInitializing = false;

  @override
  AppSessionState build() => const AppSessionState(isDemoMode: false);

  Future<void> initialize() async {
    if (state.initialized || _isInitializing) return;
    _isInitializing = true;
    try {
      AppLogger.info('INIT', 'APP_INITIALIZE_STARTED');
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

    AppLogger.info('INIT', 'AUTH_STATE_RESTORED signedIn=$signedIn');
    AppLogger.info('INIT', 'CONSENT_STATE_RESTORED consent=$consent');

    if (AppConfig.hasLiveBackend && signedIn && consent) {
      await ref.read(workflowSessionProvider.notifier).restoreFromStorage();
    }

    state = state.copyWith(
      initialized: true,
      languageSelected: savedLang != null,
      onboardingCompleted: onboarding,
      signedIn: signedIn,
      consentCompleted: consent,
      autoPlayVoiceResponses: autoPlay,
      spokenGuidanceEnabled: spokenGuidance,
    );
    } finally {
      _isInitializing = false;
    }
  }

  Future<void> markLanguageSelected() async {
    final currentLang = ref.read(languageProvider);
    await ref
        .read(preferencesStorageProvider)
        .setLanguageCode(currentLang.code);
    state = state.copyWith(languageSelected: true);
  }

  Future<void> completeOnboarding() async {
    await ref.read(preferencesStorageProvider).setOnboardingCompleted(true);
    state = state.copyWith(onboardingCompleted: true);
  }

  Future<void> completeSignIn(String mobileNumber) async {
    final masked = mobileNumber.length >= 4
        ? '******${mobileNumber.substring(mobileNumber.length - 4)}'
        : '******';
    await ref
        .read(secureTokenStorageProvider)
        .saveAccessToken('nidhara-session-token', isDemo: false);
    await ref.read(preferencesStorageProvider).setSignedIn(true);
    state = state.copyWith(signedIn: true, phoneMasked: masked, isDemoMode: false);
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

  Future<void> signOut() async {
    await ref.read(secureTokenStorageProvider).clearSession();
    await ref.read(preferencesStorageProvider).clearAuthOnly();
    await ref.read(preferencesStorageProvider).clearWorkflowSession();
    ref.read(workflowSessionProvider.notifier).reset();
    state = state.copyWith(signedIn: false, phoneMasked: null);
  }
}

/// Holds active backend workflow identifiers for the 4-agent pipeline:
/// Intake -> Evidence -> Verification -> Case.
@immutable
class WorkflowSessionState {
  const WorkflowSessionState({
    this.businessId = '',
    this.sessionId = '',
    this.workflowId = '',
    this.verificationId = '',
    this.caseId = '',
    this.intakeStatus = '',
    this.isLoading = false,
    this.errorMessage,
  });

  final String businessId;
  final String sessionId;
  final String workflowId;
  final String verificationId;
  final String caseId;
  final String intakeStatus;
  final bool isLoading;
  final String? errorMessage;

  bool get hasActiveSession => sessionId.isNotEmpty;

  WorkflowSessionState copyWith({
    String? businessId,
    String? sessionId,
    String? workflowId,
    String? verificationId,
    String? caseId,
    String? intakeStatus,
    bool? isLoading,
    String? errorMessage,
  }) {
    return WorkflowSessionState(
      businessId: businessId ?? this.businessId,
      sessionId: sessionId ?? this.sessionId,
      workflowId: workflowId ?? this.workflowId,
      verificationId: verificationId ?? this.verificationId,
      caseId: caseId ?? this.caseId,
      intakeStatus: intakeStatus ?? this.intakeStatus,
      isLoading: isLoading ?? this.isLoading,
      errorMessage: errorMessage,
    );
  }
}

final workflowSessionProvider =
    NotifierProvider<WorkflowSessionNotifier, WorkflowSessionState>(
      WorkflowSessionNotifier.new,
    );

class WorkflowSessionNotifier extends Notifier<WorkflowSessionState> {
  Future<String?>? _inFlightEnsure;

  @override
  WorkflowSessionState build() => const WorkflowSessionState();

  /// Persists session identifiers to PreferencesStorage.
  Future<void> _persistIds({
    required String sessionId,
    required String businessId,
    required String workflowId,
  }) async {
    final prefs = ref.read(preferencesStorageProvider);
    if (sessionId.isNotEmpty) await prefs.setSessionId(sessionId);
    if (businessId.isNotEmpty) await prefs.setBusinessId(businessId);
    if (workflowId.isNotEmpty) await prefs.setWorkflowId(workflowId);
  }

  /// Restores a previously persisted session from PreferencesStorage and
  /// validates it against GET /api/v1/intake/sessions/{sessionId}.
  Future<bool> restoreFromStorage() async {
    if (!AppConfig.hasLiveBackend) return false;
    AppLogger.info('RESTORE', 'RESTORE_SESSION_STARTED');
    final prefs = ref.read(preferencesStorageProvider);
    final savedSessionId = await prefs.getSessionId();
    if (savedSessionId == null || savedSessionId.isEmpty) return false;
    AppLogger.info('RESTORE', 'STORED_SESSION_FOUND');
    return resumeSession(savedSessionId);
  }

  /// Validates and resumes an existing backend session by ID without creating
  /// a new session or making AI calls.
  Future<bool> resumeSession(String sessionId) async {
    if (!AppConfig.hasLiveBackend || sessionId.trim().isEmpty) return false;
    final trimmed = sessionId.trim();
    state = state.copyWith(isLoading: true, errorMessage: null);
    try {
      AppLogger.info('RESTORE', 'BACKEND_SESSION_FETCH_STARTED');
      final res = await ref
          .read(nidharaBackendServiceProvider)
          .getIntakeSession(sessionId: trimmed, includeHistory: false);
      AppLogger.info('RESTORE', 'BACKEND_SESSION_FETCH_SUCCEEDED');
      final sid = (res['session_id'] ?? trimmed).toString();
      final bid = (res['business_id'] ?? '').toString();
      final wid = (res['workflow_id'] ?? '').toString();
      final status = (res['status'] ?? 'ACTIVE').toString();
      await _persistIds(sessionId: sid, businessId: bid, workflowId: wid);
      state = state.copyWith(
        businessId: bid,
        sessionId: sid,
        workflowId: wid,
        intakeStatus: status,
        isLoading: false,
      );
      return true;
    } catch (e) {
      AppLogger.warn('RESTORE', 'RESTORE_SESSION_FAILED');
      await ref.read(preferencesStorageProvider).clearWorkflowSession();
      state = state.copyWith(isLoading: false, errorMessage: e.toString());
      return false;
    }
  }

  /// Creates an intake session on the live backend if one is not yet active.
  /// Concurrent calls share the same in-flight future to prevent duplicates.
  Future<String?> ensureSession({String? businessId}) {
    if (!AppConfig.hasLiveBackend) return Future<String?>.value(null);
    if (state.sessionId.isNotEmpty) {
      return Future<String?>.value(state.sessionId);
    }
    return _inFlightEnsure ??= _doEnsureSession(businessId: businessId)
        .whenComplete(() => _inFlightEnsure = null);
  }

  Future<String?> _doEnsureSession({String? businessId}) async {
    final restored = await restoreFromStorage();
    if (restored && state.sessionId.isNotEmpty) {
      return state.sessionId;
    }

    final resolvedBusinessId = (businessId != null && businessId.isNotEmpty)
        ? businessId
        : (state.businessId.isNotEmpty
              ? state.businessId
              : 'biz-mobile-${DateTime.now().millisecondsSinceEpoch}');
    final lang = ref.read(languageProvider).bcp47Code;

    state = state.copyWith(isLoading: true, errorMessage: null);
    try {
      final res = await ref
          .read(nidharaBackendServiceProvider)
          .createIntakeSession(
            businessId: resolvedBusinessId,
            preferredLanguage: lang,
          );
      final sid = (res['session_id'] ?? res['id'] ?? '').toString();
      final wid = (res['workflow_id'] ?? '').toString();
      final status = (res['status'] ?? 'ACTIVE').toString();
      await _persistIds(
        sessionId: sid,
        businessId: resolvedBusinessId,
        workflowId: wid,
      );
      state = state.copyWith(
        businessId: resolvedBusinessId,
        sessionId: sid,
        workflowId: wid.isNotEmpty ? wid : state.workflowId,
        intakeStatus: status,
        isLoading: false,
      );
      return sid.isNotEmpty ? sid : null;
    } catch (e) {
      state = state.copyWith(isLoading: false, errorMessage: e.toString());
      return null;
    }
  }

  void updateIds({
    String? businessId,
    String? sessionId,
    String? workflowId,
    String? verificationId,
    String? caseId,
    String? intakeStatus,
  }) {
    state = state.copyWith(
      businessId: businessId ?? state.businessId,
      sessionId: sessionId ?? state.sessionId,
      workflowId: workflowId ?? state.workflowId,
      verificationId: verificationId ?? state.verificationId,
      caseId: caseId ?? state.caseId,
      intakeStatus: intakeStatus ?? state.intakeStatus,
    );
  }

  Future<void> submitIntake() async {
    if (!AppConfig.hasLiveBackend || state.sessionId.isEmpty) return;
    if (state.isLoading || state.intakeStatus == 'SUBMITTED') return;
    state = state.copyWith(isLoading: true, errorMessage: null);
    try {
      final res = await ref
          .read(nidharaBackendServiceProvider)
          .submitIntakeSession(sessionId: state.sessionId);
      final wid = (res['workflow_id'] ?? state.workflowId).toString();
      final status = (res['status'] ?? 'SUBMITTED').toString();
      state = state.copyWith(
        workflowId: wid,
        intakeStatus: status,
        isLoading: false,
      );
    } catch (e) {
      state = state.copyWith(isLoading: false, errorMessage: e.toString());
    }
  }

  void reset() {
    state = const WorkflowSessionState();
  }
}
