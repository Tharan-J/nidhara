import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:nidhara/core/config/app_mode.dart';
import 'package:nidhara/features/credit_journey/presentation/credit_tab_screen.dart';
import 'package:nidhara/features/home/presentation/home_dashboard_screen.dart';
import 'package:nidhara/shared/models/evidence_models.dart';
import 'package:nidhara/shared/models/live_models.dart';
import 'package:nidhara/shared/providers/core_providers.dart';
import 'package:nidhara/shared/providers/live_workflow_providers.dart';
import 'package:nidhara/shared/widgets/live_state_widgets.dart';

void main() {
  group('Phase 4 Live Models & Provenance', () {
    test('EvidenceTier supports only T1, T3, T4 (no T2)', () {
      expect(EvidenceTier.values.map((e) => e.code).toList(), <String>['T1', 'T3', 'T4']);
      expect(EvidenceTier.fromBackend('T1_source_attested'), EvidenceTier.t1);
      expect(EvidenceTier.fromBackend('T3_owner_documentary'), EvidenceTier.t3);
      expect(EvidenceTier.fromBackend('T4_self_declared'), EvidenceTier.t4);
      expect(EvidenceTier.fromBackend(null), EvidenceTier.t4);
    });

    test('formatInrOrDash preserves null as dash and never renders ₹0 for null', () {
      expect(formatInrOrDash(null), '—');
      expect(formatInrOrDash(45000), '₹45,000');
      expect(formatInrOrDash(-2500), '-₹2,500');
    });

    test('BusinessProfileModel & CollectionSessionModel parse backend payloads', () {
      final profile = BusinessProfileModel.fromJson(<String, dynamic>{
        'user_id': 'u-1',
        'business_id': 'u-1',
        'name': 'Kavi Tailoring',
        'owner_name': 'Kaviya',
        'preferred_language': 'ta',
        'sector': 'tailoring',
      });
      expect(profile.userId, 'u-1');
      expect(profile.sector, 'tailoring');

      final coll = CollectionSessionModel.fromJson(<String, dynamic>{
        'collection_id': 'c-1',
        'user_id': 'u-1',
        'status': 'ready_for_processing',
        'completion_pct': 100,
        'missing_fields': <String>[],
        'checklist': <String, dynamic>{
          'owner_info': <String, dynamic>{'owner_name': true},
          'supporting_documents': <String, dynamic>{'bank_statement': 1},
        },
        'documents': <Map<String, dynamic>>[
          <String, dynamic>{
            'document_id': 'd-1',
            'user_id': 'u-1',
            'original_filename': 'bank.pdf',
            'mime_type': 'application/pdf',
            'file_size_bytes': 1024,
            'media_url': '/media/u-1/uploads/d-1.pdf',
            'document_category': 'bank_statement',
            'classification_confidence': 'high',
            'processing_status': 'extracted',
          },
        ],
      });
      expect(coll.canComplete, isTrue);
      expect(coll.documents.first.classification?.displayLabel, 'Bank statement');
    });

    test('BusinessIntelligenceSummaryModel preserves null profit when has_any_data is false', () {
      final emptyBi = BusinessIntelligenceSummaryModel.fromJson(<String, dynamic>{
        'user_id': 'u-1',
        'has_any_data': false,
        'has_verified_or_documented_data': false,
        'supporting_transactions_count': 0,
        'period': <String, dynamic>{'name': 'this_month'},
        'totals': <String, dynamic>{
          'revenue_inr': 0.0,
          'profit_status': 'insufficient_data',
        },
        'provenance_breakdown': <String, dynamic>{'tier_counts': <String, dynamic>{}},
        'charts': <String, dynamic>{},
      });
      expect(emptyBi.hasAnyData, isFalse);
      expect(emptyBi.totals.revenueInr, isNull);
      expect(emptyBi.totals.estimatedProfitInr, isNull);
      expect(emptyBi.totals.profitStatus, 'insufficient_data');
    });

    test('LoanAssessmentModel & LoanDossierModel parse LSP responses', () {
      final assessment = LoanAssessmentModel.fromJson(<String, dynamic>{
        'session_id': 's-1',
        'purpose_classification': 'working_capital_timing',
        'prudence_decision': 'recommend_collect_first',
        'prudence_rationale': 'Collect overdue receivables first.',
      });
      expect(assessment.recommendsCollectFirst, isTrue);
      expect(assessment.dossierDraft, isNull);
    });
  });

  group('Phase 4 Live vs Mock Widget Isolation', () {
    testWidgets('HomeDashboardScreen shows Live empty state without mock Lakshmi data', (tester) async {
      await tester.pumpWidget(
        ProviderScope(
          overrides: [
            appModeProvider.overrideWith(() => _FixedModeNotifier(AppMode.live)),
            businessProfileLiveProvider.overrideWith(
              () => _FixedProfileNotifier(
                const BusinessProfileModel(
                  userId: 'u-live',
                  businessId: 'u-live',
                  name: 'Meena Rice Depot',
                  ownerName: 'Meena',
                  sector: 'retail',
                ),
              ),
            ),
            biSummaryProvider.overrideWith((ref) async => null),
            collectionSessionProvider.overrideWith(() => _FixedCollectionNotifier(null)),
            pendingClarificationsProvider.overrideWith(() => _FixedClarNotifier(const [])),
          ],
          child: const MaterialApp(home: HomeDashboardScreen()),
        ),
      );
      await tester.pumpAndSettle();

      expect(find.text('Namaste, Meena'), findsOneWidget);
      expect(find.text('Meena Rice Depot'), findsOneWidget);
      expect(find.text('No financial records yet'), findsOneWidget);
      expect(find.text('Lakshmi Tailoring & Boutique'), findsNothing);
    });

    testWidgets('CreditTabScreen in Live Mode does not auto-trigger LSP', (tester) async {
      await tester.pumpWidget(
        ProviderScope(
          overrides: [
            appModeProvider.overrideWith(() => _FixedModeNotifier(AppMode.live)),
            collectionSessionProvider.overrideWith(() => _FixedCollectionNotifier(null)),
            schemesLiveProvider.overrideWith((ref) async => const <SchemeInformationModel>[]),
          ],
          child: const MaterialApp(home: CreditTabScreen()),
        ),
      );
      await tester.pumpAndSettle();

      expect(find.text('Check Loan Readiness'), findsOneWidget);
      expect(find.text('Purpose:'), findsNothing);
    });
  });
}

class _FixedModeNotifier extends AppModeNotifier {
  _FixedModeNotifier(this._mode);
  final AppMode _mode;
  @override
  AppMode build() => _mode;
}

class _FixedProfileNotifier extends BusinessProfileLiveNotifier {
  _FixedProfileNotifier(this._profile);
  final BusinessProfileModel? _profile;
  @override
  Future<BusinessProfileModel?> build() async => _profile;
}

class _FixedCollectionNotifier extends CollectionSessionNotifier {
  _FixedCollectionNotifier(this._coll);
  final CollectionSessionModel? _coll;
  @override
  Future<CollectionSessionModel?> build() async => _coll;
}

class _FixedClarNotifier extends ClarificationsNotifier {
  _FixedClarNotifier(this._list);
  final List<ClarificationRequestModel> _list;
  @override
  Future<List<ClarificationRequestModel>> build() async => _list;
}
