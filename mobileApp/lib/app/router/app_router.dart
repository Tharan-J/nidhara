import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../features/authentication/presentation/profile_setup_screen.dart';
import '../../features/business_ledger/presentation/money_history_screen.dart';
import '../../features/business_ledger/presentation/money_tab_screen.dart';
import '../../features/business_profile/presentation/business_profile_screen.dart';
import '../../features/consent/presentation/consent_screen.dart';
import '../../features/credit_journey/presentation/credit_journey_screen.dart';
import '../../features/credit_journey/presentation/credit_tab_screen.dart';
import '../../features/home/presentation/home_dashboard_screen.dart';
import '../../features/onboarding/presentation/language_selection_screen.dart';
import '../../features/onboarding/presentation/onboarding_screen.dart';
import '../../features/schemes/presentation/scheme_detail_screen.dart';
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
      // Retained Onboarding Flow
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

      // 4-Tab Main Navigation Shell (Google Stitch Architecture: Home, Money, Credit, Profile)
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
                path: AppRoutes.money,
                builder: (context, state) => const MoneyTabScreen(),
              ),
            ],
          ),
          StatefulShellBranch(
            routes: <RouteBase>[
              GoRoute(
                path: AppRoutes.credit,
                builder: (context, state) => const CreditTabScreen(),
              ),
            ],
          ),
          StatefulShellBranch(
            routes: <RouteBase>[
              GoRoute(
                path: AppRoutes.businessProfile,
                builder: (context, state) => const BusinessProfileScreen(),
              ),
            ],
          ),
        ],
      ),

      // Retained Primary Voice Assistant Flow
      GoRoute(
        path: AppRoutes.voiceAssistant,
        pageBuilder: (context, state) =>
            _nidharaPage(context, state, const VoiceAssistantScreen()),
      ),

      // Detail Workflows matching Google Stitch Design Export
      GoRoute(
        path: AppRoutes.settings,
        pageBuilder: (context, state) =>
            _nidharaPage(context, state, const SettingsScreen()),
      ),
      GoRoute(
        path: AppRoutes.moneyHistory,
        pageBuilder: (context, state) =>
            _nidharaPage(context, state, const MoneyHistoryScreen()),
      ),
      GoRoute(
        path: AppRoutes.creditJourney,
        pageBuilder: (context, state) =>
            _nidharaPage(context, state, const CreditJourneyScreen()),
      ),
      GoRoute(
        path: AppRoutes.schemeDetail,
        pageBuilder: (context, state) =>
            _nidharaPage(context, state, const SchemeDetailScreen()),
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
