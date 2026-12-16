import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../core/config/app_config.dart';
import '../../core/config/app_mode.dart';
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

/// Centralized application mode provider (`AppMode.live` vs `AppMode.mock`).
final appModeProvider = NotifierProvider<AppModeNotifier, AppMode>(
  AppModeNotifier.new,
);

class AppModeNotifier extends Notifier<AppMode> {
  @override
  AppMode build() => AppConfig.demoModeEnabled ? AppMode.mock : AppMode.live;

  Future<void> hydrate() async {
    final saved = await ref.read(preferencesStorageProvider).getAppMode();
    if (saved != null) {
      state = AppMode.fromStorage(saved);
    } else {
      state = AppConfig.demoModeEnabled ? AppMode.mock : AppMode.live;
    }
  }

  Future<void> setMode(AppMode mode) async {
    if (state == mode) return;
    state = mode;
    await ref.read(preferencesStorageProvider).setAppMode(mode.name);
    ref.read(appSessionProvider.notifier).setDemoMode(mode.isMock);
    if (mode.isMock) {
      ref.read(workflowSessionProvider.notifier).reset();
    } else {
      await ref.read(workflowSessionProvider.notifier).restoreFromStorage();
    }
  }
}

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
    this.languageSelected = true,
    this.onboardingCompleted = false,
    this.signedIn = false,
    this.consentCompleted = false,
    this.isDemoMode = false,
    this.autoPlayVoiceResponses = true,
    this.spokenGuidanceEnabled = true,
    this.highContrastMode = false,
    this.phoneMasked,
    this.ownerName,
    this.ownerGender,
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
  final String? ownerName;
  final String? ownerGender;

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
    String? ownerName,
    String? ownerGender,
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
      ownerName: ownerName ?? this.ownerName,
      ownerGender: ownerGender ?? this.ownerGender,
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
    await ref.read(appModeProvider.notifier).hydrate();
    final isMock = ref.read(appModeProvider).isMock;
    final onboarding = await prefs.isOnboardingCompleted();
    final signedIn = await prefs.isSignedIn();
    final consent = await prefs.isConsentCompleted();
    final autoPlay = await prefs.getAutoPlayAudio();
    final spokenGuidance = await prefs.getSpokenGuidance();
    final savedName = await prefs.getUserName();
    final savedGender = await prefs.getGender();

    AppLogger.info('INIT', 'AUTH_STATE_RESTORED signedIn=$signedIn');
    AppLogger.info('INIT', 'CONSENT_STATE_RESTORED consent=$consent');

    if (!isMock && AppConfig.hasLiveBackend && signedIn && consent) {
      await ref.read(workflowSessionProvider.notifier).restoreFromStorage();
    }

    state = state.copyWith(
      initialized: true,
      languageSelected: true,
      onboardingCompleted: onboarding,
      signedIn: signedIn,
      consentCompleted: consent,
      autoPlayVoiceResponses: autoPlay,
      spokenGuidanceEnabled: spokenGuidance,
      ownerName: savedName,
      ownerGender: savedGender,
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

  void setDemoMode(bool isDemo) {
    state = state.copyWith(isDemoMode: isDemo);
  }

  Future<void> completeOnboarding({String? name, String? gender}) async {
    final prefs = ref.read(preferencesStorageProvider);
    await prefs.setOnboardingCompleted(true);
    state = state.copyWith(
      onboardingCompleted: true,
      ownerName: name ?? state.ownerName,
      ownerGender: gender ?? state.ownerGender,
    );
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

  /// Restores previously persisted `businessId` (`user_id` UUID) and `sessionId`
  /// from PreferencesStorage in Live Mode.
  Future<bool> restoreFromStorage() async {
    if (ref.read(appModeProvider).isMock || !AppConfig.hasLiveBackend) {
      return false;
    }
    AppLogger.info('RESTORE', 'RESTORE_SESSION_STARTED');
    final prefs = ref.read(preferencesStorageProvider);
    final savedBusinessId = await prefs.getBusinessId();
    final savedSessionId = await prefs.getSessionId();
    if (savedBusinessId == null || savedBusinessId.isEmpty) return false;
    AppLogger.info('RESTORE', 'STORED_USER_ID_FOUND');
    state = state.copyWith(
      businessId: savedBusinessId,
      sessionId: savedSessionId ?? '',
      intakeStatus: 'ACTIVE',
      isLoading: false,
    );
    return true;
  }

  /// Resumes a local session ID in Live Mode.
  Future<bool> resumeSession(String sessionId) async {
    if (ref.read(appModeProvider).isMock ||
        !AppConfig.hasLiveBackend ||
        sessionId.trim().isEmpty) {
      return false;
    }
    state = state.copyWith(sessionId: sessionId.trim(), isLoading: false);
    await ref.read(preferencesStorageProvider).setSessionId(sessionId.trim());
    return true;
  }

  /// Ensures a canonical PostgreSQL UUID `user_id` exists via `POST /business`
  /// in Live Mode. Returns `businessId` (`user_id`) or `null` on failure.
  Future<String?> ensureSession({
    String? businessId,
    String? businessName,
    String? ownerName,
    String? ownerGender,
    String? preferredLanguage,
    String? sector,
    String? address,
    String? phone,
    String? panNumber,
    String? udyamNumber,
    double? annualTurnoverInr,
  }) {
    if (ref.read(appModeProvider).isMock || !AppConfig.hasLiveBackend) {
      return Future<String?>.value(null);
    }
    if (state.businessId.isNotEmpty) {
      return Future<String?>.value(state.businessId);
    }
    return _inFlightEnsure ??= _doEnsureSession(
      businessId: businessId,
      businessName: businessName,
      ownerName: ownerName,
      ownerGender: ownerGender,
      preferredLanguage: preferredLanguage,
      sector: sector,
      address: address,
      phone: phone,
      panNumber: panNumber,
      udyamNumber: udyamNumber,
      annualTurnoverInr: annualTurnoverInr,
    ).whenComplete(() => _inFlightEnsure = null);
  }

  Future<String?> _doEnsureSession({
    String? businessId,
    String? businessName,
    String? ownerName,
    String? ownerGender,
    String? preferredLanguage,
    String? sector,
    String? address,
    String? phone,
    String? panNumber,
    String? udyamNumber,
    double? annualTurnoverInr,
  }) async {
    final restored = await restoreFromStorage();
    if (restored && state.businessId.isNotEmpty) {
      return state.businessId;
    }

    final prefs = ref.read(preferencesStorageProvider);
    final resolvedOwnerName =
        ownerName ??
        ref.read(appSessionProvider).ownerName ??
        await prefs.getUserName();
    final resolvedBusinessName =
        (businessName != null && businessName.trim().isNotEmpty)
        ? businessName.trim()
        : (resolvedOwnerName ?? 'MSME Business');
    final resolvedSector = (sector != null && sector.trim().isNotEmpty)
        ? sector.trim()
        : 'general';
    final resolvedLang =
        preferredLanguage ??
        ref.read(languageProvider).code;
    final resolvedGender = ownerGender ?? await prefs.getGender();

    state = state.copyWith(isLoading: true, errorMessage: null);
    try {
      final res = await ref
          .read(nidharaBackendServiceProvider)
          .createBusiness(
            userId: (businessId != null && businessId.isNotEmpty)
                ? businessId
                : null,
            name: resolvedBusinessName,
            sector: resolvedSector,
            ownerName: resolvedOwnerName,
            ownerGender: resolvedGender,
            preferredLanguage: resolvedLang,
            address: address,
            phone: phone,
            panNumber: panNumber,
            udyamNumber: udyamNumber,
            annualTurnoverInr: annualTurnoverInr,
          );
      final uid = (res['user_id'] ?? '').toString();
      await _persistIds(
        sessionId: state.sessionId,
        businessId: uid,
        workflowId: state.workflowId,
      );
      state = state.copyWith(
        businessId: uid,
        intakeStatus: 'ACTIVE',
        isLoading: false,
      );
      return uid.isNotEmpty ? uid : null;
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
    final nextBid = businessId ?? state.businessId;
    final nextSid = sessionId ?? state.sessionId;
    final nextWid = workflowId ?? state.workflowId;
    _persistIds(sessionId: nextSid, businessId: nextBid, workflowId: nextWid);
    state = state.copyWith(
      businessId: nextBid,
      sessionId: nextSid,
      workflowId: nextWid,
      verificationId: verificationId ?? state.verificationId,
      caseId: caseId ?? state.caseId,
      intakeStatus: intakeStatus ?? state.intakeStatus,
    );
  }

  Future<void> submitIntake() async {
    if (ref.read(appModeProvider).isMock ||
        !AppConfig.hasLiveBackend ||
        state.businessId.isEmpty) {
      return;
    }
    if (state.isLoading || state.intakeStatus == 'SUBMITTED') return;
    state = state.copyWith(isLoading: true, errorMessage: null);
    try {
      final res = await ref
          .read(nidharaBackendServiceProvider)
          .queryLsp(
            userId: state.businessId,
            statedPurpose: 'working capital or business growth',
            sessionId: state.sessionId.isNotEmpty ? state.sessionId : null,
          );
      final sid = (res['session_id'] ?? state.sessionId).toString();
      await _persistIds(
        sessionId: sid,
        businessId: state.businessId,
        workflowId: state.workflowId,
      );
      state = state.copyWith(
        sessionId: sid,
        intakeStatus: 'SUBMITTED',
        isLoading: false,
      );
    } catch (e) {
      state = state.copyWith(isLoading: false, errorMessage: e.toString());
    }
  }

  Future<void> activatePresetBusiness(String presetUserId) async {
    await _persistIds(
      sessionId: '',
      businessId: presetUserId,
      workflowId: '',
    );
    state = state.copyWith(
      businessId: presetUserId,
      sessionId: '',
      workflowId: '',
      intakeStatus: 'ACTIVE',
      isLoading: false,
      errorMessage: null,
    );
  }

  void reset() {
    state = const WorkflowSessionState();
  }
}
