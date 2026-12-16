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
    if (ref.read(appModeProvider).isMock || !AppConfig.hasLiveBackend) return;
    state = state.copyWith(isLoading: true, clearError: true);
    try {
      final userId = await ref
          .read(workflowSessionProvider.notifier)
          .ensureSession();
      if (userId == null || userId.isEmpty) {
        state = state.copyWith(
          isLoading: false,
          errorMessage: 'Unable to create or restore business profile.',
        );
        return;
      }
      final insight = await ref
          .read(nidharaBackendServiceProvider)
          .getWeeklyInsight(userId: userId);

      final prefs = ref.read(preferencesStorageProvider);
      final ownerName =
          ref.read(appSessionProvider).ownerName ?? await prefs.getUserName();
      final revenue = (insight['revenue_inr'] is num)
          ? (insight['revenue_inr'] as num).toDouble()
          : state.declaredMonthlyRevenueInr;
      final expense = (insight['expense_inr'] is num)
          ? (insight['expense_inr'] as num).toDouble()
          : state.declaredMonthlyExpensesInr;

      state = state.copyWith(
        businessName: ownerName != null ? '$ownerName Business' : state.businessName,
        ownerName: ownerName ?? state.ownerName,
        declaredMonthlyRevenueInr: revenue,
        declaredMonthlyExpensesInr: expense,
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

  /// Fact correction endpoint is not exposed on the current backend.
  Future<bool> correctFact({
    required String factId,
    required dynamic newValue,
    String reason = 'Owner correction via mobile app',
  }) async {
    return false;
  }
}
