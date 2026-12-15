import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../features/authentication/presentation/profile_setup_screen.dart';
import '../../features/business_ledger/presentation/daily_ledger_screen.dart';
import '../../features/business_profile/presentation/business_profile_screen.dart';
import '../../features/consent/presentation/consent_screen.dart';
import '../../features/credit_journey/presentation/credit_journey_screen.dart';
import '../../features/documents/presentation/document_capture_screen.dart';
import '../../features/documents/presentation/document_vault_screen.dart';
import '../../features/financial_dossier/presentation/application_approval_screen.dart';
import '../../features/financial_dossier/presentation/business_report_screen.dart';
import '../../features/financial_evidence/presentation/evidence_graph_screen.dart';
import '../../features/financial_evidence/presentation/financial_evidence_explorer_screen.dart';
import '../../features/financial_evidence/presentation/income_floor_proof_screen.dart';
import '../../features/home/presentation/home_dashboard_screen.dart';
import '../../features/notifications/presentation/notifications_screen.dart';
import '../../features/onboarding/presentation/language_selection_screen.dart';
import '../../features/onboarding/presentation/onboarding_screen.dart';
import '../../features/schemes/presentation/schemes_screen.dart';
import '../../features/settings/presentation/settings_screen.dart';
import '../../features/splash/presentation/splash_screen.dart';
import '../../features/voice_assistant/presentation/screens/voice_assistant_screen.dart';
import '../theme/app_motion.dart';
import 'app_routes.dart';
import 'main_shell_screen.dart';

final appRouterProvider = Provider<GoRouter>((ref) {
  return GoRouter(
    initialLocation: AppRoutes.splash,
    routes: <RouteBase>[
      GoRoute(
        path: AppRoutes.splash,
        builder: (context, state) => const SplashScreen(),
      ),
      GoRoute(
        path: AppRoutes.language,
        pageBuilder: (context, state) {
          final isFromSettings = (state.extra as bool?) ?? false;
          return _nidharaPage(
            context,
            state,
            LanguageSelectionScreen(isFromSettings: isFromSettings),
          );
        },
      ),
      GoRoute(
        path: AppRoutes.onboarding,
        pageBuilder: (context, state) =>
            _nidharaPage(context, state, const OnboardingScreen()),
      ),
      GoRoute(
        path: AppRoutes.auth,
        pageBuilder: (context, state) =>
            _nidharaPage(context, state, const ProfileSetupScreen()),
      ),
      GoRoute(
        path: AppRoutes.consent,
        pageBuilder: (context, state) {
          final isFromSettings = (state.extra as bool?) ?? false;
          return _nidharaPage(
            context,
            state,
            ConsentScreen(isFromSettings: isFromSettings),
          );
        },
      ),
      StatefulShellRoute.indexedStack(
        builder: (context, state, navigationShell) {
          return MainShellScreen(navigationShell: navigationShell);
        },
        branches: <StatefulShellBranch>[
          StatefulShellBranch(
            routes: <RouteBase>[
              GoRoute(
                path: AppRoutes.home,
                builder: (context, state) => const HomeDashboardScreen(),
              ),
            ],
          ),
          StatefulShellBranch(
            routes: <RouteBase>[
              GoRoute(
                path: AppRoutes.schemes,
                builder: (context, state) => const SchemesScreen(),
              ),
            ],
          ),
          StatefulShellBranch(
            routes: <RouteBase>[
              GoRoute(
                path: AppRoutes.voiceAssistant,
                builder: (context, state) => const VoiceAssistantScreen(),
              ),
            ],
          ),
          StatefulShellBranch(
            routes: <RouteBase>[
              GoRoute(
                path: AppRoutes.documents,
                builder: (context, state) => const DocumentVaultScreen(),
              ),
            ],
          ),
          StatefulShellBranch(
            routes: <RouteBase>[
              GoRoute(
                path: AppRoutes.creditJourney,
                builder: (context, state) => const CreditJourneyScreen(),
              ),
            ],
          ),
        ],
      ),
      GoRoute(
        path: AppRoutes.voiceAssistant,
        pageBuilder: (context, state) =>
            _nidharaPage(context, state, const VoiceAssistantScreen()),
      ),
      GoRoute(
        path: AppRoutes.businessProfile,
        pageBuilder: (context, state) =>
            _nidharaPage(context, state, const BusinessProfileScreen()),
      ),
      GoRoute(
        path: AppRoutes.dailyLedger,
        pageBuilder: (context, state) =>
            _nidharaPage(context, state, const DailyLedgerScreen()),
      ),
      GoRoute(
        path: AppRoutes.documentCapture,
        pageBuilder: (context, state) =>
            _nidharaPage(context, state, const DocumentCaptureScreen()),
      ),
      GoRoute(
        path: AppRoutes.evidenceExplorer,
        pageBuilder: (context, state) => _nidharaPage(
          context,
          state,
          const FinancialEvidenceExplorerScreen(),
        ),
      ),
      GoRoute(
        path: AppRoutes.evidenceGraph,
        pageBuilder: (context, state) =>
            _nidharaPage(context, state, const EvidenceGraphScreen()),
      ),
      GoRoute(
        path: AppRoutes.incomeFloor,
        pageBuilder: (context, state) =>
            _nidharaPage(context, state, const IncomeFloorProofScreen()),
      ),
      GoRoute(
        path: AppRoutes.creditJourney,
        pageBuilder: (context, state) =>
            _nidharaPage(context, state, const CreditJourneyScreen()),
      ),
      GoRoute(
        path: AppRoutes.businessReport,
        pageBuilder: (context, state) =>
            _nidharaPage(context, state, const BusinessReportScreen()),
      ),
      GoRoute(
        path: AppRoutes.applicationApproval,
        pageBuilder: (context, state) =>
            _nidharaPage(context, state, const ApplicationApprovalScreen()),
      ),
      GoRoute(
        path: AppRoutes.notifications,
        pageBuilder: (context, state) =>
            _nidharaPage(context, state, const NotificationsScreen()),
      ),
      GoRoute(
        path: AppRoutes.settings,
        pageBuilder: (context, state) =>
            _nidharaPage(context, state, const SettingsScreen()),
      ),
    ],
  );
});

CustomTransitionPage<void> _nidharaPage(
  BuildContext context,
  GoRouterState state,
  Widget child,
) {
  final duration = AppMotion.resolveDuration(
    context,
    AppMotion.screenTransition,
  );
  return CustomTransitionPage<void>(
    key: state.pageKey,
    child: child,
    transitionDuration: duration,
    reverseTransitionDuration: duration,
    transitionsBuilder: (context, animation, secondaryAnimation, child) {
      if (duration == Duration.zero) return child;
      final curved = CurvedAnimation(
        parent: animation,
        curve: AppMotion.standardCurve,
      );
      return FadeTransition(
        opacity: curved,
        child: SlideTransition(
          position: Tween<Offset>(
            begin: const Offset(0, 0.03),
            end: Offset.zero,
          ).animate(curved),
          child: child,
        ),
      );
    },
  );
}
