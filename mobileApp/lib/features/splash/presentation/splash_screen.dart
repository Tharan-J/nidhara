import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../../app/router/app_routes.dart';
import '../../../app/theme/app_motion.dart';
import '../../../app/theme/app_spacing.dart';
import '../../../app/theme/theme_extensions.dart';
import '../../../l10n/app_localizations.dart';
import '../../../shared/providers/core_providers.dart';
import '../../../shared/widgets/nidhara_logo_mark.dart';
import '../../consent/domain/consent_state.dart';

/// Screen 01 — Splash Screen matching loading/screen.png.
class SplashScreen extends ConsumerStatefulWidget {
  const SplashScreen({super.key});

  @override
  ConsumerState<SplashScreen> createState() => _SplashScreenState();
}

class _SplashScreenState extends ConsumerState<SplashScreen>
    with SingleTickerProviderStateMixin {
  late final AnimationController _controller;
  late final Animation<double> _fadeAnimation;
  late final Animation<double> _scaleAnimation;

  @override
  void initState() {
    super.initState();
    _controller = AnimationController(
      vsync: this,
      duration: AppMotion.brandReveal,
    );
    _fadeAnimation = CurvedAnimation(
      parent: _controller,
      curve: AppMotion.standardCurve,
    );
    _scaleAnimation = Tween<double>(begin: 0.88, end: 1.0).animate(
      CurvedAnimation(parent: _controller, curve: AppMotion.celebrationCurve),
    );
    _controller.forward();
    _bootstrapAndNavigate();
  }

  Future<void> _bootstrapAndNavigate() async {
    await ref.read(appSessionProvider.notifier).initialize();
    await ref.read(consentProvider.notifier).hydrate();
    await Future<void>.delayed(const Duration(milliseconds: 850));
    if (!mounted) return;

    final session = ref.read(appSessionProvider);
    if (!session.languageSelected) {
      context.go(AppRoutes.language);
    } else if (!session.onboardingCompleted) {
      context.go(AppRoutes.onboarding);
    } else if (!session.signedIn) {
      context.go(AppRoutes.auth);
    } else if (!session.consentCompleted) {
      context.go(AppRoutes.consent);
    } else {
      context.go(AppRoutes.home);
    }
  }

  @override
  void dispose() {
    _controller.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context);
    final colors = context.nidharaColors;
    final reducedMotion = AppMotion.isReducedMotion(context);

    return Scaffold(
      backgroundColor: colors.warmCream,
      body: SafeArea(
        child: Padding(
          padding: AppSpacing.screenInsets,
          child: Center(
            child: FadeTransition(
              opacity: reducedMotion
                  ? const AlwaysStoppedAnimation<double>(1)
                  : _fadeAnimation,
              child: ScaleTransition(
                scale: reducedMotion
                    ? const AlwaysStoppedAnimation<double>(1)
                    : _scaleAnimation,
                child: Column(
                  mainAxisAlignment: MainAxisAlignment.center,
                  children: <Widget>[
                    const Spacer(),
                    const NidharaLogoMark(size: 104),
                    const SizedBox(height: AppSpacing.md),
                    Text(
                      l10n.appName,
                      style: Theme.of(context).textTheme.displaySmall?.copyWith(
                        color: colors.brandNavy,
                        letterSpacing: 1.2,
                      ),
                    ),
                    const SizedBox(height: AppSpacing.xs),
                    Text(
                      l10n.brandTagline,
                      textAlign: TextAlign.center,
                      style: Theme.of(context).textTheme.titleLarge?.copyWith(
                        color: colors.brandNavy,
                        fontWeight: FontWeight.w600,
                      ),
                    ),
                    const Spacer(),
                    Container(
                      width: double.infinity,
                      padding: const EdgeInsets.symmetric(
                        vertical: 16,
                        horizontal: 20,
                      ),
                      decoration: BoxDecoration(
                        color: colors.mintSurface.withValues(alpha: 0.65),
                        borderRadius: BorderRadius.circular(24),
                      ),
                      child: Row(
                        mainAxisAlignment: MainAxisAlignment.spaceEvenly,
                        children: <Widget>[
                          Icon(
                            Icons.content_cut_rounded,
                            color: colors.forestGreen,
                            size: 28,
                          ),
                          Icon(
                            Icons.agriculture_rounded,
                            color: colors.brandNavy,
                            size: 28,
                          ),
                          Icon(
                            Icons.build_rounded,
                            color: colors.sunriseOrange,
                            size: 28,
                          ),
                        ],
                      ),
                    ),
                    const SizedBox(height: AppSpacing.md),
                    Text(
                      l10n.brandSubTagline,
                      style: Theme.of(context).textTheme.titleMedium?.copyWith(
                        color: colors.brandNavy,
                        fontWeight: FontWeight.w700,
                      ),
                    ),
                    const SizedBox(height: AppSpacing.sm),
                    SizedBox(
                      width: 110,
                      child: ClipRRect(
                        borderRadius: BorderRadius.circular(999),
                        child: LinearProgressIndicator(
                          minHeight: 4,
                          color: colors.brandNavy,
                          backgroundColor: colors.mintSurface,
                        ),
                      ),
                    ),
                    const SizedBox(height: AppSpacing.sm),
                    Text(
                      l10n.brandVision,
                      textAlign: TextAlign.center,
                      style: Theme.of(context).textTheme.bodySmall,
                    ),
                    const SizedBox(height: AppSpacing.md),
                  ],
                ),
              ),
            ),
          ),
        ),
      ),
    );
  }
}
