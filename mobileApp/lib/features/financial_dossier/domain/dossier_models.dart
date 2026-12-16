import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/errors/app_failure.dart';
import '../../business_profile/domain/business_profile.dart';
import '../../consent/domain/consent_state.dart';
import '../../financial_evidence/domain/financial_evidence_models.dart';
import '../../schemes/domain/scheme_models.dart';

/// Financial Dossier Data Models and State.
class FinancialDossierItem {
  const FinancialDossierItem({
    required this.id,
    required this.businessId,
    required this.generatedAt,
    required this.version,
    required this.title,
    required this.declaredRevenueInr,
    required this.supportedRevenueFloorInr,
    required this.monthlyCashflowAverageInr,
    required this.readinessScorePercent,
    required this.verifiedIdentityCount,
    required this.verifiedDocumentCount,
    required this.topSchemeName,
    required this.topSchemeMatchScore,
    required this.bankShareCount,
    required this.isApprovedForSharing,
    required this.evidenceSummaryNotes,
  });

  final String id;
  final String businessId;
  final DateTime generatedAt;
  final String version;
  final String title;
  final int declaredRevenueInr;
  final int supportedRevenueFloorInr;
  final int monthlyCashflowAverageInr;
  final int readinessScorePercent;
  final int verifiedIdentityCount;
  final int verifiedDocumentCount;
  final String topSchemeName;
  final int topSchemeMatchScore;
  final int bankShareCount;
  final bool isApprovedForSharing;
  final String evidenceSummaryNotes;

  FinancialDossierItem copyWith({
    String? id,
    String? businessId,
    DateTime? generatedAt,
    String? version,
    String? title,
    int? declaredRevenueInr,
    int? supportedRevenueFloorInr,
    int? monthlyCashflowAverageInr,
    int? readinessScorePercent,
    int? verifiedIdentityCount,
    int? verifiedDocumentCount,
    String? topSchemeName,
    int? topSchemeMatchScore,
    int? bankShareCount,
    bool? isApprovedForSharing,
    String? evidenceSummaryNotes,
  }) {
    return FinancialDossierItem(
      id: id ?? this.id,
      businessId: businessId ?? this.businessId,
      generatedAt: generatedAt ?? this.generatedAt,
      version: version ?? this.version,
      title: title ?? this.title,
      declaredRevenueInr: declaredRevenueInr ?? this.declaredRevenueInr,
      supportedRevenueFloorInr:
          supportedRevenueFloorInr ?? this.supportedRevenueFloorInr,
      monthlyCashflowAverageInr:
          monthlyCashflowAverageInr ?? this.monthlyCashflowAverageInr,
      readinessScorePercent:
          readinessScorePercent ?? this.readinessScorePercent,
      verifiedIdentityCount:
          verifiedIdentityCount ?? this.verifiedIdentityCount,
      verifiedDocumentCount:
          verifiedDocumentCount ?? this.verifiedDocumentCount,
      topSchemeName: topSchemeName ?? this.topSchemeName,
      topSchemeMatchScore: topSchemeMatchScore ?? this.topSchemeMatchScore,
      bankShareCount: bankShareCount ?? this.bankShareCount,
      isApprovedForSharing: isApprovedForSharing ?? this.isApprovedForSharing,
      evidenceSummaryNotes: evidenceSummaryNotes ?? this.evidenceSummaryNotes,
    );
  }
}

class FinancialDossierState {
  const FinancialDossierState({
    required this.latestDossier,
    required this.versionHistory,
    required this.isLoading,
    this.errorMessage,
    this.pendingMessage,
  });

  factory FinancialDossierState.initial() {
    return FinancialDossierState(
      latestDossier: FinancialDossierItem(
        id: 'dos_001',
        businessId: 'biz_lakshmi_001',
        generatedAt: DateTime.now().subtract(const Duration(hours: 2)),
        version: 'v1.4',
        title: 'Lakshmi Tailoring Evidence Dossier',
        declaredRevenueInr: 45000,
        supportedRevenueFloorInr: 38000,
        monthlyCashflowAverageInr: 41200,
        readinessScorePercent: 68,
        verifiedIdentityCount: 3,
        verifiedDocumentCount: 4,
        topSchemeName: 'MUDRA Shishu Loan',
        topSchemeMatchScore: 92,
        bankShareCount: 2,
        isApprovedForSharing: true,
        evidenceSummaryNotes:
            'Consistent monthly sales backed by 14 voice receipts, 3 supplier invoices, and 1 bank statement.',
      ),
      versionHistory: <FinancialDossierItem>[
        FinancialDossierItem(
          id: 'dos_000',
          businessId: 'biz_lakshmi_001',
          generatedAt: DateTime.now().subtract(const Duration(days: 30)),
          version: 'v1.0',
          title: 'Initial Assessment Dossier',
          declaredRevenueInr: 45000,
          supportedRevenueFloorInr: 28000,
          monthlyCashflowAverageInr: 32000,
          readinessScorePercent: 45,
          verifiedIdentityCount: 2,
          verifiedDocumentCount: 2,
          topSchemeName: 'PMEGP Subsidy',
          topSchemeMatchScore: 78,
          bankShareCount: 1,
          isApprovedForSharing: false,
          evidenceSummaryNotes: 'Initial evidence collected.',
        ),
      ],
      isLoading: false,
    );
  }

  final FinancialDossierItem latestDossier;
  final List<FinancialDossierItem> versionHistory;
  final bool isLoading;
  final String? errorMessage;
  final String? pendingMessage;

  FinancialDossierState copyWith({
    FinancialDossierItem? latestDossier,
    List<FinancialDossierItem>? versionHistory,
    bool? isLoading,
    String? errorMessage,
    String? pendingMessage,
  }) {
    return FinancialDossierState(
      latestDossier: latestDossier ?? this.latestDossier,
      versionHistory: versionHistory ?? this.versionHistory,
      isLoading: isLoading ?? this.isLoading,
      errorMessage: errorMessage,
      pendingMessage: pendingMessage,
    );
  }
}

final financialDossierProvider =
    NotifierProvider<FinancialDossierNotifier, FinancialDossierState>(
      FinancialDossierNotifier.new,
    );

class FinancialDossierNotifier extends Notifier<FinancialDossierState> {
  @override
  FinancialDossierState build() {
    return FinancialDossierState.initial();
  }

  Future<void> refreshDossier() async {
    state = state.copyWith(isLoading: true);
    try {
      final profile = ref.read(businessProfileProvider);
      final evidence = ref.read(financialEvidenceProvider);
      final schemes = ref.read(schemesProvider);

      final topScheme = schemes.first;

      final updatedDossier = state.latestDossier.copyWith(
        declaredRevenueInr: profile.declaredMonthlyRevenueInr.round(),
        supportedRevenueFloorInr: evidence.supportedRevenueFloorInr.round(),
        readinessScorePercent: 68,
        topSchemeName: topScheme.name,
        topSchemeMatchScore: 92,
        generatedAt: DateTime.now(),
      );

      state = state.copyWith(
        latestDossier: updatedDossier,
        isLoading: false,
      );
    } on AppFailure catch (e) {
      if (e is ServerFailure && e.statusCode == 404) {
        state = state.copyWith(
          isLoading: false,
          pendingMessage:
              'Your business assessment report will appear here once intake & assessment complete.',
        );
      } else {
        state = state.copyWith(isLoading: false, errorMessage: e.message);
      }
    } catch (_) {
      state = state.copyWith(
        isLoading: false,
        errorMessage: 'Unable to refresh report at this moment.',
      );
    }
  }

  void approveForBankSharing() {
    final updated = state.latestDossier.copyWith(
      isApprovedForSharing: true,
      bankShareCount: state.latestDossier.bankShareCount + 1,
    );
    state = state.copyWith(latestDossier: updated);
    ref.read(consentProvider.notifier).setConsent(ConsentKey.externalDossierSharing, true);
  }

  void revokeBankSharing() {
    final updated = state.latestDossier.copyWith(
      isApprovedForSharing: false,
    );
    state = state.copyWith(latestDossier: updated);
    ref.read(consentProvider.notifier).setConsent(ConsentKey.externalDossierSharing, false);
  }

  void createNewVersion(String newTitle) {
    final current = state.latestDossier;
    final item = current.copyWith(
      id: 'dos_${DateTime.now().millisecondsSinceEpoch}',
      version: 'v1.${state.versionHistory.length + 5}',
      title: newTitle,
      generatedAt: DateTime.now(),
    );

    final updatedHistory = <FinancialDossierItem>[
      item,
      ...state.versionHistory,
    ];
    state = state.copyWith(
      latestDossier: item,
      versionHistory: updatedHistory,
    );
  }
}
