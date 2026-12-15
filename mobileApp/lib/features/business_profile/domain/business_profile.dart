import 'package:flutter/foundation.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/config/app_config.dart';
import '../../../core/errors/app_failure.dart';
import '../../../shared/providers/core_providers.dart';

@immutable
class ProfileFact {
  const ProfileFact({
    required this.factId,
    required this.domain,
    required this.fieldPath,
    required this.value,
    required this.availabilityStatus,
    required this.sourceType,
  });

  final String factId;
  final String domain;
  final String fieldPath;
  final dynamic value;
  final String availabilityStatus;
  final String sourceType;
}

@immutable
class BusinessProfile {
  const BusinessProfile({
    required this.id,
    required this.businessName,
    required this.ownerName,
    required this.category,
    required this.location,
    required this.operatingDurationMonths,
    required this.fundingRequirementInr,
    required this.fundingPurpose,
    required this.declaredMonthlyRevenueInr,
    required this.declaredMonthlyExpensesInr,
    required this.existingRecords,
    this.facts = const <ProfileFact>[],
    this.completenessPct = 0,
    this.populatedDomains = const <String>[],
    this.missingDomains = const <String>[],
    this.isLoading = false,
    this.errorMessage,
    this.isDemo = true,
  });

  final String id;
  final String businessName;
  final String ownerName;
  final String category;
  final String location;
  final int operatingDurationMonths;
  final double fundingRequirementInr;
  final String fundingPurpose;
  final double declaredMonthlyRevenueInr;
  final double declaredMonthlyExpensesInr;
  final List<String> existingRecords;
  final List<ProfileFact> facts;
  final double completenessPct;
  final List<String> populatedDomains;
  final List<String> missingDomains;
  final bool isLoading;
  final String? errorMessage;
  final bool isDemo;

  bool get isComplete =>
      businessName.trim().isNotEmpty &&
      ownerName.trim().isNotEmpty &&
      category.trim().isNotEmpty &&
      location.trim().isNotEmpty &&
      operatingDurationMonths > 0 &&
      fundingRequirementInr > 0;

  BusinessProfile copyWith({
    String? businessName,
    String? ownerName,
    String? category,
    String? location,
    int? operatingDurationMonths,
    double? fundingRequirementInr,
    String? fundingPurpose,
    double? declaredMonthlyRevenueInr,
    double? declaredMonthlyExpensesInr,
    List<String>? existingRecords,
    List<ProfileFact>? facts,
    double? completenessPct,
    List<String>? populatedDomains,
    List<String>? missingDomains,
    bool? isLoading,
    String? errorMessage,
    bool clearError = false,
    bool? isDemo,
  }) {
    return BusinessProfile(
      id: id,
      businessName: businessName ?? this.businessName,
      ownerName: ownerName ?? this.ownerName,
      category: category ?? this.category,
      location: location ?? this.location,
      operatingDurationMonths:
          operatingDurationMonths ?? this.operatingDurationMonths,
      fundingRequirementInr:
          fundingRequirementInr ?? this.fundingRequirementInr,
      fundingPurpose: fundingPurpose ?? this.fundingPurpose,
      declaredMonthlyRevenueInr:
          declaredMonthlyRevenueInr ?? this.declaredMonthlyRevenueInr,
      declaredMonthlyExpensesInr:
          declaredMonthlyExpensesInr ?? this.declaredMonthlyExpensesInr,
      existingRecords: existingRecords ?? this.existingRecords,
      facts: facts ?? this.facts,
      completenessPct: completenessPct ?? this.completenessPct,
      populatedDomains: populatedDomains ?? this.populatedDomains,
      missingDomains: missingDomains ?? this.missingDomains,
      isLoading: isLoading ?? this.isLoading,
      errorMessage: clearError ? null : (errorMessage ?? this.errorMessage),
      isDemo: isDemo ?? this.isDemo,
    );
  }
}

final businessProfileProvider =
    NotifierProvider<BusinessProfileNotifier, BusinessProfile>(
      BusinessProfileNotifier.new,
    );

class BusinessProfileNotifier extends Notifier<BusinessProfile> {
  @override
  BusinessProfile build() {
    ref.listen<WorkflowSessionState>(workflowSessionProvider, (prev, next) {
      if (next.sessionId.isNotEmpty &&
          prev?.sessionId != next.sessionId) {
        syncFromBackend();
      }
    });
    if (ref.read(workflowSessionProvider).sessionId.isNotEmpty) {
      Future<void>.microtask(syncFromBackend);
    }
    return const BusinessProfile(
      id: '',
      businessName: '',
      ownerName: '',
      category: 'Pending Intake',
      location: 'Pending Intake',
      operatingDurationMonths: 0,
      fundingRequirementInr: 0,
      fundingPurpose: 'Pending Intake',
      declaredMonthlyRevenueInr: 0,
      declaredMonthlyExpensesInr: 0,
      existingRecords: <String>[],
      isDemo: false,
    );
  }

  void updateProfile(BusinessProfile updated) {
    state = updated;
  }

  void updateFundingGoal(double amount, String purpose) {
    state = state.copyWith(
      fundingRequirementInr: amount,
      fundingPurpose: purpose,
    );
  }

  /// Syncs profile fields, completeness, and facts from the live Intake Session.
  Future<void> syncFromBackend() async {
    if (!AppConfig.hasLiveBackend) return;
    state = state.copyWith(isLoading: true, clearError: true);
    try {
      final sessionId = await ref
          .read(workflowSessionProvider.notifier)
          .ensureSession();
      if (sessionId == null || sessionId.isEmpty) {
        state = state.copyWith(
          isLoading: false,
          errorMessage: 'Unable to start or resume an Intake session.',
        );
        return;
      }
      final data = await ref
          .read(nidharaBackendServiceProvider)
          .getIntakeSession(sessionId: sessionId, includeHistory: false);

      final comp = (data['completeness'] as Map<String, dynamic>?) ??
          const <String, dynamic>{};
      final compPct = (comp['completeness_pct'] is num)
          ? (comp['completeness_pct'] as num).toDouble()
          : 0.0;
      final populated = ((comp['populated_domains'] as List<dynamic>?) ??
              const <dynamic>[])
          .map((e) => e.toString())
          .toList();
      final missing = ((comp['missing_domains'] as List<dynamic>?) ??
              const <dynamic>[])
          .map((e) => e.toString())
          .toList();

      final rawFacts =
          (data['profile_facts'] as List<dynamic>?) ?? const <dynamic>[];
      final parsedFacts = <ProfileFact>[];

      String? ownerName;
      String? businessName;
      String? location;
      String? category;
      String? products;
      String? fundingPurpose;
      double? monthlyRevenue;
      double? monthlyExpenses;
      double? fundingGoal;

      for (final raw in rawFacts) {
        if (raw is! Map<String, dynamic>) continue;
        final avail = (raw['availability_status'] ?? '').toString();
        if (avail == 'UNKNOWN') continue;
        final path = (raw['field_path'] ?? '').toString();
        final domain = (raw['domain'] ?? '').toString();
        final val = raw['value'];
        if (val == null) continue;
        final strVal = val.toString().trim();
        if (strVal.isEmpty) continue;

        parsedFacts.add(
          ProfileFact(
            factId: (raw['fact_id'] ?? '').toString(),
            domain: domain,
            fieldPath: path,
            value: val,
            availabilityStatus: avail,
            sourceType: (raw['source_type'] ?? 'OWNER_DECLARED').toString(),
          ),
        );

        if (path == 'owner_identity.full_name' || domain == 'owner_identity') {
          ownerName ??= strVal;
        } else if (path == 'business_identity.trade_name' ||
            domain == 'business_identity') {
          businessName ??= strVal;
        } else if (path == 'business_location.city' ||
            domain == 'business_location') {
          location ??= strVal;
        } else if (path == 'business_operations.activity_description' ||
            path == 'business_identity.sector' ||
            path == 'business_identity.business_type') {
          category ??= strVal;
        } else if (path == 'products_services.items_sold' ||
            path == 'products_services.primary_offerings' ||
            domain == 'products_services') {
          products ??= strVal;
        } else if (domain == 'credit_requirements' &&
            num.tryParse(strVal) != null) {
          fundingGoal ??= num.tryParse(strVal)?.toDouble();
        } else if (domain == 'credit_requirements') {
          fundingPurpose ??= strVal;
        } else if (domain == 'revenue' && num.tryParse(strVal) != null) {
          monthlyRevenue ??= num.tryParse(strVal)?.toDouble();
        } else if (domain == 'expenses' && num.tryParse(strVal) != null) {
          monthlyExpenses ??= num.tryParse(strVal)?.toDouble();
        }
      }

      state = state.copyWith(
        businessName: businessName ??
            (ownerName != null ? '$ownerName Business' : state.businessName),
        ownerName: ownerName ?? state.ownerName,
        location: location ?? state.location,
        category: category ?? products ?? state.category,
        fundingPurpose: fundingPurpose ?? state.fundingPurpose,
        fundingRequirementInr: fundingGoal ?? state.fundingRequirementInr,
        declaredMonthlyRevenueInr:
            monthlyRevenue ?? state.declaredMonthlyRevenueInr,
        declaredMonthlyExpensesInr:
            monthlyExpenses ?? state.declaredMonthlyExpensesInr,
        facts: parsedFacts,
        completenessPct: compPct,
        populatedDomains: populated,
        missingDomains: missing,
        isLoading: false,
        clearError: true,
        isDemo: false,
      );
    } on AppFailure catch (e) {
      state = state.copyWith(isLoading: false, errorMessage: e.message);
    } catch (e) {
      state = state.copyWith(
        isLoading: false,
        errorMessage: 'Failed to load business profile: $e',
      );
    }
  }

  /// Sends a fact correction to PATCH /api/v1/intake/sessions/{id}/profile/facts/{fact_id}.
  Future<bool> correctFact({
    required String factId,
    required dynamic newValue,
    String reason = 'Owner correction via mobile app',
  }) async {
    if (!AppConfig.hasLiveBackend) return false;
    final sessionId = ref.read(workflowSessionProvider).sessionId;
    if (sessionId.isEmpty) return false;
    await ref
        .read(nidharaBackendServiceProvider)
        .correctProfileFact(
          sessionId: sessionId,
          factId: factId,
          newValue: newValue,
          reason: reason,
        );
    await syncFromBackend();
    return true;
  }
}
