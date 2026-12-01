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
    assessmentPeriod: 'November 2026 (Demo Cycle)',
    ownerDeclaredRevenueInr: 80000,
    supportedRevenueFloorInr: 25000,
    underReviewInr: 18000,
    unsupportedInr: 22000,
    excludedNonBusinessInr: 15000,
    estimatedCashActivityMinInr: 32000,
    estimatedCashActivityMaxInr: 45000,
    costReconstructionNoteEn:
        'Estimated from corroborated cloth & thread purchases (₹14,000) and electricity bills. '
        'A fabric purchase is not proof that a sale occurred — this range is kept separate from proven revenue.',
    costReconstructionNoteTa:
        'ஆதாரபூர்வமான துணி கொள்முதல் (₹14,000) மற்றும் மின் கட்டண அடிப்படையில் கணிக்கப்பட்டது. '
        'துணி வாங்கியது விற்பனை நடந்ததற்கான ஆதாரம் அல்ல — இது நிரூபிக்கப்பட்ட வருமானத்துடன் சேர்க்கப்படவில்லை.',
    isDemoData: true,
    records: <EvidenceClaimRecord>[
      EvidenceClaimRecord(
        id: 'ev-1',
        titleEn: 'Bridal & Boutique UPI Receipts (2 instalments for 1 order)',
        titleTa: 'மணப்பெண் ஆடை UPI வரவுகள் (1 ஆர்டருக்கு 2 தவணைகள்)',
        amountInr: 14500,
        classification: ClaimClassification.supportedRevenue,
        tier: EvidenceTier.t2,
        independentSources: <String>[
          'Indian Bank UPI Credits (₹6,000 + ₹8,500)',
          'Tailoring Order #98 Measurement Slip',
        ],
        explanationEn: 'Two instalment payments (₹6,000 advance + ₹8,500 delivery) belong to one sale order #98 and are counted once as ₹14,500.',
        explanationTa: 'முன்பணம் ₹6,000 மற்றும் டெலிவரி ₹8,500 ஆகிய இரண்டும் ஒரே ஆர்டர் #98-க்கானவை; ₹14,500 ஆக ஒருமுறை மட்டுமே கணக்கிடப்பட்டது.',
        isInstalmentGroup: true,
        instalmentCount: 2,
      ),
      EvidenceClaimRecord(
        id: 'ev-2',
        titleEn: 'School Uniform Alteration Batch #104',
        titleTa: 'பள்ளி சீருடை தையல் தொகுப்பு #104',
        amountInr: 10500,
        classification: ClaimClassification.supportedRevenue,
        tier: EvidenceTier.t3,
        independentSources: <String>[
          'Invoice #104 (Customer copy)',
          'Matching cloth purchase & delivery register',
        ],
        explanationEn: 'Supported by signed invoice and matching raw material consumption.',
        explanationTa: 'கையொப்பமிட்ட பில் மற்றும் துணி பயன்பாட்டுப் பதிவால் ஆதரிக்கப்பட்டது.',
      ),
      EvidenceClaimRecord(
        id: 'ev-3',
        titleEn: 'Related-Party Transfer from Spouse Account',
        titleTa: 'குடும்ப உறுப்பினர் கணக்கிலிருந்து வந்த தொகை',
        amountInr: 6000,
        classification: ClaimClassification.underReview,
        tier: EvidenceTier.t3,
        independentSources: <String>['Indian Bank Credit Entry'],
        explanationEn: 'Related-party transfers are not assumed fraudulent, but need clarification to confirm whether this was customer repayment or household support.',
        explanationTa: 'குடும்பப் பரிமாற்றம் தவறானது எனக் கருதப்படவில்லை; ஆனால் இது தொழில் வருமானமா என்பதை உறுதிப்படுத்த விளக்கம் தேவை.',
        flagReason: 'Related-party clarification requested',
        isRelatedParty: true,
      ),
      EvidenceClaimRecord(
        id: 'ev-4',
        titleEn: 'Handwritten Daily Notebook Cash Entries',
        titleTa: 'கையெழுத்து நோட்டு தினசரி ரொக்கப் பதிவுகள்',
        amountInr: 12000,
        classification: ClaimClassification.underReview,
        tier: EvidenceTier.t3,
        independentSources: <String>['Handwritten Ledger Page 14'],
        explanationEn:
            'Awaiting matching customer phone receipts or cash deposit slips.',
        explanationTa: 'வாடிக்கையாளர் ரசீது அல்லது வங்கி டெபாசிட் சீட்டுடன் பொருத்த வேண்டியுள்ளது.',
        flagReason: 'Needs secondary corroboration',
      ),
      EvidenceClaimRecord(
        id: 'ev-5',
        titleEn: 'Unlinked Verbal Cash Sales Claim',
        titleTa: 'ஆதாரமில்லாத ரொக்க விற்பனைக் கூற்று',
        amountInr: 22000,
        classification: ClaimClassification.unsupported,
        tier: EvidenceTier.t4,
        independentSources: <String>['Owner verbal declaration only'],
        explanationEn: 'Self-declared amount without receipts, orders, or bank deposits yet.',
        explanationTa:
            'ரசீது, ஆர்டர் அல்லது வங்கிப் பதிவு இல்லாத சுய-அறிவிப்புத் தொகை.',
        flagReason: 'Self-declared only (T4)',
      ),
      EvidenceClaimRecord(
        id: 'ev-6',
        titleEn: 'Circular Self-Transfer Between Own Accounts',
        titleTa: 'சொந்த கணக்குகளுக்கு இடையிலான சுழற்சி பரிமாற்றம்',
        amountInr: 10000,
        classification: ClaimClassification.excludedNonBusiness,
        tier: EvidenceTier.t1,
        independentSources: <String>['Bank debit + same-day credit'],
        explanationEn: 'Money moved between your own savings and current accounts is excluded so revenue is not inflated.',
        explanationTa: 'உங்கள் சொந்த கணக்குகளுக்கு இடையிலான பரிமாற்றம் வருமானமாகக் கணக்கிடப்படவில்லை.',
        flagReason: 'Suspected circular self-transfer',
        isCircularTransfer: true,
      ),
      EvidenceClaimRecord(
        id: 'ev-7',
        titleEn: 'Duplicate Supplier / Receipt Scan #214-B',
        titleTa: 'இரட்டை ரசீது நகல் #214-B',
        amountInr: 5000,
        classification: ClaimClassification.excludedNonBusiness,
        tier: EvidenceTier.t4,
        independentSources: <String>['Duplicate upload match'],
        explanationEn: 'Matched an existing bill hash and excluded to prevent double counting.',
        explanationTa: 'ஏற்கனவே உள்ள பில்லுடன் பொருந்துவதால் இரட்டைக் கணக்கீடு தவிர்க்கப்பட்டது.',
        flagReason: 'Duplicate evidence detected',
        isDuplicate: true,
      ),
    ],
    agentEvents: <AgentActivityEvent>[
      AgentActivityEvent(
        id: 'ag-1',
        agent: NidharaAgentType.intake,
        status: AgentActivityStatus.completed,
        simpleSummaryEn: 'Captured Sri Lakshmi Tailoring profile & ₹1,50,000 machine upgrade need in Tamil.',
        simpleSummaryTa: 'ஸ்ரீ லட்சுமி தையலக விவரங்கள் & ₹1,50,000 இயந்திரத் தேவை தமிழில் பதிவு செய்யப்பட்டது.',
        technicalDetail: 'IntakeState: business_id=demo-sri-lakshmi-tailoring | locale=ta | consent_scope=4/5',
        timestampLabel: 'Done',
      ),
      AgentActivityEvent(
        id: 'ag-2',
        agent: NidharaAgentType.evidence,
        status: AgentActivityStatus.completed,
        simpleSummaryEn: 'Linked 2 UPI instalments to Order #98 and matched cloth bills from Madurai Silk Mills.',
        simpleSummaryTa: 'ஆர்டர் #98-க்கான 2 UPI தவணைகள் மற்றும் மதுரை சில்க் மில்ஸ் பில்கள் இணைக்கப்பட்டன.',
        technicalDetail: 'EvidenceGraph: 8 nodes, 7 edges | merged_instalments=2 -> 1 sale (₹14,500)',
        timestampLabel: 'Done',
      ),
      AgentActivityEvent(
        id: 'ag-3',
        agent: NidharaAgentType.verification,
        status: AgentActivityStatus.attentionNeeded,
        simpleSummaryEn: 'Excluded ₹10,000 self-transfer & 1 duplicate scan. Flagged ₹6,000 family transfer for your note.',
        simpleSummaryTa: '₹10,000 சொந்த பரிமாற்றம் & 1 இரட்டை பில் நீக்கப்பட்டது. ₹6,000 குடும்பப் பரிமாற்றத்திற்கு விளக்கம் தேவை.',
        technicalDetail: 'VerificationRules: circular_transfer=1, duplicate_doc=1, related_party_review=1',
        timestampLabel: '1 note',
      ),
      AgentActivityEvent(
        id: 'ag-4',
        agent: NidharaAgentType.caseAgent,
        status: AgentActivityStatus.active,
        simpleSummaryEn: 'Matched preliminary MUDRA & PMEGP options; waiting for 1 bank/order clarification before final report.',
        simpleSummaryTa: 'MUDRA & PMEGP திட்டங்கள் பொருத்தப்பட்டுள்ளன; இறுதி அறிக்கைக்கு 1 விளக்கம் காத்திருக்கிறது.',
        technicalDetail: 'CaseOrchestrator: readiness_steps=3/5 | deterministic_floor=₹25,000 (v2.4.0-det)',
        timestampLabel: 'In progress',
      ),
    ],
  );
});

final evidenceGraphProvider =
    Provider<({List<EvidenceGraphNode> nodes, List<EvidenceGraphEdge> edges})>((
      ref,
    ) {
      return const (
        nodes: <EvidenceGraphNode>[
          EvidenceGraphNode(
            id: 'owner',
            label: 'Sri Lakshmi Tailoring (Owner)',
            role: GraphNodeRole.owner,
            amountInr: null,
            tier: EvidenceTier.t1,
          ),
          EvidenceGraphNode(
            id: 'cust-1',
            label: 'Customer: Meenakshi Bridal Boutique',
            role: GraphNodeRole.customer,
            amountInr: 14500,
            tier: EvidenceTier.t2,
          ),
          EvidenceGraphNode(
            id: 'ord-98',
            label: 'Order #98 • 12 Custom Blouses',
            role: GraphNodeRole.order,
            amountInr: 14500,
            tier: EvidenceTier.t2,
            note: 'Consolidated 2 instalments into 1 sale',
          ),
          EvidenceGraphNode(
            id: 'pay-1',
            label: 'Advance UPI (Nov 18)',
            role: GraphNodeRole.payment,
            amountInr: 6000,
            tier: EvidenceTier.t1,
          ),
          EvidenceGraphNode(
            id: 'pay-2',
            label: 'Final Delivery UPI (Nov 25)',
            role: GraphNodeRole.payment,
            amountInr: 8500,
            tier: EvidenceTier.t1,
          ),
          EvidenceGraphNode(
            id: 'bank-1',
            label: 'Indian Bank Savings Credits',
            role: GraphNodeRole.bankTransaction,
            amountInr: 14500,
            tier: EvidenceTier.t1,
          ),
          EvidenceGraphNode(
            id: 'sup-1',
            label: 'Supplier: Madurai Silk Mills',
            role: GraphNodeRole.supplier,
            amountInr: 8500,
            tier: EvidenceTier.t2,
          ),
          EvidenceGraphNode(
            id: 'exp-1',
            label: 'Cloth & Lining Expense (#MSM-214)',
            role: GraphNodeRole.expense,
            amountInr: 8500,
            tier: EvidenceTier.t2,
          ),
        ],
        edges: <EvidenceGraphEdge>[
          EvidenceGraphEdge(
            fromId: 'cust-1',
            toId: 'ord-98',
            relationship: 'Placed 1 stitching order',
            isHighlighted: true,
          ),
          EvidenceGraphEdge(
            fromId: 'ord-98',
            toId: 'pay-1',
            relationship: 'Instalment 1 of 2 (Advance)',
          ),
          EvidenceGraphEdge(
            fromId: 'ord-98',
            toId: 'pay-2',
            relationship: 'Instalment 2 of 2 (Delivery)',
          ),
          EvidenceGraphEdge(
            fromId: 'pay-1',
            toId: 'bank-1',
            relationship: 'Settled to bank',
          ),
          EvidenceGraphEdge(
            fromId: 'pay-2',
            toId: 'bank-1',
            relationship: 'Settled to bank',
          ),
          EvidenceGraphEdge(
            fromId: 'owner',
            toId: 'sup-1',
            relationship: 'Purchased raw cloth',
          ),
          EvidenceGraphEdge(
            fromId: 'sup-1',
            toId: 'exp-1',
            relationship: 'Invoice MSM-214',
          ),
        ],
      );
    });

final incomeFloorProofProvider = Provider<IncomeFloorProof>((ref) {
  return const IncomeFloorProof(
    assessmentPeriod: '01 Nov 2026 – 30 Nov 2026',
    supportedRevenueFloorInr: 25000,
    ownerDeclaredRevenueInr: 80000,
    acceptedRecordCount: 2,
    excludedRecordCount: 4,
    evidenceCoveragePercent: 31,
    dataSources: <String>[
      'Indian Bank Savings Statement (PDF • T1)',
      'Order #98 UPI Corroborated Receipts (T2)',
      'School Uniform Invoice #104 + Cloth Register (T3)',
    ],
    assumptions: <String>[
      'Deterministic backend sum only; no LLM-generated figures.',
      'Instalment payments sharing an order ID are grouped into one sale.',
      'Cost-side cash estimate (₹32k–₹45k) is excluded from revenue floor.',
    ],
    excludedReasons: <String>[
      '₹10,000 excluded: Circular self-transfer between owner accounts',
      '₹5,000 excluded: Duplicate supplier receipt upload',
      '₹6,000 held for review: Related-party transfer needing clarification',
      '₹22,000 excluded from floor: Self-declared cash claims without proof',
    ],
    calculationVersion: 'nidhara-floor-engine v2.4.0-det',
    calculatedAtIso: '2026-12-01T17:45:00+05:30',
  );
});
