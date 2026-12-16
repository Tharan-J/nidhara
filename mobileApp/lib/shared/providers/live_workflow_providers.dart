import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../core/config/app_config.dart';
import 'core_providers.dart';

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
    return res;
  }

  Future<Map<String, dynamic>> fileSamadhaan(String receivableId) async {
    final res = await ref
        .read(nidharaBackendServiceProvider)
        .fileSamadhaan(receivableId: receivableId);
    ref.invalidateSelf();
    return res;
  }
}

/// Pending clarifications from `GET /clarifications/pending/{user_id}` (Live Mode only).
final pendingClarificationsProvider =
    AsyncNotifierProvider<ClarificationsNotifier, List<Map<String, dynamic>>>(
      ClarificationsNotifier.new,
    );

class ClarificationsNotifier extends AsyncNotifier<List<Map<String, dynamic>>> {
  @override
  Future<List<Map<String, dynamic>>> build() async {
    if (ref.watch(appModeProvider).isMock || !AppConfig.hasLiveBackend) {
      return const <Map<String, dynamic>>[];
    }
    final userId = await ref.read(workflowSessionProvider.notifier).ensureSession();
    if (userId == null || userId.isEmpty) return const <Map<String, dynamic>>[];
    return ref
        .read(nidharaBackendServiceProvider)
        .listPendingClarifications(userId: userId);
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
    return res;
  }
}

/// Eligibility assessment via `POST /lsp/query` (Live Mode only).
final lspEligibilityProvider =
    NotifierProvider<LspEligibilityNotifier, AsyncValue<Map<String, dynamic>?>>(
      LspEligibilityNotifier.new,
    );

class LspEligibilityNotifier extends Notifier<AsyncValue<Map<String, dynamic>?>> {
  @override
  AsyncValue<Map<String, dynamic>?> build() => const AsyncValue.data(null);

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
      return res;
    });
  }
}

/// Scheme dossier from `GET /dossier/{user_id}/{scheme_code}` (Live Mode only).
final schemeDossierProvider =
    FutureProvider.family<Map<String, dynamic>?, String>((ref, schemeCode) async {
      if (ref.watch(appModeProvider).isMock || !AppConfig.hasLiveBackend) {
        return null;
      }
      final userId =
          await ref.read(workflowSessionProvider.notifier).ensureSession();
      if (userId == null || userId.isEmpty) {
        throw StateError('No active business user_id for dossier.');
      }
      final sid = ref.read(workflowSessionProvider).sessionId;
      return ref.read(nidharaBackendServiceProvider).getDossier(
            userId: userId,
            schemeCode: schemeCode,
            sessionId: sid.isNotEmpty ? sid : null,
          );
    });
