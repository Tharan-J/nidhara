import 'package:flutter/foundation.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/config/app_config.dart';
import '../../../shared/providers/core_providers.dart';

enum PreliminaryMatchStatus {
  potentialMatch('Potential Match', 'ஆரம்பப் பொருத்தம்'),
  needsMoreRecords('Needs More Records', 'கூடுதல் ஆவணங்கள் தேவை'),
  guaranteeSupport('Credit Guarantee Cover', 'கடன் உத்தரவாதத் திட்டம்');

  const PreliminaryMatchStatus(this.labelEn, this.labelTa);
  final String labelEn;
  final String labelTa;

  String labelForLanguage(String lang) => lang == 'ta' ? labelTa : labelEn;
}

@immutable
class SchemeOpportunity {
  const SchemeOpportunity({
    required this.id,
    required this.name,
    required this.shortTag,
    required this.isGuaranteeScheme,
    required this.purposeEn,
    required this.purposeTa,
    required this.matchStatus,
    required this.officialSourceName,
    required this.officialSourceUrl,
    required this.verifiedTermsSummary,
    required this.satisfiedRequirements,
    required this.missingRequirements,
    required this.unverifiedRequirements,
    required this.nextActionEn,
    required this.nextActionTa,
  });

  final String id;
  final String name;
  final String shortTag;
  final bool isGuaranteeScheme;
  final String purposeEn;
  final String purposeTa;
  final PreliminaryMatchStatus matchStatus;
  final String officialSourceName;
  final String officialSourceUrl;
  final String? verifiedTermsSummary;
  final List<String> satisfiedRequirements;
  final List<String> missingRequirements;
  final List<String> unverifiedRequirements;
  final String nextActionEn;
  final String nextActionTa;

  String purposeForLanguage(String lang) =>
      lang == 'ta' ? purposeTa : purposeEn;
  String nextActionForLanguage(String lang) =>
      lang == 'ta' ? nextActionTa : nextActionEn;
}

final schemesProvider = Provider<List<SchemeOpportunity>>((ref) {
  return const <SchemeOpportunity>[
    SchemeOpportunity(
      id: 'mudra-kishore',
      name: 'Pradhan Mantri MUDRA Yojana (PMMY)',
      shortTag: 'Direct Micro-Enterprise Loan Scheme',
      isGuaranteeScheme: false,
      purposeEn: 'Collateral-free working capital and equipment support for non-corporate, non-farm micro businesses like tailoring units.',
      purposeTa: 'தையலகம் போன்ற சிறு தொழில்களுக்கு பிணையில்லாத இயந்திரம் மற்றும் மூலதனக் கடன் உதவி.',
      matchStatus: PreliminaryMatchStatus.potentialMatch,
      officialSourceName: 'mudra.org.in / udyamimitra.in',
      officialSourceUrl: 'https://www.mudra.org.in/',
      verifiedTermsSummary: 'Category limits per PMMY guidelines: Shishu up to ₹50,000; Kishore ₹50,001 to ₹5,00,000. Interest rate is set by the lending bank.',
      satisfiedRequirements: <String>[
        'Non-farm micro-enterprise (Tailoring unit)',
        'Business operating history > 1 year (4 years declared)',
        'Bank statement & UPI business trail started',
      ],
      missingRequirements: <String>[
        'Udyam Registration Certificate (free online registration)',
        'Quotation for 2 industrial sewing machines',
      ],
      unverifiedRequirements: <String>[
        'Consistency check on ₹6,000 related-party credit',
      ],
      nextActionEn: 'Add machine quotation & clarify 1 bank entry',
      nextActionTa: 'தையல் இயந்திர விலைப்பட்டியல் சேர்க்கவும்',
    ),
    SchemeOpportunity(
      id: 'pmegp',
      name: 'PMEGP (Prime Minister Employment Generation Programme)',
      shortTag: 'Subsidy-Linked Self-Employment Scheme',
      isGuaranteeScheme: false,
      purposeEn: 'Supports new manufacturing or service micro-units with margin money subsidy subject to KVIC / DIC approval.',
      purposeTa: 'புதிய அல்லது விரிவாக்க உற்பத்தி / சேவை சிறு தொழில்களுக்கான மானியக் கடன் திட்டம்.',
      matchStatus: PreliminaryMatchStatus.needsMoreRecords,
      officialSourceName: 'kviconline.gov.in',
      officialSourceUrl: 'https://www.kviconline.gov.in/pmegpeportal/',
      verifiedTermsSummary: 'Actual subsidy % (15%–35%) and final sanction depend on urban/rural location, applicant category, and project appraisal.',
      satisfiedRequirements: <String>[
        'Manufacturing/tailoring activity eligible under KVIC list',
      ],
      missingRequirements: <String>[
        'Project report for expansion capacity',
        'EDP training certificate (can be completed post-selection)',
      ],
      unverifiedRequirements: <String>[
        'Confirm whether unit is new expansion or existing unit eligibility',
      ],
      nextActionEn: 'Review eligibility conditions with DIC / KVIC guide',
      nextActionTa: 'தகுதி நிபந்தனைகளைச் சரிபார்க்கவும்',
    ),
    SchemeOpportunity(
      id: 'standup-india',
      name: 'Stand-Up India Scheme',
      shortTag: 'Greenfield Enterprise Scheme',
      isGuaranteeScheme: false,
      purposeEn: 'Facilitates bank loans for women and SC/ST entrepreneurs setting up a first-time greenfield enterprise.',
      purposeTa: 'பெண் தொழில்முனைவோர் மற்றும் SC/ST பிரிவினர் புதிய தொழில் தொடங்க வங்கிக் கடன் உதவி.',
      matchStatus: PreliminaryMatchStatus.needsMoreRecords,
      officialSourceName: 'standupmitra.in',
      officialSourceUrl: 'https://www.standupmitra.in/',
      verifiedTermsSummary: 'Statutory scheme range is ₹10 lakh to ₹1 crore for greenfield projects; not applicable for existing ₹1.5 lakh expansion loans.',
      satisfiedRequirements: <String>['Woman-led micro enterprise profile'],
      missingRequirements: <String>[
        'Applies only to greenfield loans above ₹10,00,000 (current need is ₹1,50,000)',
      ],
      unverifiedRequirements: <String>[
        'Confirm if planning a larger greenfield tailoring unit later',
      ],
      nextActionEn: 'Keep for future expansion above ₹10 lakh',
      nextActionTa: 'எதிர்கால பெரிய விரிவாக்கத்திற்கு வைத்துக்கொள்ளவும்',
    ),
    SchemeOpportunity(
      id: 'cgtmse',
      name: 'CGTMSE Credit Guarantee Cover',
      shortTag: 'Lender Guarantee Scheme (Not a Direct Loan)',
      isGuaranteeScheme: true,
      purposeEn: 'Provides credit guarantee coverage to partner banks so they can extend collateral-free MSE loans.',
      purposeTa: 'பிணையில்லாமல் சிறு தொழில் கடன் வழங்க வங்கிகளுக்கு உத்தரவாதம் அளிக்கும் திட்டம் (நேரடி கடன் அல்ல).',
      matchStatus: PreliminaryMatchStatus.guaranteeSupport,
      officialSourceName: 'cgtmse.in',
      officialSourceUrl: 'https://www.cgtmse.in/',
      verifiedTermsSummary: 'Applied by the lending bank/NBFC on your behalf; guarantee fee and terms depend on lender policy.',
      satisfiedRequirements: <String>[
        'Eligible MSE manufacturing/service segment',
      ],
      missingRequirements: <String>[
        'Udyam Registration required by partner lender',
      ],
      unverifiedRequirements: <String>[
        'Lender-specific credit appraisal & repayment capacity review',
      ],
      nextActionEn: 'Ask partner bank if MUDRA or CGTMSE cover applies',
      nextActionTa: 'வங்கியிடம் உத்தரவாத வசதி பற்றி கேட்கவும்',
    ),
  ];
});

@immutable
class SchemeCatalogueItem {
  const SchemeCatalogueItem({
    required this.schemeCode,
    required this.schemeName,
    required this.governmentLevel,
    required this.implementingAgency,
    required this.schemeType,
    required this.whoApplies,
    this.creditFacilityMaxRaw,
    this.subsidyRateRaw,
    this.collateralRule,
    this.officialSourceUrl,
    this.applicationProcedure,
    this.requiredDocuments = const <String>[],
    this.eligibilityRules = const <String>[],
  });

  final String schemeCode;
  final String schemeName;
  final String governmentLevel;
  final String implementingAgency;
  final String schemeType;
  final String whoApplies;
  final String? creditFacilityMaxRaw;
  final String? subsidyRateRaw;
  final String? collateralRule;
  final String? officialSourceUrl;
  final String? applicationProcedure;
  final List<String> requiredDocuments;
  final List<String> eligibilityRules;

  factory SchemeCatalogueItem.fromJson(Map<String, dynamic> json) {
    return SchemeCatalogueItem(
      schemeCode: json['scheme_code'] as String? ?? '',
      schemeName: json['scheme_name'] as String? ?? '',
      governmentLevel: json['government_level'] as String? ?? '',
      implementingAgency: json['implementing_agency'] as String? ?? '',
      schemeType: json['scheme_type'] as String? ?? '',
      whoApplies: json['who_applies'] as String? ?? '',
      creditFacilityMaxRaw:
          json['credit_facility_max_raw'] as String? ??
          (json['credit_facility_max_inr'] != null
              ? '₹${json['credit_facility_max_inr']}'
              : null),
      subsidyRateRaw:
          json['subsidy_rate_raw'] as String? ??
          (json['subsidy_rate_pct'] != null
              ? '${json['subsidy_rate_pct']}%'
              : null),
      collateralRule: json['collateral_rule'] as String?,
      officialSourceUrl: json['official_source_url'] as String?,
      applicationProcedure: json['application_procedure'] as String?,
      requiredDocuments: (json['required_documents'] as List<dynamic>?)
              ?.map((e) => e.toString())
              .toList() ??
          const <String>[],
      eligibilityRules: (json['eligibility_rules'] as List<dynamic>?)
              ?.map((e) => e.toString())
              .toList() ??
          ((json['eligibility_rules_json'] is List)
              ? (json['eligibility_rules_json'] as List)
                  .whereType<Map>()
                  .map((e) => '${e['label'] ?? e['field'] ?? ''}: ${e['value'] ?? ''}')
                  .toList()
              : (json['eligibility_rules_json'] is Map)
              ? (json['eligibility_rules_json'] as Map).entries
                  .map((e) => '${e.key}: ${e.value}')
                  .toList()
              : const <String>[]),
    );
  }
}

@immutable
class SchemeCatalogueState {
  const SchemeCatalogueState({
    this.schemes = const <SchemeCatalogueItem>[],
    this.isLoading = false,
    this.errorMessage,
    this.selectedCategory,
    this.searchQuery = '',
  });

  final List<SchemeCatalogueItem> schemes;
  final bool isLoading;
  final String? errorMessage;
  final String? selectedCategory;
  final String searchQuery;

  SchemeCatalogueState copyWith({
    List<SchemeCatalogueItem>? schemes,
    bool? isLoading,
    String? errorMessage,
    bool clearError = false,
    String? selectedCategory,
    bool clearCategory = false,
    String? searchQuery,
  }) {
    return SchemeCatalogueState(
      schemes: schemes ?? this.schemes,
      isLoading: isLoading ?? this.isLoading,
      errorMessage: clearError ? null : (errorMessage ?? this.errorMessage),
      selectedCategory: clearCategory ? null : (selectedCategory ?? this.selectedCategory),
      searchQuery: searchQuery ?? this.searchQuery,
    );
  }
}

final schemeCatalogueNotifierProvider =
    NotifierProvider<SchemeCatalogueNotifier, SchemeCatalogueState>(
      SchemeCatalogueNotifier.new,
    );

class SchemeCatalogueNotifier extends Notifier<SchemeCatalogueState> {
  @override
  SchemeCatalogueState build() {
    Future<void>.microtask(fetchCatalogue);
    return const SchemeCatalogueState(isLoading: true);
  }

  Future<void> fetchCatalogue({String? query, String? category}) async {
    state = state.copyWith(
      isLoading: true,
      clearError: true,
      searchQuery: query,
      selectedCategory: category,
      clearCategory: category == null,
    );
    if (ref.read(appModeProvider).isMock || !AppConfig.hasLiveBackend) {
      state = state.copyWith(isLoading: false);
      return;
    }
    try {
      final backend = ref.read(nidharaBackendServiceProvider);
      final rawList = await backend.listSchemes();
      var items = rawList
          .map((e) => SchemeCatalogueItem.fromJson(e))
          .toList();
      if (category != null && category.trim().isNotEmpty) {
        final cat = category.trim().toLowerCase();
        items = items
            .where((s) => s.schemeType.toLowerCase() == cat)
            .toList();
      }
      if (query != null && query.trim().isNotEmpty) {
        final q = query.trim().toLowerCase();
        items = items
            .where(
              (s) =>
                  s.schemeName.toLowerCase().contains(q) ||
                  s.schemeCode.toLowerCase().contains(q) ||
                  s.schemeType.toLowerCase().contains(q),
            )
            .toList();
      }
      state = state.copyWith(schemes: items, isLoading: false);
    } catch (e) {
      state = state.copyWith(
        isLoading: false,
        errorMessage: 'Could not load schemes from server: $e',
      );
    }
  }
}
