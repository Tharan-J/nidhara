import 'package:flutter/foundation.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/errors/app_failure.dart';
import '../../../shared/providers/core_providers.dart';

@immutable
class ApplicationApprovalDraft {
  const ApplicationApprovalDraft({
    required this.selectedSchemeName,
    required this.recipientName,
    required this.purpose,
    required this.includedDocuments,
    required this.includedFinancialHighlights,
    required this.explicitConsentConfirmed,
  });

  final String selectedSchemeName;
  final String recipientName;
  final String purpose;
  final List<String> includedDocuments;
  final List<String> includedFinancialHighlights;
  final bool explicitConsentConfirmed;
}

@immutable
class DossierVersionItem {
  const DossierVersionItem({
    required this.versionId,
    required this.versionLabel,
    required this.generatedAtIso,
    required this.stage,
    required this.supportedRevenueFloorInr,
    required this.declaredRevenueInr,
    required this.matchedSchemeName,
    required this.documentCount,
    this.pdfUrl,
  });

  final String versionId;
  final String versionLabel;
  final String generatedAtIso;
  final String stage;
  final double supportedRevenueFloorInr;
  final double declaredRevenueInr;
  final String matchedSchemeName;
  final int documentCount;
  final String? pdfUrl;

  factory DossierVersionItem.fromJson(Map<String, dynamic> json) {
    return DossierVersionItem(
      versionId: json['version_id'] as String? ?? json['case_id'] as String? ?? 'v1',
      versionLabel: json['version_label'] as String? ?? 'Initial Assessment Dossier',
      generatedAtIso: json['generated_at'] as String? ?? json['updated_at'] as String? ?? DateTime.now().toIso8601String(),
      stage: json['stage'] as String? ?? 'Initial Assessment',
      supportedRevenueFloorInr: (json['supported_revenue_floor_inr'] as num?)?.toDouble() ?? 0,
      declaredRevenueInr: (json['declared_revenue_inr'] as num?)?.toDouble() ?? 0,
      matchedSchemeName: json['matched_scheme_name'] as String? ?? 'PMMY MUDRA',
      documentCount: json['document_count'] as int? ?? 0,
      pdfUrl: json['pdf_url'] as String?,
    );
  }
}

@immutable
class DossierLifecycleState {
  const DossierLifecycleState({
    this.latestDossier,
    this.versionHistory = const <DossierVersionItem>[],
    this.isLoading = false,
    this.errorMessage,
  });

  final DossierVersionItem? latestDossier;
  final List<DossierVersionItem> versionHistory;
  final bool isLoading;
  final String? errorMessage;

  DossierLifecycleState copyWith({
    DossierVersionItem? latestDossier,
    List<DossierVersionItem>? versionHistory,
    bool? isLoading,
    String? errorMessage,
    bool clearError = false,
  }) {
    return DossierLifecycleState(
      latestDossier: latestDossier ?? this.latestDossier,
      versionHistory: versionHistory ?? this.versionHistory,
      isLoading: isLoading ?? this.isLoading,
      errorMessage: clearError ? null : (errorMessage ?? this.errorMessage),
    );
  }
}

final dossierLifecycleProvider =
    NotifierProvider<DossierLifecycleNotifier, DossierLifecycleState>(
      DossierLifecycleNotifier.new,
    );

class DossierLifecycleNotifier extends Notifier<DossierLifecycleState> {
  @override
  DossierLifecycleState build() {
    ref.listen<WorkflowSessionState>(workflowSessionProvider, (prev, next) {
      if (next.caseId.isNotEmpty && prev?.caseId != next.caseId) {
        fetchLatestDossier(next.caseId);
      }
    });
    final caseId = ref.read(workflowSessionProvider).caseId;
    if (caseId.isNotEmpty) {
      Future<void>.microtask(() => fetchLatestDossier(caseId));
    }
    return const DossierLifecycleState();
  }

  Future<void> fetchLatestDossier(String caseId) async {
    state = state.copyWith(isLoading: true, clearError: true);
    try {
      final backend = ref.read(nidharaBackendServiceProvider);
      final res = await backend.getCaseDossier(caseId: caseId);
      final item = DossierVersionItem.fromJson(res);

      final updatedHistory = <DossierVersionItem>[
        item,
        ...state.versionHistory.where((v) => v.versionId != item.versionId),
      ];

      state = state.copyWith(
        latestDossier: item,
        versionHistory: updatedHistory,
        isLoading: false,
      );
    } on AppFailure catch (e) {
      state = state.copyWith(isLoading: false, errorMessage: e.message);
    } catch (e) {
      state = state.copyWith(
        isLoading: false,
        errorMessage: 'Could not retrieve latest dossier: $e',
      );
    }
  }
}
