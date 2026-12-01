import 'package:flutter/foundation.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/errors/app_failure.dart';
import '../../../shared/models/evidence_models.dart';

enum LedgerEntryType { sale, expense }

enum LedgerCategory {
  cashSale('Cash sales', 'ரொக்க விற்பனை'),
  upiSale('UPI sales', 'UPI விற்பனை'),
  otherIncome('Other business income', 'பிற தொழில் வருமானம்'),
  purchases('Fabric & stock purchase', 'துணி & பொருள் கொள்முதல்'),
  rent('Shop rent', 'கடை வாடகை'),
  electricity('Electricity bill', 'மின்சாரக் கட்டணம்'),
  labour('Tailor / helper wages', 'தையல்காரர் கூலி'),
  otherExpense('Other operating expense', 'பிற இயக்கச் செலவு');

  const LedgerCategory(this.labelEn, this.labelTa);

  final String labelEn;
  final String labelTa;

  bool get isIncome =>
      this == cashSale || this == upiSale || this == otherIncome;

  String labelForLanguage(String langCode) =>
      langCode == 'ta' ? labelTa : labelEn;
}

@immutable
class LedgerEntry {
  const LedgerEntry({
    required this.id,
    required this.idempotencyKey,
    required this.type,
    required this.category,
    required this.amountInr,
    required this.date,
    required this.description,
    required this.tier,
    this.isSelfDeclared = true,
    this.sourceDocumentId,
  });

  final String id;
  final String idempotencyKey;
  final LedgerEntryType type;
  final LedgerCategory category;
  final double amountInr;
  final DateTime date;
  final String description;
  final EvidenceTier tier;
  final bool isSelfDeclared;
  final String? sourceDocumentId;
}

@immutable
class LedgerDraft {
  const LedgerDraft({
    required this.idempotencyKey,
    required this.type,
    required this.category,
    required this.amountInr,
    required this.date,
    required this.description,
  });

  final String idempotencyKey;
  final LedgerEntryType type;
  final LedgerCategory category;
  final double amountInr;
  final DateTime date;
  final String description;

  void validate() {
    if (amountInr <= 0) {
      throw const ValidationFailure(
        'Amount must be greater than zero.',
        code: 'INVALID_AMOUNT',
      );
    }
    if (amountInr > 10000000) {
      throw const ValidationFailure(
        'Amount exceeds single entry limit. Please verify.',
        code: 'AMOUNT_TOO_LARGE',
      );
    }
    if (description.trim().isEmpty) {
      throw const ValidationFailure(
        'Please enter a short purpose or note.',
        code: 'MISSING_DESCRIPTION',
      );
    }
  }
}

class LedgerState {
  const LedgerState({
    required this.entries,
    required this.processedIdempotencyKeys,
  });

  final List<LedgerEntry> entries;
  final Set<String> processedIdempotencyKeys;

  double get totalRecordedSales => entries
      .where((e) => e.type == LedgerEntryType.sale)
      .fold(0, (sum, e) => sum + e.amountInr);

  double get totalRecordedExpenses => entries
      .where((e) => e.type == LedgerEntryType.expense)
      .fold(0, (sum, e) => sum + e.amountInr);
}

final businessLedgerProvider =
    NotifierProvider<BusinessLedgerNotifier, LedgerState>(
      BusinessLedgerNotifier.new,
    );

class BusinessLedgerNotifier extends Notifier<LedgerState> {
  @override
  LedgerState build() {
    final now = DateTime(2026, 12, 1);
    return LedgerState(
      processedIdempotencyKeys: const <String>{
        'seed-sale-1',
        'seed-sale-2',
        'seed-exp-1',
        'seed-exp-2',
      },
      entries: <LedgerEntry>[
        LedgerEntry(
          id: 'led-1',
          idempotencyKey: 'seed-sale-1',
          type: LedgerEntryType.sale,
          category: LedgerCategory.upiSale,
          amountInr: 14500,
          date: now.subtract(const Duration(days: 2)),
          description: 'Bridal blouse & uniform stitching batch (UPI)',
          tier: EvidenceTier.t2,
          isSelfDeclared: false,
          sourceDocumentId: 'doc-bank-nov',
        ),
        LedgerEntry(
          id: 'led-2',
          idempotencyKey: 'seed-sale-2',
          type: LedgerEntryType.sale,
          category: LedgerCategory.cashSale,
          amountInr: 10500,
          date: now.subtract(const Duration(days: 4)),
          description: 'School uniform alteration orders (invoice #104)',
          tier: EvidenceTier.t3,
          isSelfDeclared: false,
          sourceDocumentId: 'doc-inv-104',
        ),
        LedgerEntry(
          id: 'led-3',
          idempotencyKey: 'seed-exp-1',
          type: LedgerEntryType.expense,
          category: LedgerCategory.purchases,
          amountInr: 8500,
          date: now.subtract(const Duration(days: 5)),
          description: 'Madurai Silk Mills cotton & lining cloth bill',
          tier: EvidenceTier.t2,
          isSelfDeclared: false,
          sourceDocumentId: 'doc-sup-21',
        ),
        LedgerEntry(
          id: 'led-4',
          idempotencyKey: 'seed-exp-2',
          type: LedgerEntryType.expense,
          category: LedgerCategory.electricity,
          amountInr: 1850,
          date: now.subtract(const Duration(days: 6)),
          description: 'TNEB shop electricity bill',
          tier: EvidenceTier.t1,
          isSelfDeclared: false,
          sourceDocumentId: 'doc-eb-nov',
        ),
      ],
    );
  }

  /// Adds an entry while guarding against duplicate retries via [idempotencyKey].
  /// Returns `true` if a new entry was added, `false` if deduplicated.
  bool addConfirmedDraft(LedgerDraft draft) {
    draft.validate();
    if (state.processedIdempotencyKeys.contains(draft.idempotencyKey)) {
      return false;
    }

    final entry = LedgerEntry(
      id: 'led-${state.entries.length + 1}',
      idempotencyKey: draft.idempotencyKey,
      type: draft.type,
      category: draft.category,
      amountInr: draft.amountInr,
      date: draft.date,
      description: draft.description.trim(),
      // Owner-entered entries remain self-declared (T4) until corroborated by a bill/bank record.
      tier: EvidenceTier.t4,
      isSelfDeclared: true,
    );

    state = LedgerState(
      entries: <LedgerEntry>[entry, ...state.entries],
      processedIdempotencyKeys: <String>{
        ...state.processedIdempotencyKeys,
        draft.idempotencyKey,
      },
    );
    return true;
  }
}
