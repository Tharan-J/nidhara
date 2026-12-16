import 'package:flutter/foundation.dart';

import 'evidence_models.dart';

double? _toNullableDouble(dynamic value) {
  if (value == null) return null;
  if (value is num) return value.toDouble();
  return double.tryParse(value.toString());
}

int _toInt(dynamic value, {int fallback = 0}) {
  if (value is int) return value;
  if (value is num) return value.toInt();
  return int.tryParse(value?.toString() ?? '') ?? fallback;
}

String? _toNullableString(dynamic value) {
  if (value == null) return null;
  final s = value.toString().trim();
  return s.isEmpty ? null : s;
}

@immutable
class BusinessProfileModel {
  const BusinessProfileModel({
    required this.userId,
    required this.businessId,
    this.name,
    this.ownerName,
    this.ownerGender,
    this.preferredLanguage = 'en',
    this.phone,
    this.address,
    this.category,
    this.constitution,
    this.dateOfEstablishment,
    this.panNumber,
    this.udyamNumber,
    this.annualTurnoverInr,
    this.sector,
  });

  final String userId;
  final String businessId;
  final String? name;
  final String? ownerName;
  final String? ownerGender;
  final String preferredLanguage;
  final String? phone;
  final String? address;
  final String? category;
  final String? constitution;
  final String? dateOfEstablishment;
  final String? panNumber;
  final String? udyamNumber;
  final double? annualTurnoverInr;
  final String? sector;

  factory BusinessProfileModel.fromJson(Map<String, dynamic> json) {
    final uid = (json['user_id'] ?? '').toString();
    return BusinessProfileModel(
      userId: uid,
      businessId: (json['business_id'] ?? uid).toString(),
      name: _toNullableString(json['name']),
      ownerName: _toNullableString(json['owner_name']),
      ownerGender: _toNullableString(json['owner_gender']),
      preferredLanguage: _toNullableString(json['preferred_language']) ?? 'en',
      phone: _toNullableString(json['phone']),
      address: _toNullableString(json['address']),
      category: _toNullableString(json['category']),
      constitution: _toNullableString(json['constitution']),
      dateOfEstablishment: _toNullableString(json['date_of_establishment']),
      panNumber: _toNullableString(json['pan_number']),
      udyamNumber: _toNullableString(json['udyam_number']),
      annualTurnoverInr: _toNullableDouble(json['annual_turnover_inr']),
      sector: _toNullableString(json['sector']),
    );
  }
}

@immutable
class DocumentClassificationModel {
  const DocumentClassificationModel({
    required this.category,
    this.confidence,
  });

  final String category;
  final String? confidence;

  String get displayLabel => switch (category) {
    'bank_statement' => 'Bank statement',
    'sales_invoice' => 'Sales invoice',
    'purchase_invoice' => 'Purchase invoice',
    'receipt' => 'Receipt',
    'handwritten_ledger' => 'Handwritten ledger',
    'other_supporting' => 'Other supporting document',
    'unsupported' => 'Unsupported file',
    _ => 'Unclassified document',
  };
}

@immutable
class UploadedDocumentModel {
  const UploadedDocumentModel({
    required this.documentId,
    required this.userId,
    required this.originalFilename,
    required this.mimeType,
    required this.fileSizeBytes,
    required this.mediaUrl,
    required this.processingStatus,
    this.collectionId,
    this.classification,
    this.extractedData,
    this.evidenceNodeIds = const <String>[],
    this.errorMessage,
    this.createdAt,
  });

  final String documentId;
  final String userId;
  final String? collectionId;
  final String originalFilename;
  final String mimeType;
  final int fileSizeBytes;
  final String mediaUrl;
  final String processingStatus;
  final DocumentClassificationModel? classification;
  final Map<String, dynamic>? extractedData;
  final List<String> evidenceNodeIds;
  final String? errorMessage;
  final String? createdAt;

  factory UploadedDocumentModel.fromJson(Map<String, dynamic> json) {
    final cat = _toNullableString(json['document_category']);
    final conf = _toNullableString(json['classification_confidence']);
    final nodeIdsRaw = json['evidence_node_ids'];
    return UploadedDocumentModel(
      documentId: (json['document_id'] ?? '').toString(),
      userId: (json['user_id'] ?? '').toString(),
      collectionId: _toNullableString(json['collection_id']),
      originalFilename: (json['original_filename'] ?? 'document').toString(),
      mimeType: (json['mime_type'] ?? 'application/octet-stream').toString(),
      fileSizeBytes: _toInt(json['file_size_bytes']),
      mediaUrl: (json['media_url'] ?? '').toString(),
      processingStatus: (json['processing_status'] ?? 'uploaded').toString(),
      classification: cat != null
          ? DocumentClassificationModel(category: cat, confidence: conf)
          : null,
      extractedData: json['extracted_data'] is Map<String, dynamic>
          ? json['extracted_data'] as Map<String, dynamic>
          : null,
      evidenceNodeIds: nodeIdsRaw is List
          ? nodeIdsRaw.map((e) => e.toString()).toList()
          : const <String>[],
      errorMessage: _toNullableString(json['error_message']),
      createdAt: _toNullableString(json['created_at']),
    );
  }
}

@immutable
class CollectionChecklistModel {
  const CollectionChecklistModel({
    required this.ownerInfo,
    required this.businessInfo,
    required this.financialInfo,
    required this.supportingDocuments,
    required this.uploadedDocumentsCount,
    required this.extractedDocumentsCount,
  });

  final Map<String, bool> ownerInfo;
  final Map<String, bool> businessInfo;
  final Map<String, bool> financialInfo;
  final Map<String, int> supportingDocuments;
  final int uploadedDocumentsCount;
  final int extractedDocumentsCount;

  factory CollectionChecklistModel.fromJson(Map<String, dynamic> json) {
    Map<String, bool> boolMap(dynamic raw) {
      if (raw is! Map) return const <String, bool>{};
      return raw.map((k, v) => MapEntry(k.toString(), v == true));
    }

    Map<String, int> intMap(dynamic raw) {
      if (raw is! Map) return const <String, int>{};
      return raw.map((k, v) => MapEntry(k.toString(), _toInt(v)));
    }

    return CollectionChecklistModel(
      ownerInfo: boolMap(json['owner_info']),
      businessInfo: boolMap(json['business_info']),
      financialInfo: boolMap(json['financial_info']),
      supportingDocuments: intMap(json['supporting_documents']),
      uploadedDocumentsCount: _toInt(json['uploaded_documents_count']),
      extractedDocumentsCount: _toInt(json['extracted_documents_count']),
    );
  }
}

@immutable
class CollectionSessionModel {
  const CollectionSessionModel({
    required this.collectionId,
    required this.userId,
    required this.status,
    required this.completionPct,
    required this.missingFields,
    required this.checklist,
    required this.documents,
    this.workflowId,
    this.processingError,
  });

  final String collectionId;
  final String userId;
  final String status; // collecting | ready_for_processing | processing | awaiting_clarification | completed | failed
  final int completionPct;
  final List<String> missingFields;
  final CollectionChecklistModel checklist;
  final List<UploadedDocumentModel> documents;
  final String? workflowId;
  final String? processingError;

  bool get canComplete => status == 'ready_for_processing' || status == 'failed';
  bool get isProcessing => status == 'processing';
  bool get isAwaitingClarification => status == 'awaiting_clarification';
  bool get isCompleted => status == 'completed';

  factory CollectionSessionModel.fromJson(Map<String, dynamic> json) {
    final missingRaw = json['missing_fields'];
    final docsRaw = json['documents'];
    return CollectionSessionModel(
      collectionId: (json['collection_id'] ?? '').toString(),
      userId: (json['user_id'] ?? '').toString(),
      status: (json['status'] ?? 'collecting').toString(),
      completionPct: _toInt(json['completion_pct']),
      missingFields: missingRaw is List
          ? missingRaw.map((e) => e.toString()).toList()
          : const <String>[],
      checklist: CollectionChecklistModel.fromJson(
        json['checklist'] is Map<String, dynamic>
            ? json['checklist'] as Map<String, dynamic>
            : const <String, dynamic>{},
      ),
      documents: docsRaw is List
          ? docsRaw
              .whereType<Map<String, dynamic>>()
              .map(UploadedDocumentModel.fromJson)
              .toList()
          : const <UploadedDocumentModel>[],
      workflowId: _toNullableString(json['workflow_id']),
      processingError: _toNullableString(json['processing_error']),
    );
  }
}

@immutable
class EvidenceProvenanceModel {
  const EvidenceProvenanceModel({
    required this.t1Count,
    required this.t3Count,
    required this.t4Count,
    this.verifiedOrDocumentedRevenueInr,
    this.selfDeclaredRevenueInr,
  });

  final int t1Count;
  final int t3Count;
  final int t4Count;
  final double? verifiedOrDocumentedRevenueInr;
  final double? selfDeclaredRevenueInr;

  int get totalCount => t1Count + t3Count + t4Count;

  EvidenceTier get dominantTier {
    if (t1Count > 0) return EvidenceTier.t1;
    if (t3Count > 0) return EvidenceTier.t3;
    return EvidenceTier.t4;
  }

  factory EvidenceProvenanceModel.fromJson(Map<String, dynamic> json) {
    final counts = json['tier_counts'] is Map
        ? json['tier_counts'] as Map
        : const <String, dynamic>{};
    return EvidenceProvenanceModel(
      t1Count: _toInt(counts['T1_source_attested']),
      t3Count: _toInt(counts['T3_owner_documentary']),
      t4Count: _toInt(counts['T4_self_declared']),
      verifiedOrDocumentedRevenueInr: _toNullableDouble(
        json['verified_or_documented_revenue_inr'],
      ),
      selfDeclaredRevenueInr: _toNullableDouble(
        json['self_declared_revenue_inr'],
      ),
    );
  }
}

@immutable
class RevenueIntelligenceModel {
  const RevenueIntelligenceModel({
    this.totalInr,
    this.growthPct,
    this.byCustomer = const <Map<String, dynamic>>[],
    this.byProductOrService = const <Map<String, dynamic>>[],
    this.monthly = const <String, double>{},
    this.highestPeriod,
    this.lowestPeriod,
  });

  final double? totalInr;
  final double? growthPct;
  final List<Map<String, dynamic>> byCustomer;
  final List<Map<String, dynamic>> byProductOrService;
  final Map<String, double> monthly;
  final String? highestPeriod;
  final String? lowestPeriod;

  factory RevenueIntelligenceModel.fromJson(Map<String, dynamic> json) {
    final monthlyRaw = json['monthly'];
    final monthlyMap = <String, double>{};
    if (monthlyRaw is Map) {
      for (final entry in monthlyRaw.entries) {
        final v = _toNullableDouble(entry.value);
        if (v != null) monthlyMap[entry.key.toString()] = v;
      }
    }
    return RevenueIntelligenceModel(
      totalInr: _toNullableDouble(json['total_inr']),
      growthPct: _toNullableDouble(json['growth_pct']),
      byCustomer: (json['by_customer'] is List)
          ? (json['by_customer'] as List).whereType<Map<String, dynamic>>().toList()
          : const <Map<String, dynamic>>[],
      byProductOrService: (json['by_product_or_service'] is List)
          ? (json['by_product_or_service'] as List)
              .whereType<Map<String, dynamic>>()
              .toList()
          : const <Map<String, dynamic>>[],
      monthly: monthlyMap,
      highestPeriod: _toNullableString(json['highest_period']),
      lowestPeriod: _toNullableString(json['lowest_period']),
    );
  }
}

@immutable
class ExpenseIntelligenceModel {
  const ExpenseIntelligenceModel({
    this.totalInr,
    this.growthPct,
    this.byCategory = const <Map<String, dynamic>>[],
    this.bySupplier = const <Map<String, dynamic>>[],
    this.recurringExpenses = const <Map<String, dynamic>>[],
  });

  final double? totalInr;
  final double? growthPct;
  final List<Map<String, dynamic>> byCategory;
  final List<Map<String, dynamic>> bySupplier;
  final List<Map<String, dynamic>> recurringExpenses;

  factory ExpenseIntelligenceModel.fromJson(Map<String, dynamic> json) {
    return ExpenseIntelligenceModel(
      totalInr: _toNullableDouble(json['total_inr']),
      growthPct: _toNullableDouble(json['growth_pct']),
      byCategory: (json['by_category'] is List)
          ? (json['by_category'] as List).whereType<Map<String, dynamic>>().toList()
          : const <Map<String, dynamic>>[],
      bySupplier: (json['by_supplier'] is List)
          ? (json['by_supplier'] as List).whereType<Map<String, dynamic>>().toList()
          : const <Map<String, dynamic>>[],
      recurringExpenses: (json['recurring_expenses'] is List)
          ? (json['recurring_expenses'] as List)
              .whereType<Map<String, dynamic>>()
              .toList()
          : const <Map<String, dynamic>>[],
    );
  }
}

@immutable
class ProfitAndCashFlowModel {
  const ProfitAndCashFlowModel({
    this.revenueInr,
    this.recordedExpensesInr,
    this.estimatedProfitInr,
    this.verifiedProfitInr,
    this.profitStatus = 'insufficient_data',
    this.cashInflowsInr,
    this.cashOutflowsInr,
    this.netCashMovementInr,
    this.receivablesOwedInr,
    this.overdueReceivablesInr,
  });

  final double? revenueInr;
  final double? recordedExpensesInr;
  final double? estimatedProfitInr;
  final double? verifiedProfitInr;
  final String profitStatus; // verified | estimated | insufficient_data
  final double? cashInflowsInr;
  final double? cashOutflowsInr;
  final double? netCashMovementInr;
  final double? receivablesOwedInr;
  final double? overdueReceivablesInr;

  factory ProfitAndCashFlowModel.fromJson(
    Map<String, dynamic> json, {
    required bool hasAnyData,
  }) {
    if (!hasAnyData) {
      return ProfitAndCashFlowModel(
        profitStatus: (json['profit_status'] ?? 'insufficient_data').toString(),
        receivablesOwedInr: _toNullableDouble(json['receivables_owed_inr']),
        overdueReceivablesInr: _toNullableDouble(json['overdue_receivables_inr']),
      );
    }
    return ProfitAndCashFlowModel(
      revenueInr: _toNullableDouble(json['revenue_inr']),
      recordedExpensesInr: _toNullableDouble(json['recorded_expenses_inr']),
      estimatedProfitInr: _toNullableDouble(json['estimated_profit_inr']),
      verifiedProfitInr: _toNullableDouble(json['verified_profit_inr']),
      profitStatus: (json['profit_status'] ?? 'estimated').toString(),
      cashInflowsInr: _toNullableDouble(json['cash_inflows_inr']),
      cashOutflowsInr: _toNullableDouble(json['cash_outflows_inr']),
      netCashMovementInr: _toNullableDouble(json['net_cash_movement_inr']),
      receivablesOwedInr: _toNullableDouble(json['receivables_owed_inr']),
      overdueReceivablesInr: _toNullableDouble(json['overdue_receivables_inr']),
    );
  }
}

@immutable
class ReceivablesIntelligenceModel {
  const ReceivablesIntelligenceModel({
    this.totalOutstandingInr,
    this.overdueAmountInr,
    this.ageingBuckets = const <String, double>{},
    this.customerBalances = const <Map<String, dynamic>>[],
    this.repeatLateCustomers = const <Map<String, dynamic>>[],
  });

  final double? totalOutstandingInr;
  final double? overdueAmountInr;
  final Map<String, double> ageingBuckets;
  final List<Map<String, dynamic>> customerBalances;
  final List<Map<String, dynamic>> repeatLateCustomers;

  factory ReceivablesIntelligenceModel.fromJson(Map<String, dynamic> json) {
    final bucketsRaw = json['ageing_buckets'];
    final buckets = <String, double>{};
    if (bucketsRaw is Map) {
      for (final e in bucketsRaw.entries) {
        final v = _toNullableDouble(e.value);
        if (v != null) buckets[e.key.toString()] = v;
      }
    }
    return ReceivablesIntelligenceModel(
      totalOutstandingInr: _toNullableDouble(json['total_outstanding_inr']),
      overdueAmountInr: _toNullableDouble(json['overdue_amount_inr']),
      ageingBuckets: buckets,
      customerBalances: (json['customer_balances'] is List)
          ? (json['customer_balances'] as List)
              .whereType<Map<String, dynamic>>()
              .toList()
          : const <Map<String, dynamic>>[],
      repeatLateCustomers: (json['repeat_late_customers'] is List)
          ? (json['repeat_late_customers'] as List)
              .whereType<Map<String, dynamic>>()
              .toList()
          : const <Map<String, dynamic>>[],
    );
  }
}

@immutable
class FinancialChartDataModel {
  const FinancialChartDataModel({
    this.revenueOverTime = const <Map<String, dynamic>>[],
    this.expensesOverTime = const <Map<String, dynamic>>[],
    this.profitTrend = const <Map<String, dynamic>>[],
    this.expenseByCategory = const <Map<String, dynamic>>[],
    this.customerReceivables = const <Map<String, dynamic>>[],
    this.monthlyComparison = const <Map<String, dynamic>>[],
    this.evidenceTierDistribution = const <Map<String, dynamic>>[],
  });

  final List<Map<String, dynamic>> revenueOverTime;
  final List<Map<String, dynamic>> expensesOverTime;
  final List<Map<String, dynamic>> profitTrend;
  final List<Map<String, dynamic>> expenseByCategory;
  final List<Map<String, dynamic>> customerReceivables;
  final List<Map<String, dynamic>> monthlyComparison;
  final List<Map<String, dynamic>> evidenceTierDistribution;

  factory FinancialChartDataModel.fromJson(Map<String, dynamic> json) {
    List<Map<String, dynamic>> listOfMaps(dynamic raw) => raw is List
        ? raw.whereType<Map<String, dynamic>>().toList()
        : const <Map<String, dynamic>>[];
    return FinancialChartDataModel(
      revenueOverTime: listOfMaps(json['revenue_over_time']),
      expensesOverTime: listOfMaps(json['expenses_over_time']),
      profitTrend: listOfMaps(json['profit_trend']),
      expenseByCategory: listOfMaps(json['expense_by_category']),
      customerReceivables: listOfMaps(json['customer_receivables']),
      monthlyComparison: listOfMaps(json['monthly_comparison']),
      evidenceTierDistribution: listOfMaps(json['evidence_tier_distribution']),
    );
  }
}

@immutable
class BusinessIntelligenceSummaryModel {
  const BusinessIntelligenceSummaryModel({
    required this.userId,
    required this.periodName,
    required this.hasAnyData,
    required this.hasVerifiedOrDocumentedData,
    required this.supportingTransactionsCount,
    required this.totals,
    required this.provenance,
    required this.revenue,
    required this.expenses,
    required this.receivables,
    required this.charts,
    this.missingDataWarnings = const <String>[],
    this.conflictingRecords = const <Map<String, dynamic>>[],
    this.topCostCentres = const <Map<String, dynamic>>[],
    this.overdueCustomers = const <Map<String, dynamic>>[],
    this.sourceDocumentReferences = const <String>[],
  });

  final String userId;
  final String periodName;
  final bool hasAnyData;
  final bool hasVerifiedOrDocumentedData;
  final int supportingTransactionsCount;
  final ProfitAndCashFlowModel totals;
  final EvidenceProvenanceModel provenance;
  final RevenueIntelligenceModel revenue;
  final ExpenseIntelligenceModel expenses;
  final ReceivablesIntelligenceModel receivables;
  final FinancialChartDataModel charts;
  final List<String> missingDataWarnings;
  final List<Map<String, dynamic>> conflictingRecords;
  final List<Map<String, dynamic>> topCostCentres;
  final List<Map<String, dynamic>> overdueCustomers;
  final List<String> sourceDocumentReferences;

  factory BusinessIntelligenceSummaryModel.fromJson(Map<String, dynamic> json) {
    final hasData = json['has_any_data'] == true;
    final period = json['period'] is Map ? json['period'] as Map : const {};
    return BusinessIntelligenceSummaryModel(
      userId: (json['user_id'] ?? '').toString(),
      periodName: (period['name'] ?? 'all_time').toString(),
      hasAnyData: hasData,
      hasVerifiedOrDocumentedData: json['has_verified_or_documented_data'] == true,
      supportingTransactionsCount: _toInt(json['supporting_transactions_count']),
      totals: ProfitAndCashFlowModel.fromJson(
        json['totals'] is Map<String, dynamic>
            ? json['totals'] as Map<String, dynamic>
            : const <String, dynamic>{},
        hasAnyData: hasData,
      ),
      provenance: EvidenceProvenanceModel.fromJson(
        json['provenance_breakdown'] is Map<String, dynamic>
            ? json['provenance_breakdown'] as Map<String, dynamic>
            : const <String, dynamic>{},
      ),
      revenue: RevenueIntelligenceModel.fromJson(
        json['revenue_intelligence'] is Map<String, dynamic>
            ? json['revenue_intelligence'] as Map<String, dynamic>
            : const <String, dynamic>{},
      ),
      expenses: ExpenseIntelligenceModel.fromJson(
        json['expense_intelligence'] is Map<String, dynamic>
            ? json['expense_intelligence'] as Map<String, dynamic>
            : const <String, dynamic>{},
      ),
      receivables: ReceivablesIntelligenceModel.fromJson(
        json['receivables_intelligence'] is Map<String, dynamic>
            ? json['receivables_intelligence'] as Map<String, dynamic>
            : const <String, dynamic>{},
      ),
      charts: FinancialChartDataModel.fromJson(
        json['charts'] is Map<String, dynamic>
            ? json['charts'] as Map<String, dynamic>
            : const <String, dynamic>{},
      ),
      missingDataWarnings: (json['missing_data_warnings'] is List)
          ? (json['missing_data_warnings'] as List).map((e) => e.toString()).toList()
          : const <String>[],
      conflictingRecords: (json['conflicting_records'] is List)
          ? (json['conflicting_records'] as List)
              .whereType<Map<String, dynamic>>()
              .toList()
          : const <Map<String, dynamic>>[],
      topCostCentres: (json['top_cost_centres'] is List)
          ? (json['top_cost_centres'] as List)
              .whereType<Map<String, dynamic>>()
              .toList()
          : const <Map<String, dynamic>>[],
      overdueCustomers: (json['overdue_customers'] is List)
          ? (json['overdue_customers'] as List)
              .whereType<Map<String, dynamic>>()
              .toList()
          : const <Map<String, dynamic>>[],
      sourceDocumentReferences: (json['source_document_references'] is List)
          ? (json['source_document_references'] as List)
              .map((e) => e.toString())
              .toList()
          : const <String>[],
    );
  }
}

@immutable
class ClarificationRequestModel {
  const ClarificationRequestModel({
    required this.exchangeId,
    required this.question,
    this.sessionId,
    this.raisedBy,
    this.relatedNodeId,
    this.timestampAsked,
  });

  final String exchangeId;
  final String question;
  final String? sessionId;
  final String? raisedBy;
  final String? relatedNodeId;
  final String? timestampAsked;

  factory ClarificationRequestModel.fromJson(Map<String, dynamic> json) {
    return ClarificationRequestModel(
      exchangeId: (json['exchange_id'] ?? '').toString(),
      question: (json['question'] ?? '').toString(),
      sessionId: _toNullableString(json['session_id']),
      raisedBy: _toNullableString(json['raised_by']),
      relatedNodeId: _toNullableString(json['related_node_id']),
      timestampAsked: _toNullableString(json['timestamp_asked']),
    );
  }
}

@immutable
class SchemeInformationModel {
  const SchemeInformationModel({
    required this.schemeCode,
    required this.schemeName,
    this.schemeType,
    this.creditFacilityMaxInr,
    this.subsidyRatePct,
    this.collateralRule,
    this.eligibilityRules = const <Map<String, dynamic>>[],
  });

  final String schemeCode;
  final String schemeName;
  final String? schemeType;
  final double? creditFacilityMaxInr;
  final double? subsidyRatePct;
  final String? collateralRule;
  final List<Map<String, dynamic>> eligibilityRules;

  factory SchemeInformationModel.fromJson(Map<String, dynamic> json) {
    return SchemeInformationModel(
      schemeCode: (json['scheme_code'] ?? '').toString(),
      schemeName: (json['scheme_name'] ?? json['scheme_code'] ?? '').toString(),
      schemeType: _toNullableString(json['scheme_type']),
      creditFacilityMaxInr: _toNullableDouble(json['credit_facility_max_inr']),
      subsidyRatePct: _toNullableDouble(json['subsidy_rate_pct']),
      collateralRule: _toNullableString(json['collateral_rule']),
      eligibilityRules: (json['eligibility_rules_json'] is List)
          ? (json['eligibility_rules_json'] as List)
              .whereType<Map<String, dynamic>>()
              .toList()
          : const <Map<String, dynamic>>[],
    );
  }
}

@immutable
class LoanAssessmentModel {
  const LoanAssessmentModel({
    this.sessionId,
    this.workflowId,
    this.purposeClassification,
    this.prudenceDecision,
    this.prudenceRationale,
    this.specificGap,
    this.requestedAmount,
    this.eligibilityResults = const <Map<String, dynamic>>[],
    this.dossierDraft,
  });

  final String? sessionId;
  final String? workflowId;
  final String? purposeClassification;
  final String? prudenceDecision;
  final String? prudenceRationale;
  final String? specificGap;
  final double? requestedAmount;
  final List<Map<String, dynamic>> eligibilityResults;
  final Map<String, dynamic>? dossierDraft;

  bool get recommendsCollectFirst => prudenceDecision == 'recommend_collect_first';
  bool get needsMoreHistory => prudenceDecision == 'not_yet_needs_more_history';
  bool get canProceedToEligibility => prudenceDecision == 'proceed_to_eligibility';

  factory LoanAssessmentModel.fromJson(Map<String, dynamic> json) {
    final details = json['prudence_details'] is Map
        ? json['prudence_details'] as Map
        : const <String, dynamic>{};
    return LoanAssessmentModel(
      sessionId: _toNullableString(json['session_id']),
      workflowId: _toNullableString(json['workflow_id']),
      purposeClassification: _toNullableString(json['purpose_classification']),
      prudenceDecision: _toNullableString(json['prudence_decision']),
      prudenceRationale: _toNullableString(
        json['prudence_rationale'] ?? details['rationale'],
      ),
      specificGap: _toNullableString(
        json['specific_gap'] ?? details['specific_gap'],
      ),
      requestedAmount: _toNullableDouble(
        json['requested_amount'] ?? details['requested_amount'],
      ),
      eligibilityResults: (json['eligibility_results'] is List)
          ? (json['eligibility_results'] as List)
              .whereType<Map<String, dynamic>>()
              .toList()
          : const <Map<String, dynamic>>[],
      dossierDraft: json['dossier_draft'] is Map<String, dynamic>
          ? json['dossier_draft'] as Map<String, dynamic>
          : null,
    );
  }
}

@immutable
class LoanDossierModel {
  const LoanDossierModel({
    required this.identity,
    required this.theAsk,
    required this.evidenceStrength,
    required this.clarificationSummary,
    required this.lspNarrative,
    required this.disclaimer,
    this.financialSnapshot,
    this.schemeFit = const <Map<String, dynamic>>[],
    this.visualizations = const <String, String>{},
  });

  final Map<String, dynamic> identity;
  final Map<String, dynamic> theAsk;
  final Map<String, dynamic> evidenceStrength;
  final String clarificationSummary;
  final Map<String, dynamic> lspNarrative;
  final String disclaimer;
  final Map<String, dynamic>? financialSnapshot;
  final List<Map<String, dynamic>> schemeFit;
  final Map<String, String> visualizations;

  factory LoanDossierModel.fromJson(Map<String, dynamic> json) {
    final vizRaw = json['visualizations'];
    final viz = <String, String>{};
    if (vizRaw is Map) {
      for (final e in vizRaw.entries) {
        viz[e.key.toString()] = e.value.toString();
      }
    }
    return LoanDossierModel(
      identity: json['identity'] is Map<String, dynamic>
          ? json['identity'] as Map<String, dynamic>
          : const <String, dynamic>{},
      theAsk: json['the_ask'] is Map<String, dynamic>
          ? json['the_ask'] as Map<String, dynamic>
          : const <String, dynamic>{},
      evidenceStrength: json['evidence_strength'] is Map<String, dynamic>
          ? json['evidence_strength'] as Map<String, dynamic>
          : const <String, dynamic>{},
      clarificationSummary: (json['clarification_summary'] ?? '').toString(),
      lspNarrative: json['lsp_narrative'] is Map<String, dynamic>
          ? json['lsp_narrative'] as Map<String, dynamic>
          : const <String, dynamic>{},
      disclaimer: (json['disclaimer'] ?? '').toString(),
      financialSnapshot: json['financial_snapshot'] is Map<String, dynamic>
          ? json['financial_snapshot'] as Map<String, dynamic>
          : null,
      schemeFit: (json['scheme_fit'] is List)
          ? (json['scheme_fit'] as List)
              .whereType<Map<String, dynamic>>()
              .toList()
          : const <Map<String, dynamic>>[],
      visualizations: viz,
    );
  }
}
