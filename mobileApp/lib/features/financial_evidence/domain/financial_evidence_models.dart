import 'package:flutter/foundation.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../shared/models/evidence_models.dart';

enum ClaimClassification {
  supportedRevenue,
  underReview,
  unsupported,
  excludedNonBusiness,
}

@immutable
class EvidenceClaimRecord {
  const EvidenceClaimRecord({
    required this.id,
    required this.titleEn,
    required this.titleTa,
    required this.amountInr,
    required this.classification,
    required this.tier,
    required this.independentSources,
    required this.explanationEn,
    required this.explanationTa,
    this.flagReason,
    this.isRelatedParty = false,
    this.isCircularTransfer = false,
    this.isDuplicate = false,
    this.isInstalmentGroup = false,
    this.instalmentCount = 1,
  });

  final String id;
  final String titleEn;
  final String titleTa;
  final double amountInr;
  final ClaimClassification classification;
  final EvidenceTier tier;
  final List<String> independentSources;
  final String explanationEn;
  final String explanationTa;
  final String? flagReason;
  final bool isRelatedParty;
  final bool isCircularTransfer;
  final bool isDuplicate;
  final bool isInstalmentGroup;
  final int instalmentCount;

  String titleForLanguage(String lang) => lang == 'ta' ? titleTa : titleEn;
  String explanationForLanguage(String lang) =>
      lang == 'ta' ? explanationTa : explanationEn;
}

@immutable
class FinancialEvidenceSummary {
  const FinancialEvidenceSummary({
    required this.assessmentPeriod,
    required this.ownerDeclaredRevenueInr,
    required this.supportedRevenueFloorInr,
    required this.underReviewInr,
    required this.unsupportedInr,
    required this.excludedNonBusinessInr,
    required this.estimatedCashActivityMinInr,
    required this.estimatedCashActivityMaxInr,
    required this.costReconstructionNoteEn,
    required this.costReconstructionNoteTa,
    required this.records,
    required this.agentEvents,
    required this.isDemoData,
  });

  final String assessmentPeriod;
  final double ownerDeclaredRevenueInr;
  final double supportedRevenueFloorInr;
  final double underReviewInr;
  final double unsupportedInr;
  final double excludedNonBusinessInr;
  final double estimatedCashActivityMinInr;
  final double estimatedCashActivityMaxInr;
  final String costReconstructionNoteEn;
  final String costReconstructionNoteTa;
  final List<EvidenceClaimRecord> records;
  final List<AgentActivityEvent> agentEvents;
  final bool isDemoData;
}

enum GraphNodeRole {
  owner,
  customer,
  supplier,
  order,
  invoice,
  payment,
  bankTransaction,
  expense,
}

@immutable
class EvidenceGraphNode {
  const EvidenceGraphNode({
    required this.id,
    required this.label,
    required this.role,
    required this.amountInr,
    required this.tier,
    this.note,
  });

  final String id;
  final String label;
  final GraphNodeRole role;
  final double? amountInr;
  final EvidenceTier tier;
  final String? note;
}

@immutable
class EvidenceGraphEdge {
  const EvidenceGraphEdge({
    required this.fromId,
    required this.toId,
    required this.relationship,
    this.isHighlighted = false,
  });

  final String fromId;
  final String toId;
  final String relationship;
  final bool isHighlighted;
}

@immutable
class IncomeFloorProof {
  const IncomeFloorProof({
    required this.assessmentPeriod,
    required this.supportedRevenueFloorInr,
    required this.ownerDeclaredRevenueInr,
    required this.acceptedRecordCount,
    required this.excludedRecordCount,
    required this.evidenceCoveragePercent,
    required this.dataSources,
    required this.assumptions,
    required this.excludedReasons,
    required this.calculationVersion,
    required this.calculatedAtIso,
  });

  final String assessmentPeriod;
  final double supportedRevenueFloorInr;
  final double ownerDeclaredRevenueInr;
  final int acceptedRecordCount;
  final int excludedRecordCount;
  final int evidenceCoveragePercent;
  final List<String> dataSources;
  final List<String> assumptions;
  final List<String> excludedReasons;
  final String calculationVersion;
  final String calculatedAtIso;
}

final financialEvidenceProvider = Provider<FinancialEvidenceSummary>((ref) {
  return const FinancialEvidenceSummary(
    assessmentPeriod: 'Current Assessment',
    ownerDeclaredRevenueInr: 0,
    supportedRevenueFloorInr: 0,
    underReviewInr: 0,
    unsupportedInr: 0,
    excludedNonBusinessInr: 0,
    estimatedCashActivityMinInr: 0,
    estimatedCashActivityMaxInr: 0,
    costReconstructionNoteEn:
        'Cost reconstruction will appear as expense documents are uploaded.',
    costReconstructionNoteTa:
        'செலவு தொடர்பான ஆவணங்கள் பதிவேற்றப்படும்போது தகவல்கள் தோன்றும்.',
    isDemoData: false,
    records: <EvidenceClaimRecord>[],
    agentEvents: <AgentActivityEvent>[],
  );
});

final evidenceGraphProvider =
    Provider<({List<EvidenceGraphNode> nodes, List<EvidenceGraphEdge> edges})>((
      ref,
    ) {
      return const (
        nodes: <EvidenceGraphNode>[],
        edges: <EvidenceGraphEdge>[],
      );
    });

final incomeFloorProofProvider = Provider<IncomeFloorProof>((ref) {
  return const IncomeFloorProof(
    assessmentPeriod: 'Pending Assessment',
    supportedRevenueFloorInr: 0,
    ownerDeclaredRevenueInr: 0,
    acceptedRecordCount: 0,
    excludedRecordCount: 0,
    evidenceCoveragePercent: 0,
    dataSources: <String>[],
    assumptions: <String>[
      'Deterministic calculation engine requires verified document records.',
    ],
    excludedReasons: <String>[],
    calculationVersion: 'nidhara-floor-engine v2.4.0-det',
    calculatedAtIso: '',
  );
});
