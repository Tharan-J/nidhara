import 'package:flutter/material.dart';
import 'package:flutter_localizations/flutter_localizations.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:nidhara/app/theme/app_theme.dart';
import 'package:nidhara/features/authentication/presentation/auth_screen.dart';
import 'package:nidhara/features/authentication/presentation/profile_setup_screen.dart';
import 'package:nidhara/features/consent/presentation/consent_screen.dart';
import 'package:nidhara/features/financial_dossier/presentation/application_approval_screen.dart';
import 'package:nidhara/features/financial_evidence/presentation/financial_evidence_explorer_screen.dart';
import 'package:nidhara/features/home/presentation/home_dashboard_screen.dart';
import 'package:nidhara/features/onboarding/presentation/language_selection_screen.dart';
import 'package:nidhara/features/schemes/presentation/schemes_screen.dart';
import 'package:nidhara/features/voice_assistant/presentation/screens/voice_assistant_screen.dart';
import 'package:nidhara/l10n/app_localizations.dart';
import 'package:nidhara/shared/providers/core_providers.dart';

import 'package:nidhara/features/business_profile/domain/business_profile.dart';
import 'package:nidhara/features/financial_evidence/domain/financial_evidence_models.dart';
import 'package:nidhara/features/voice_assistant/data/repositories/demo_voice_repository.dart';
import 'package:nidhara/features/voice_assistant/presentation/controllers/voice_session_controller.dart';
import 'package:nidhara/shared/models/evidence_models.dart';

Widget _wrapForTest(
  Widget child, {
  Locale locale = const Locale('en'),
  double width = 390,
  double textScale = 1.0,
  bool disableAnimations = false,
  List<dynamic> overrides = const <dynamic>[],
}) {
  return ProviderScope(
    overrides: overrides.cast(),
    child: MediaQuery(
      data: MediaQueryData(
        size: Size(width, 844),
        textScaler: TextScaler.linear(textScale),
        disableAnimations: disableAnimations,
      ),
      child: MaterialApp(
        theme: AppTheme.light(languageCode: locale.languageCode),
        locale: locale,
        supportedLocales: AppLocalizations.supportedLocales,
        localizationsDelegates: const <LocalizationsDelegate<dynamic>>[
          AppLocalizations.delegate,
          GlobalMaterialLocalizations.delegate,
          GlobalWidgetsLocalizations.delegate,
          GlobalCupertinoLocalizations.delegate,
        ],
        home: child,
      ),
    ),
  );
}

const _testProfile = BusinessProfile(
  id: 'test-prof-1',
  businessName: 'Sri Lakshmi Tailoring',
  ownerName: 'Lakshmi Narayanan',
  category: 'Tailoring',
  location: 'Madurai',
  operatingDurationMonths: 48,
  fundingRequirementInr: 150000,
  fundingPurpose: 'Sewing machine',
  declaredMonthlyRevenueInr: 80000,
  declaredMonthlyExpensesInr: 42000,
  existingRecords: <String>[],
  isDemo: false,
);

class TestBusinessProfileNotifier extends BusinessProfileNotifier {
  @override
  BusinessProfile build() => _testProfile;
}

const _testEvidence = FinancialEvidenceSummary(
  assessmentPeriod: 'November 2026',
  ownerDeclaredRevenueInr: 80000,
  supportedRevenueFloorInr: 25000,
  underReviewInr: 18000,
  unsupportedInr: 22000,
  excludedNonBusinessInr: 15000,
  estimatedCashActivityMinInr: 32000,
  estimatedCashActivityMaxInr: 45000,
  costReconstructionNoteEn: 'Test note',
  costReconstructionNoteTa: 'Test note',
  isDemoData: false,
  records: <EvidenceClaimRecord>[],
  agentEvents: <AgentActivityEvent>[],
);

class TestAppSessionNotifier extends AppSessionNotifier {
  @override
  AppSessionState build() => const AppSessionState(
        isDemoMode: false,
        autoPlayVoiceResponses: false,
      );
}

void main() {
  testWidgets('Language selection displays all 7 native scripts', (
    tester,
  ) async {
    await tester.pumpWidget(_wrapForTest(const LanguageSelectionScreen()));
    await tester.pump(const Duration(milliseconds: 300));

    expect(find.text('English'), findsOneWidget);
    expect(find.text('தமிழ்'), findsOneWidget);
    expect(find.text('हिन्दी'), findsOneWidget);
    expect(find.text('తెలుగు'), findsOneWidget);
    expect(find.text('ಕನ್ನಡ'), findsOneWidget);

    await tester.scrollUntilVisible(find.text('മലയാളം'), 200);
    expect(find.text('മലയാളം'), findsOneWidget);

    await tester.scrollUntilVisible(find.text('मराठी'), 200);
    expect(find.text('मराठी'), findsOneWidget);
  });

  testWidgets('Language selection continue button saves language safely', (
    tester,
  ) async {
    await tester.pumpWidget(_wrapForTest(const LanguageSelectionScreen()));
    await tester.pump(const Duration(milliseconds: 300));

    final continueButton = find.text('Continue');
    expect(continueButton, findsOneWidget);
    await tester.tap(continueButton);
    await tester.pump(const Duration(milliseconds: 300));

    expect(tester.takeException(), isNull);
  });

  testWidgets(
    'Home dashboard renders Speak Now, test profile, and Tamil support',
    (tester) async {
      await tester.pumpWidget(
        _wrapForTest(
          const HomeDashboardScreen(),
          locale: const Locale('ta'),
          overrides: [
            businessProfileProvider.overrideWith(
              TestBusinessProfileNotifier.new,
            ),
            financialEvidenceProvider.overrideWithValue(_testEvidence),
          ],
        ),
      );
      await tester.pump(const Duration(milliseconds: 300));

      expect(find.text('Sri Lakshmi Tailoring'), findsOneWidget);
      expect(find.text('இப்போது பேசுங்கள்'), findsOneWidget);
      expect(find.text('₹80,000'), findsOneWidget);
      expect(find.text('₹25,000'), findsOneWidget);
    },
  );

  testWidgets(
    'Home dashboard handles 320dp narrow viewport & 2.0x text scale',
    (tester) async {
      await tester.pumpWidget(
        _wrapForTest(
          const HomeDashboardScreen(),
          width: 320,
          textScale: 2.0,
          disableAnimations: true,
          overrides: [
            businessProfileProvider.overrideWith(
              TestBusinessProfileNotifier.new,
            ),
          ],
        ),
      );
      await tester.pump(const Duration(milliseconds: 300));

      expect(tester.takeException(), isNull);
      expect(find.text('Speak Now'), findsOneWidget);
    },
  );

  testWidgets('Consent screen starts with zero preselected switches', (
    tester,
  ) async {
    await tester.pumpWidget(_wrapForTest(const ConsentScreen()));
    await tester.pump(const Duration(milliseconds: 300));

    // Check initial visible switches
    for (final s in tester.widgetList<Switch>(find.byType(Switch))) {
      expect(s.value, isFalse);
    }

    // Scroll to bottom to verify remaining consent switches are also false
    await tester.scrollUntilVisible(find.text('External report sharing'), 200);
    for (final s in tester.widgetList<Switch>(find.byType(Switch))) {
      expect(s.value, isFalse);
    }
  });

  testWidgets('Financial Evidence Explorer separates declared vs supported', (
    tester,
  ) async {
    await tester.pumpWidget(
      _wrapForTest(
        const FinancialEvidenceExplorerScreen(),
        overrides: [
          financialEvidenceProvider.overrideWithValue(_testEvidence),
        ],
      ),
    );
    await tester.pump(const Duration(milliseconds: 300));

    expect(find.text('₹80,000'), findsOneWidget);
    expect(find.text('₹25,000'), findsOneWidget);
    expect(find.text('₹18,000'), findsOneWidget);
    expect(find.text('₹15,000'), findsOneWidget);

    await tester.scrollUntilVisible(find.text('₹32,000 – ₹45,000'), 250);
    expect(find.text('₹32,000 – ₹45,000'), findsOneWidget);
  });

  testWidgets('Schemes screen distinguishes guarantee cover from loans', (
    tester,
  ) async {
    await tester.pumpWidget(_wrapForTest(const SchemesScreen()));
    await tester.pump(const Duration(milliseconds: 300));

    expect(find.text('Pradhan Mantri MUDRA Yojana (PMMY)'), findsOneWidget);
    await tester.scrollUntilVisible(
      find.text('CGTMSE Credit Guarantee Cover'),
      300,
    );
    expect(find.text('CGTMSE Credit Guarantee Cover'), findsOneWidget);
    expect(
      find.text('Lender Guarantee Scheme (Not a Direct Loan)'),
      findsOneWidget,
    );
  });

  testWidgets('Voice assistant opens confirmation sheet on sale sample tap', (
    tester,
  ) async {
    await tester.pumpWidget(
      _wrapForTest(
        const VoiceAssistantScreen(),
        overrides: [
          voiceRepositoryProvider.overrideWithValue(
            const DemoVoiceRepository(),
          ),
          appSessionProvider.overrideWith(
            TestAppSessionNotifier.new,
          ),
        ],
      ),
    );
    await tester.pump(const Duration(milliseconds: 300));

    final element = tester.element(find.byType(VoiceAssistantScreen));
    final container = ProviderScope.containerOf(element);

    container
        .read(voiceSessionControllerProvider.notifier)
        .submitUtterance('Today I had 5000 rupees sales');

    await tester.pump();
    await tester.pump(const Duration(milliseconds: 500));

    expect(find.text('Please Confirm This Entry'), findsWidgets);
    expect(find.text('₹5,000'), findsOneWidget);
    expect(find.text('Confirm'), findsOneWidget);

    await tester.tap(find.text('Confirm'));
    await tester.pump(const Duration(milliseconds: 300));
  });

  testWidgets('Application approval requires both explicit checkboxes', (
    tester,
  ) async {
    await tester.pumpWidget(_wrapForTest(const ApplicationApprovalScreen()));
    await tester.pump(const Duration(milliseconds: 300));

    await tester.scrollUntilVisible(find.byType(ElevatedButton), 200);
    final buttonBefore = tester.widget<ElevatedButton>(
      find.byType(ElevatedButton),
    );
    expect(buttonBefore.onPressed, isNull);

    final checkboxes = find.byType(CheckboxListTile);
    await tester.tap(checkboxes.at(0));
    await tester.tap(checkboxes.at(1));
    await tester.pump(const Duration(milliseconds: 300));

    final buttonAfter = tester.widget<ElevatedButton>(
      find.byType(ElevatedButton),
    );
    expect(buttonAfter.onPressed, isNotNull);
  });

  testWidgets('Offline banner appears when offline state is toggled', (
    tester,
  ) async {
    await tester.pumpWidget(
      ProviderScope(
        child: MaterialApp(
          theme: AppTheme.light(),
          localizationsDelegates: const <LocalizationsDelegate<dynamic>>[
            AppLocalizations.delegate,
            GlobalMaterialLocalizations.delegate,
            GlobalWidgetsLocalizations.delegate,
            GlobalCupertinoLocalizations.delegate,
          ],
          supportedLocales: AppLocalizations.supportedLocales,
          home: Consumer(
            builder: (context, ref, _) {
              WidgetsBinding.instance.addPostFrameCallback((_) {
                ref.read(isOfflineProvider.notifier).setOffline(true);
              });
              return const HomeDashboardScreen();
            },
          ),
        ),
      ),
    );
    await tester.pump(const Duration(milliseconds: 300));
    await tester.pump(const Duration(milliseconds: 300));

    expect(
      find.text('Offline mode: Changes stay on this device until connected.'),
      findsOneWidget,
    );
  });

  testWidgets('AuthScreen custom keypad enters 10 digits and auto-sends OTP', (
    tester,
  ) async {
    await tester.pumpWidget(_wrapForTest(const AuthScreen()));
    await tester.pump(const Duration(milliseconds: 300));

    expect(find.text('0/10'), findsOneWidget);
    for (final d in <String>[
      '9',
      '8',
      '7',
      '6',
      '5',
      '4',
      '3',
      '2',
      '1',
      '0',
    ]) {
      await tester.tap(find.text(d));
    }
    await tester.pump(const Duration(milliseconds: 350));
    await tester.pump(const Duration(milliseconds: 300));

    expect(find.text('Enter 6-digit OTP'), findsOneWidget);
    expect(find.text('Change Number'), findsOneWidget);
  });

  testWidgets('ProfileSetupScreen renders preferred name and gender options', (
    tester,
  ) async {
    await tester.pumpWidget(_wrapForTest(const ProfileSetupScreen()));
    await tester.pump(const Duration(milliseconds: 300));

    expect(find.text('Profile Setup'), findsOneWidget);
    expect(find.text('Your Preferred Name'), findsOneWidget);
    expect(find.text('Gender'), findsOneWidget);
    expect(find.text('Female'), findsOneWidget);
    expect(find.text('Prefer not to say'), findsOneWidget);
  });
}
