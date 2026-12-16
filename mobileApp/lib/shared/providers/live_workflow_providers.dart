import 'package:dio/dio.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../core/config/app_config.dart';
import '../models/live_models.dart';
import 'core_providers.dart';

/// Persisted business & owner profile (`GET /business/{user_id}`, `PATCH /business/{user_id}`).
final businessProfileLiveProvider =
    AsyncNotifierProvider<BusinessProfileLiveNotifier, BusinessProfileModel?>(
      BusinessProfileLiveNotifier.new,
    );

class BusinessProfileLiveNotifier extends AsyncNotifier<BusinessProfileModel?> {
  @override
  Future<BusinessProfileModel?> build() async {
    if (ref.watch(appModeProvider).isMock || !AppConfig.hasLiveBackend) {
      return null;
    }
    final userId = await ref.read(workflowSessionProvider.notifier).ensureSession();
    if (userId == null || userId.isEmpty) {
      throw StateError('No active business user_id for profile.');
    }
    final raw = await ref
        .read(nidharaBackendServiceProvider)
        .getBusiness(userId: userId);
    return BusinessProfileModel.fromJson(raw);
  }

  Future<BusinessProfileModel> updateProfile(Map<String, dynamic> updates) async {
    final userId = await ref.read(workflowSessionProvider.notifier).ensureSession();
    if (userId == null || userId.isEmpty) {
      throw StateError('No active business user_id to update.');
    }
    final raw = await ref
        .read(nidharaBackendServiceProvider)
        .updateBusiness(userId: userId, updates: updates);
    final updated = BusinessProfileModel.fromJson(raw);
    state = AsyncValue.data(updated);
    ref.invalidate(collectionSessionProvider);
    return updated;
  }
}

/// Collection checklist & deferred processing (`GET /checklist/{user_id}`,
/// `POST /documents/upload`, `POST /collection/{user_id}/complete`).
final collectionSessionProvider =
    AsyncNotifierProvider<CollectionSessionNotifier, CollectionSessionModel?>(
      CollectionSessionNotifier.new,
    );

class CollectionSessionNotifier extends AsyncNotifier<CollectionSessionModel?> {
  bool _isCompleting = false;

  @override
  Future<CollectionSessionModel?> build() async {
    if (ref.watch(appModeProvider).isMock || !AppConfig.hasLiveBackend) {
      return null;
    }
    final userId = await ref.read(workflowSessionProvider.notifier).ensureSession();
    if (userId == null || userId.isEmpty) return null;
    final raw = await ref
        .read(nidharaBackendServiceProvider)
        .getChecklist(userId: userId);
    return CollectionSessionModel.fromJson(raw);
  }

  Future<Map<String, dynamic>> uploadDocument({
    required List<int> bytes,
    required String filename,
    String? caption,
    ProgressCallback? onSendProgress,
    CancelToken? cancelToken,
  }) async {
    final userId = await ref.read(workflowSessionProvider.notifier).ensureSession();
    if (userId == null || userId.isEmpty) {
      throw StateError('No active business user_id for upload.');
    }
    final res = await ref
        .read(nidharaBackendServiceProvider)
        .uploadDocument(
          userId: userId,
          bytes: bytes,
          filename: filename,
          caption: caption,
          onSendProgress: onSendProgress,
          cancelToken: cancelToken,
        );
    if (res['collection'] is Map<String, dynamic>) {
      state = AsyncValue.data(
        CollectionSessionModel.fromJson(res['collection'] as Map<String, dynamic>),
      );
    } else {
      ref.invalidateSelf();
    }
    ref.invalidate(uploadedDocumentsProvider);
    ref.invalidate(businessProfileLiveProvider);
    return res;
  }

  Future<Map<String, dynamic>> completeCollection() async {
    if (_isCompleting) {
      return const <String, dynamic>{'status': 'already_processing'};
    }
    final current = state.value;
    if (current != null && (current.isProcessing || current.isCompleted)) {
      return <String, dynamic>{'status': 'already_${current.status}'};
    }
    final userId = await ref.read(workflowSessionProvider.notifier).ensureSession();
    if (userId == null || userId.isEmpty) {
      throw StateError('No active business user_id for collection completion.');
    }
    _isCompleting = true;
    try {
      final res = await ref
          .read(nidharaBackendServiceProvider)
          .completeCollection(userId: userId);
      final wfId = res['workflow_id']?.toString();
      if (wfId != null && wfId.isNotEmpty) {
        ref.read(workflowSessionProvider.notifier).updateIds(workflowId: wfId);
      }
      ref.invalidateSelf();
      ref.invalidate(uploadedDocumentsProvider);
      ref.invalidate(biSummaryProvider);
      ref.invalidate(receivablesProvider);
      ref.invalidate(pendingClarificationsProvider);
      return res;
    } finally {
      _isCompleting = false;
    }
  }
}

/// Persisted uploaded documents (`GET /documents/{user_id}`).
final uploadedDocumentsProvider =
    FutureProvider<List<UploadedDocumentModel>>((ref) async {
      if (ref.watch(appModeProvider).isMock || !AppConfig.hasLiveBackend) {
        return const <UploadedDocumentModel>[];
      }
      final userId = await ref.read(workflowSessionProvider.notifier).ensureSession();
      if (userId == null || userId.isEmpty) return const <UploadedDocumentModel>[];
      final raw = await ref
          .read(nidharaBackendServiceProvider)
          .listDocuments(userId: userId);
      return raw.map(UploadedDocumentModel.fromJson).toList();
    });

/// Active period filter for BI screens (`all_time`, `this_week`, `this_month`, `last_month`, `this_fy`).
final biPeriodFilterProvider =
    NotifierProvider<BiPeriodFilterNotifier, String>(BiPeriodFilterNotifier.new);

class BiPeriodFilterNotifier extends Notifier<String> {
  @override
  String build() => 'all_time';

  void setPeriod(String period) {
    state = period;
  }
}

/// Complete deterministic Business Intelligence summary (`GET /bi/{user_id}`).
final biSummaryProvider =
    FutureProvider<BusinessIntelligenceSummaryModel?>((ref) async {
      if (ref.watch(appModeProvider).isMock || !AppConfig.hasLiveBackend) {
        return null;
      }
      final period = ref.watch(biPeriodFilterProvider);
      final userId = await ref.read(workflowSessionProvider.notifier).ensureSession();
      if (userId == null || userId.isEmpty) {
        throw StateError('No active business user_id for Business Intelligence.');
      }
      final raw = await ref
          .read(nidharaBackendServiceProvider)
          .getBusinessIntelligence(userId: userId, period: period);
      return BusinessIntelligenceSummaryModel.fromJson(raw);
    });

/// Scheme catalogue (`GET /schemes`) — browsing does NOT activate LSP.
final schemesLiveProvider =
    FutureProvider<List<SchemeInformationModel>>((ref) async {
      if (ref.watch(appModeProvider).isMock || !AppConfig.hasLiveBackend) {
        return const <SchemeInformationModel>[];
      }
      final raw = await ref.read(nidharaBackendServiceProvider).listSchemes();
      return raw.map(SchemeInformationModel.fromJson).toList();
    });

/// Weekly insight from `GET /insight/weekly/{user_id}` (Live Mode only).
final weeklyInsightProvider = FutureProvider<Map<String, dynamic>?>((ref) async {
  if (ref.watch(appModeProvider).isMock || !AppConfig.hasLiveBackend) {
    return null;
  }
  final userId = await ref.read(workflowSessionProvider.notifier).ensureSession();
  if (userId == null || userId.isEmpty) {
    throw StateError('No active business user_id for weekly insight.');
  }
  return ref.read(nidharaBackendServiceProvider).getWeeklyInsight(userId: userId);
});

/// Receivables state from `GET /receivables/{user_id}` (Live Mode only).
final receivablesProvider =
    AsyncNotifierProvider<ReceivablesNotifier, List<Map<String, dynamic>>>(
      ReceivablesNotifier.new,
    );

class ReceivablesNotifier extends AsyncNotifier<List<Map<String, dynamic>>> {
  @override
  Future<List<Map<String, dynamic>>> build() async {
    if (ref.watch(appModeProvider).isMock || !AppConfig.hasLiveBackend) {
      return const <Map<String, dynamic>>[];
    }
    final userId = await ref.read(workflowSessionProvider.notifier).ensureSession();
    if (userId == null || userId.isEmpty) return const <Map<String, dynamic>>[];
    return ref.read(nidharaBackendServiceProvider).listReceivables(userId: userId);
  }

  Future<Map<String, dynamic>> sendReminder(String receivableId) async {
    final res = await ref
        .read(nidharaBackendServiceProvider)
        .sendReceivableReminder(receivableId: receivableId);
    ref.invalidateSelf();
    ref.invalidate(biSummaryProvider);
    return res;
  }

  Future<Map<String, dynamic>> fileSamadhaan(String receivableId) async {
    final res = await ref
        .read(nidharaBackendServiceProvider)
        .fileSamadhaan(receivableId: receivableId);
    ref.invalidateSelf();
    ref.invalidate(biSummaryProvider);
    return res;
  }
}

/// Pending clarifications from `GET /clarifications/pending/{user_id}` (Live Mode only).
final pendingClarificationsProvider =
    AsyncNotifierProvider<ClarificationsNotifier, List<ClarificationRequestModel>>(
      ClarificationsNotifier.new,
    );

class ClarificationsNotifier extends AsyncNotifier<List<ClarificationRequestModel>> {
  @override
  Future<List<ClarificationRequestModel>> build() async {
    if (ref.watch(appModeProvider).isMock || !AppConfig.hasLiveBackend) {
      return const <ClarificationRequestModel>[];
    }
    final userId = await ref.read(workflowSessionProvider.notifier).ensureSession();
    if (userId == null || userId.isEmpty) return const <ClarificationRequestModel>[];
    final raw = await ref
        .read(nidharaBackendServiceProvider)
        .listPendingClarifications(userId: userId);
    return raw.map(ClarificationRequestModel.fromJson).toList();
  }

  Future<Map<String, dynamic>> answer({
    required String exchangeId,
    required String ownerResponse,
    double? correctedAmount,
    bool supportingPhotoProvided = false,
  }) async {
    final res = await ref
        .read(nidharaBackendServiceProvider)
        .answerClarification(
          exchangeId: exchangeId,
          ownerResponse: ownerResponse,
          correctedAmount: correctedAmount,
          supportingPhotoProvided: supportingPhotoProvided,
        );
    ref.invalidateSelf();
    ref.invalidate(collectionSessionProvider);
    ref.invalidate(biSummaryProvider);
    return res;
  }
}

/// Eligibility assessment via `POST /lsp/query` (Live Mode only, explicit user intent).
final lspEligibilityProvider =
    NotifierProvider<LspEligibilityNotifier, AsyncValue<LoanAssessmentModel?>>(
      LspEligibilityNotifier.new,
    );

class LspEligibilityNotifier extends Notifier<AsyncValue<LoanAssessmentModel?>> {
  @override
  AsyncValue<LoanAssessmentModel?> build() => const AsyncValue.data(null);

  Future<void> evaluate({
    required String statedPurpose,
    double? requestedAmount,
  }) async {
    if (ref.read(appModeProvider).isMock || !AppConfig.hasLiveBackend) return;
    state = const AsyncValue.loading();
    state = await AsyncValue.guard(() async {
      final userId =
          await ref.read(workflowSessionProvider.notifier).ensureSession();
      if (userId == null || userId.isEmpty) {
        throw StateError('No active business user_id for LSP query.');
      }
      final sid = ref.read(workflowSessionProvider).sessionId;
      final res = await ref.read(nidharaBackendServiceProvider).queryLsp(
            userId: userId,
            statedPurpose: statedPurpose,
            requestedAmount: requestedAmount,
            sessionId: sid.isNotEmpty ? sid : null,
          );
      final returnedSid = res['session_id'];
      if (returnedSid is String && returnedSid.isNotEmpty) {
        ref.read(workflowSessionProvider.notifier).updateIds(sessionId: returnedSid);
      }
      return LoanAssessmentModel.fromJson(res);
    });
  }
}

/// Scheme dossier from `GET /dossier/{user_id}/{scheme_code}` (Live Mode only, explicit action).
final schemeDossierProvider =
    NotifierProvider<SchemeDossierNotifier, AsyncValue<LoanDossierModel?>>(
      SchemeDossierNotifier.new,
    );

class SchemeDossierNotifier extends Notifier<AsyncValue<LoanDossierModel?>> {
  @override
  AsyncValue<LoanDossierModel?> build() => const AsyncValue.data(null);

  Future<void> generate({
    required String schemeCode,
    String statedPurpose = 'working capital or business growth',
    double? requestedAmount,
  }) async {
    if (ref.read(appModeProvider).isMock || !AppConfig.hasLiveBackend) return;
    state = const AsyncValue.loading();
    state = await AsyncValue.guard(() async {
      final userId =
          await ref.read(workflowSessionProvider.notifier).ensureSession();
      if (userId == null || userId.isEmpty) {
        throw StateError('No active business user_id for dossier.');
      }
      final sid = ref.read(workflowSessionProvider).sessionId;
      final raw = await ref.read(nidharaBackendServiceProvider).getDossier(
            userId: userId,
            schemeCode: schemeCode,
            statedPurpose: statedPurpose,
            requestedAmount: requestedAmount,
            sessionId: sid.isNotEmpty ? sid : null,
          );
      return LoanDossierModel.fromJson(raw);
    });
  }
}
