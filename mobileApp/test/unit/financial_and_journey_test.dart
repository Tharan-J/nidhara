import 'package:dio/dio.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:nidhara/core/errors/app_failure.dart';
import 'package:nidhara/core/logging/app_logger.dart';
import 'package:nidhara/core/network/api_client.dart';
import 'package:nidhara/features/business_ledger/domain/ledger_entry.dart';
import 'package:nidhara/features/credit_journey/domain/credit_journey_models.dart';
import 'package:nidhara/features/documents/domain/business_document.dart';
import 'package:nidhara/shared/models/evidence_models.dart';

void main() {
  group('BusinessLedgerNotifier validation & idempotency', () {
    test('rejects invalid zero or negative amount', () {
      final badDraft = LedgerDraft(
        idempotencyKey: 'bad-1',
        type: LedgerEntryType.sale,
        category: LedgerCategory.cashSale,
        amountInr: 0,
        date: DateTime(2026, 12, 1),
        description: 'Test',
      );
      expect(badDraft.validate, throwsA(isA<ValidationFailure>()));
    });

    test('prevents duplicate entry when same idempotencyKey is retried', () {
      final container = ProviderContainer();
      addTearDown(container.dispose);

      final notifier = container.read(businessLedgerProvider.notifier);
      final draft = LedgerDraft(
        idempotencyKey: 'dup-check-123',
        type: LedgerEntryType.sale,
        category: LedgerCategory.cashSale,
        amountInr: 5000,
        date: DateTime(2026, 12, 1),
        description: 'Bridal blouse tailoring',
      );

      final first = notifier.addConfirmedDraft(draft);
      final second = notifier.addConfirmedDraft(draft);

      expect(first, isTrue);
      expect(second, isFalse);

      final added = container
          .read(businessLedgerProvider)
          .entries
          .firstWhere((e) => e.idempotencyKey == 'dup-check-123');
      expect(added.tier, EvidenceTier.t4);
      expect(added.isSelfDeclared, isTrue);
    });
  });

  group('Credit journey deterministic calculation', () {
    test('computes exact completion ratio from stage rules', () {
      final summary = computeCreditJourney(
        hasProfileAndConsent: true,
        processedDocumentCount: 3,
        hasReviewedEvidence: false,
        hasIncomeFloorCalculated: true,
        hasDossierApproved: false,
      );

      expect(summary.totalCount, 5);
      expect(summary.completedCount, 3);
      expect(summary.completionRatio, closeTo(0.6, 0.001));
    });
  });

  group('Document file validation', () {
    test('rejects unsupported file extensions and oversized uploads', () {
      expect(
        () => validateDocumentFile('malicious.exe', 1024),
        throwsA(isA<ValidationFailure>()),
      );
      expect(
        () => validateDocumentFile('huge_statement.pdf', 11 * 1024 * 1024),
        throwsA(isA<ValidationFailure>()),
      );
      expect(
        () => validateDocumentFile('valid_bill.jpg', 500 * 1024),
        returnsNormally,
      );
    });
  });

  group('Security redaction and error mapping', () {
    test('AppLogger.redact masks mobile numbers, OTPs, and bearer tokens', () {
      const raw =
          'Authorization: Bearer abcdef123456 mobile 9876543210 otp: 123456';
      final clean = AppLogger.redact(raw);

      expect(clean, isNot(contains('abcdef123456')));
      expect(clean, isNot(contains('9876543210')));
      expect(clean, isNot(contains('123456')));
    });

    test('ApiClient.mapDioException maps timeouts and 401 cleanly', () {
      final timeoutErr = DioException(
        requestOptions: RequestOptions(path: '/test'),
        type: DioExceptionType.connectionTimeout,
      );
      expect(ApiClient.mapDioException(timeoutErr), isA<TimeoutFailure>());

      final authErr = DioException(
        requestOptions: RequestOptions(path: '/test'),
        type: DioExceptionType.badResponse,
        response: Response(
          requestOptions: RequestOptions(path: '/test'),
          statusCode: 401,
        ),
      );
      expect(ApiClient.mapDioException(authErr), isA<UnauthorizedFailure>());
    });
  });
}
