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

/// Screen 01 — Premium Animated Brand Splash Screen (~3.0s sequence).
///
/// Sequence:
/// 1. Warm Cream canvas -> Official NIDHARA logo fade + gentle scale + organic glow/ripple (0–850ms)
/// 2. Staggered letter-by-letter reveal of NIDHARA brand name (650–1650ms)
/// 3. Tagline fade + subtle upward slide (1450–2150ms)
/// 4. Momentary hold (2150–2850ms) -> smooth fade/slide route replacement (no back-stack to splash)
class SplashScreen extends ConsumerStatefulWidget {
  const SplashScreen({super.key});

  @override
  ConsumerState<SplashScreen> createState() => _SplashScreenState();
}

class _SplashScreenState extends ConsumerState<SplashScreen>
    with SingleTickerProviderStateMixin {
  static const Duration _totalSequenceDuration = Duration(milliseconds: 2850);

  late final AnimationController _controller;
  late final Animation<double> _logoOpacity;
  late final Animation<double> _logoScale;
  late final Animation<double> _glowProgress;
  late final Animation<double> _taglineOpacity;
  late final Animation<Offset> _taglineSlide;
  late final Animation<double> _footerOpacity;

  bool _hasNavigated = false;
  bool _started = false;

  @override
  void initState() {
    super.initState();
    _controller = AnimationController(
      vsync: this,
      duration: _totalSequenceDuration,
    );

    _logoOpacity = CurvedAnimation(
      parent: _controller,
      curve: const Interval(0.0, 0.30, curve: Curves.easeOutCubic),
    );
    _logoScale = Tween<double>(begin: 0.84, end: 1.0).animate(
      CurvedAnimation(
        parent: _controller,
        curve: const Interval(0.0, 0.32, curve: Curves.easeOutCubic),
      ),
    );
    _glowProgress = CurvedAnimation(
      parent: _controller,
      curve: const Interval(0.05, 0.55, curve: Curves.easeOut),
    );
    _taglineOpacity = CurvedAnimation(
      parent: _controller,
      curve: const Interval(0.50, 0.75, curve: Curves.easeOutCubic),
    );
    _taglineSlide =
        Tween<Offset>(begin: const Offset(0, 0.22), end: Offset.zero).animate(
          CurvedAnimation(
            parent: _controller,
            curve: const Interval(0.50, 0.75, curve: Curves.easeOutCubic),
          ),
        );
    _footerOpacity = CurvedAnimation(
      parent: _controller,
      curve: const Interval(0.58, 0.80, curve: Curves.easeOutCubic),
    );
  }

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    if (_started) return;
    _started = true;
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (mounted) {
        _runSequenceAndNavigate();
      }
    });
  }

  Future<void> _runSequenceAndNavigate() async {
    final reducedMotion = AppMotion.isReducedMotion(context);
    final initFuture = Future.wait<void>(<Future<void>>[
      ref.read(appSessionProvider.notifier).initialize(),
      ref.read(consentProvider.notifier).hydrate(),
    ]);

    if (reducedMotion) {
      _controller.value = 1.0;
      await Future.wait<void>(<Future<void>>[
        initFuture,
        Future<void>.delayed(const Duration(milliseconds: 850)),
      ]);
    } else {
      await Future.wait<void>(<Future<void>>[
        initFuture,
        _controller.forward().orCancel.catchError((_) {}),
      ]);
    }

    if (!mounted || _hasNavigated) return;
    _hasNavigated = true;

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
    final brandChars = l10n.appName.characters.toList();

    return Scaffold(
      backgroundColor: colors.warmCream,
      body: SafeArea(
        child: Padding(
          padding: AppSpacing.screenInsets,
          child: Center(
            child: Column(
              mainAxisAlignment: MainAxisAlignment.center,
              children: <Widget>[
                const Spacer(),
                // Official NIDHARA Logo with subtle organic glow/ripple
                SizedBox(
                  width: 164,
                  height: 164,
                  child: Stack(
                    alignment: Alignment.center,
                    children: <Widget>[
                      if (!reducedMotion)
                        RepaintBoundary(
                          child: AnimatedBuilder(
                            animation: _glowProgress,
                            builder: (context, _) {
                              final t = _glowProgress.value;
                              final outerScale = 0.72 + (0.36 * t);
                              final outerAlpha = (1.0 - (t * 0.55)) * 0.24;
                              return Transform.scale(
                                scale: outerScale,
                                child: Container(
                                  width: 148,
                                  height: 148,
                                  decoration: BoxDecoration(
                                    shape: BoxShape.circle,
                                    gradient: RadialGradient(
                                      colors: <Color>[
                                        colors.mintSurface.withValues(
                                          alpha: outerAlpha * 2,
                                        ),
                                        colors.leafGreen.withValues(
                                          alpha: outerAlpha,
                                        ),
                                        colors.warmCream.withValues(alpha: 0),
                                      ],
                                    ),
                                  ),
                                ),
                              );
                            },
                          ),
                        ),
                      FadeTransition(
                        opacity: reducedMotion
                            ? const AlwaysStoppedAnimation<double>(1)
                            : _logoOpacity,
                        child: ScaleTransition(
                          scale: reducedMotion
                              ? const AlwaysStoppedAnimation<double>(1)
                              : _logoScale,
                          child: const NidharaLogoMark(size: 104),
                        ),
                      ),
                    ],
                  ),
                ),
                const SizedBox(height: AppSpacing.sm),

                // Staggered letter-by-letter NIDHARA brand name reveal
                Semantics(
                  label: l10n.appName,
                  child: Wrap(
                    alignment: WrapAlignment.center,
                    children: List<Widget>.generate(brandChars.length, (index) {
                      final count = brandChars.length;
                      final start = 0.22 + (index / count) * 0.28;
                      final end = (start + 0.16).clamp(0.0, 0.62);
                      final charAnim = CurvedAnimation(
                        parent: _controller,
                        curve: Interval(start, end, curve: Curves.easeOutCubic),
                      );
                      final charWidget = Text(
                        brandChars[index],
                        style: Theme.of(context).textTheme.displaySmall
                            ?.copyWith(
                              color: colors.brandNavy,
                              letterSpacing: 1.4,
                            ),
                      );
                      if (reducedMotion) return charWidget;
                      return FadeTransition(
                        opacity: charAnim,
                        child: SlideTransition(
                          position: Tween<Offset>(
                            begin: const Offset(0, 0.24),
                            end: Offset.zero,
                          ).animate(charAnim),
                          child: charWidget,
                        ),
                      );
                    }),
                  ),
                ),
                const SizedBox(height: AppSpacing.xs),

                // Official tagline with fade + subtle upward movement
                FadeTransition(
                  opacity: reducedMotion
                      ? const AlwaysStoppedAnimation<double>(1)
                      : _taglineOpacity,
                  child: SlideTransition(
                    position: reducedMotion
                        ? const AlwaysStoppedAnimation<Offset>(Offset.zero)
                        : _taglineSlide,
                    child: Text(
                      l10n.brandTagline,
                      textAlign: TextAlign.center,
                      style: Theme.of(context).textTheme.titleLarge?.copyWith(
                        color: colors.brandNavy,
                        fontWeight: FontWeight.w600,
                      ),
                    ),
                  ),
                ),
                const Spacer(),

                // Footer micro-enterprise strip & Dream. Plan. Grow.
                FadeTransition(
                  opacity: reducedMotion
                      ? const AlwaysStoppedAnimation<double>(1)
                      : _footerOpacity,
                  child: Column(
                    children: <Widget>[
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
                        style: Theme.of(context).textTheme.titleMedium
                            ?.copyWith(
                              color: colors.brandNavy,
                              fontWeight: FontWeight.w700,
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
              ],
            ),
          ),
        ),
      ),
    );
  }
}
