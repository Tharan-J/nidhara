import 'package:flutter/foundation.dart';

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
