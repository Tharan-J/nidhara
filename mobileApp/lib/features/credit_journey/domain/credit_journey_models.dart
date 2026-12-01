import 'package:flutter/foundation.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../business_profile/domain/business_profile.dart';
import '../../consent/domain/consent_state.dart';
import '../../documents/domain/business_document.dart';

enum JourneyStageStatus { completed, active, pending, blocked, failed }

@immutable
class JourneyStage {
  const JourneyStage({
    required this.stepNumber,
    required this.titleEn,
    required this.titleTa,
    required this.descriptionEn,
    required this.descriptionTa,
    required this.status,
    required this.actionLabelEn,
    required this.actionLabelTa,
    required this.targetRoute,
    this.aiNextStepEn,
    this.aiNextStepTa,
  });

  final int stepNumber;
  final String titleEn;
  final String titleTa;
  final String descriptionEn;
  final String descriptionTa;
  final JourneyStageStatus status;
  final String actionLabelEn;
  final String actionLabelTa;
  final String targetRoute;
  final String? aiNextStepEn;
  final String? aiNextStepTa;

  String titleForLanguage(String lang) => lang == 'ta' ? titleTa : titleEn;
  String descriptionForLanguage(String lang) =>
      lang == 'ta' ? descriptionTa : descriptionEn;
  String actionLabelForLanguage(String lang) =>
      lang == 'ta' ? actionLabelTa : actionLabelEn;
  String? nextStepForLanguage(String lang) =>
      lang == 'ta' ? aiNextStepTa : aiNextStepEn;
}

@immutable
class CreditJourneySummary {
  const CreditJourneySummary({
    required this.stages,
    required this.completedCount,
    required this.totalCount,
    required this.completionRatio,
  });

  final List<JourneyStage> stages;
  final int completedCount;
  final int totalCount;
  final double completionRatio;
}

/// Computes deterministic progress strictly from defined stage completion rules.
CreditJourneySummary computeCreditJourney({
  required bool hasProfileAndConsent,
  required int processedDocumentCount,
  required bool hasReviewedEvidence,
  required bool hasIncomeFloorCalculated,
  required bool hasDossierApproved,
}) {
  final stage1Status = hasProfileAndConsent
      ? JourneyStageStatus.completed
      : JourneyStageStatus.active;

  final stage2Status = !hasProfileAndConsent
      ? JourneyStageStatus.pending
      : processedDocumentCount >= 3
      ? JourneyStageStatus.completed
      : JourneyStageStatus.active;

  final stage3Status = stage2Status != JourneyStageStatus.completed
      ? JourneyStageStatus.active
      : hasReviewedEvidence
      ? JourneyStageStatus.completed
      : JourneyStageStatus.active;

  final stage4Status = hasIncomeFloorCalculated
      ? JourneyStageStatus.completed
      : JourneyStageStatus.pending;

  final stage5Status = hasDossierApproved
      ? JourneyStageStatus.completed
      : (stage1Status == JourneyStageStatus.completed &&
            stage4Status == JourneyStageStatus.completed)
      ? JourneyStageStatus.active
      : JourneyStageStatus.pending;

  final stages = <JourneyStage>[
    JourneyStage(
      stepNumber: 1,
      titleEn: 'Profile & consent',
      titleTa: 'தொழில் விவரம் & அனுமதி',
      descriptionEn:
          'Business details, funding goal, and explicit data permissions.',
      descriptionTa: 'தொழில் விவரங்கள், கடன் தேவை மற்றும் உங்கள் அனுமதிகள்.',
      status: stage1Status,
      actionLabelEn: 'Review profile',
      actionLabelTa: 'விவரங்களைப் பார்',
      targetRoute: '/business-profile',
      aiNextStepEn: hasProfileAndConsent
          ? 'Profile & core consents are in place.'
          : 'Complete business profile & permissions to unlock record checks.',
      aiNextStepTa: hasProfileAndConsent
          ? 'தொழில் விவரமும் அனுமதியும் தயார்.'
          : 'தொடர தொழில் விவரத்தையும் அனுமதியையும் நிறைவு செய்யவும்.',
    ),
    JourneyStage(
      stepNumber: 2,
      titleEn: 'Document collection',
      titleTa: 'ஆவணங்கள் சேகரிப்பு',
      descriptionEn:
          'Bank statement, supplier bills, and customer invoices ($processedDocumentCount uploaded).',
      descriptionTa:
          'வங்கி அறிக்கை, சப்ளையர் பில் மற்றும் விற்பனை ரசீதுகள் ($processedDocumentCount சேர்க்கப்பட்டது).',
      status: stage2Status,
      actionLabelEn: 'Open documents',
      actionLabelTa: 'ஆவணங்களைத் திற',
      targetRoute: '/documents',
      aiNextStepEn:
          'Add 1 machine quotation or confirm School Uniform Bill #104.',
      aiNextStepTa: 'பள்ளி சீருடை பில் #104 விவரத்தை உறுதிப்படுத்தவும்.',
    ),
    JourneyStage(
      stepNumber: 3,
      titleEn: 'Checking your records',
      titleTa: 'பதிவுகளைச் சரிபார்த்தல்',
      descriptionEn:
          'Connecting orders, UPI receipts, and separating self-transfers.',
      descriptionTa:
          'ஆர்டர்கள், UPI வரவுகளை இணைத்து சொந்த பரிமாற்றங்களைப் பிரித்தல்.',
      status: stage3Status,
      actionLabelEn: 'Inspect evidence',
      actionLabelTa: 'ஆதாரங்களைப் பார்',
      targetRoute: '/evidence',
      aiNextStepEn:
          '1 related-party credit (₹6,000) needs a quick clarification note.',
      aiNextStepTa: '₹6,000 குடும்பப் பரிமாற்றத்திற்கு ஒரு சிறு விளக்கம் தேவை.',
    ),
    JourneyStage(
      stepNumber: 4,
      titleEn: 'Income supported by records',
      titleTa: 'ஆதாரபூர்வ வருமான மதிப்பீடு',
      descriptionEn:
          'Deterministic calculation of ₹25,000 proven monthly revenue floor.',
      descriptionTa:
          'ஆதாரங்களின் அடிப்படையில் ₹25,000 மாத வருமான அடிப்படைக் கணக்கீடு.',
      status: stage4Status,
      actionLabelEn: 'View proof',
      actionLabelTa: 'கணக்கீட்டைப் பார்',
      targetRoute: '/evidence/income-floor',
      aiNextStepEn: 'Calculation v2.4.0-det ready with full source references.',
      aiNextStepTa: 'கணக்கீடு v2.4.0-det முழு ஆதாரங்களுடன் தயார்.',
    ),
    JourneyStage(
      stepNumber: 5,
      titleEn: 'Your Business Report',
      titleTa: 'உங்கள் தொழில் அறிக்கை',
      descriptionEn:
          'Review complete lender-ready report and confirm before any sharing.',
      descriptionTa: 'வங்கிக்குத் தயாரான அறிக்கையைச் சரிபார்த்து பகிர்வை உறுதிப்படுத்தவும்.',
      status: stage5Status,
      actionLabelEn: 'Preview report',
      actionLabelTa: 'அறிக்கையைப் பார்',
      targetRoute: '/report',
      aiNextStepEn: hasDossierApproved
          ? 'Report preparation approved by entrepreneur.'
          : 'Preview report & review sharing permissions when ready.',
      aiNextStepTa: hasDossierApproved
          ? 'அறிக்கை தயாரிப்புக்கு ஒப்புதல் அளிக்கப்பட்டது.'
          : 'தயாரானதும் அறிக்கையைப் பார்வையிட்டு ஒப்புதல் அளிக்கவும்.',
    ),
  ];

  final completedCount = stages
      .where((s) => s.status == JourneyStageStatus.completed)
      .length;

  return CreditJourneySummary(
    stages: stages,
    completedCount: completedCount,
    totalCount: stages.length,
    completionRatio: completedCount / stages.length,
  );
}

final dossierApprovedProvider = NotifierProvider<DossierApprovedNotifier, bool>(
  DossierApprovedNotifier.new,
);

class DossierApprovedNotifier extends Notifier<bool> {
  @override
  bool build() => false;

  void approve() => state = true;
  void reset() => state = false;
}

final creditJourneyProvider = Provider<CreditJourneySummary>((ref) {
  final profile = ref.watch(businessProfileProvider);
  final consents = ref.watch(consentProvider);
  final docs = ref.watch(documentVaultProvider);
  final approved = ref.watch(dossierApprovedProvider);

  final hasCoreConsent =
      (consents[ConsentKey.financialRecords] ?? false) &&
      (consents[ConsentKey.documentOcr] ?? false);

  final processedCount = docs
      .where((d) => d.processingState == DocumentProcessingState.processed)
      .length;

  return computeCreditJourney(
    hasProfileAndConsent: profile.isComplete && hasCoreConsent,
    processedDocumentCount: processedCount,
    hasReviewedEvidence: false,
    hasIncomeFloorCalculated: true,
    hasDossierApproved: approved,
  );
});
