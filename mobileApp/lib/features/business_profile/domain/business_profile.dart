import 'package:flutter/foundation.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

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
    return const BusinessProfile(
      id: 'demo-sri-lakshmi-tailoring',
      businessName: 'Sri Lakshmi Tailoring',
      ownerName: 'Lakshmi Narayanan',
      category: 'Tailoring & Apparel Stitching',
      location: 'Madurai, Tamil Nadu',
      operatingDurationMonths: 48,
      fundingRequirementInr: 150000,
      fundingPurpose: '2 industrial sewing machines & festive fabric stock',
      declaredMonthlyRevenueInr: 80000,
      declaredMonthlyExpensesInr: 42000,
      existingRecords: <String>[
        'UPI merchant QR receipts',
        'Savings bank statement (6 months)',
        'Wholesale cloth supplier bills',
        'Handwritten order notebook',
      ],
      isDemo: true,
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
}
