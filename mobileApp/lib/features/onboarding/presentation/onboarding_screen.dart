import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../../app/router/app_routes.dart';
import '../../../app/theme/app_motion.dart';
import '../../../app/theme/app_radius.dart';
import '../../../app/theme/app_spacing.dart';
import '../../../app/theme/theme_extensions.dart';
import '../../../l10n/app_localizations.dart';
import '../../../shared/providers/core_providers.dart';
import '../../../shared/widgets/nidhara_common_widgets.dart';
import '../../../shared/widgets/nidhara_scaffold.dart';
import '../../../shared/widgets/voice_widgets.dart';

/// Screen 03 — Accessible Onboarding.
///
/// Explains record organization, voice-first comfort, explicit permission,
/// and that NIDHARA prepares entrepreneurs for credit rather than approving loans.
class OnboardingScreen extends ConsumerStatefulWidget {
  const OnboardingScreen({super.key});

  @override
  ConsumerState<OnboardingScreen> createState() => _OnboardingScreenState();
}

class _OnboardingScreenState extends ConsumerState<OnboardingScreen> {
  final PageController _pageController = PageController();
  int _pageIndex = 0;

  @override
  void dispose() {
    _pageController.dispose();
    super.dispose();
  }

  Future<void> _finishOnboarding() async {
    await ref.read(appSessionProvider.notifier).completeOnboarding();
    if (!mounted) return;
    context.go(AppRoutes.auth);
  }

  void _speakCard(String text) {
    ScaffoldMessenger.of(context).hideCurrentSnackBar();
    ScaffoldMessenger.of(context).showSnackBar(
      SnackBar(
        content: Text('Spoken guidance: $text'),
        duration: const Duration(seconds: 3),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context);
    final colors = context.nidharaColors;

    final slides = <({IconData icon, Color accent, String title, String body})>[
      (
        icon: Icons.receipt_long_rounded,
        accent: colors.forestGreen,
        title: l10n.onboardingTitle1,
        body: l10n.onboardingBody1,
      ),
      (
        icon: Icons.record_voice_over_rounded,
        accent: colors.sunriseOrange,
        title: l10n.onboardingTitle2,
        body: l10n.onboardingBody2,
      ),
      (
        icon: Icons.verified_user_rounded,
        accent: colors.brandNavy,
        title: l10n.onboardingTitle3,
        body: l10n.onboardingBody3,
      ),
    ];

    final isLast = _pageIndex == slides.length - 1;

    return NidharaScaffold(
      appBar: NidharaAppBar(
        title: l10n.appName,
        showLogo: true,
        actions: <Widget>[
          TextButton(
            onPressed: _finishOnboarding,
            child: Text(l10n.skipForNow),
          ),
        ],
      ),
      body: Column(
        children: <Widget>[
          Expanded(
            child: PageView.builder(
              controller: _pageController,
              itemCount: slides.length,
              onPageChanged: (index) => setState(() => _pageIndex = index),
              itemBuilder: (context, index) {
                final slide = slides[index];
                return SingleChildScrollView(
                  padding: AppSpacing.screenInsets,
                  child: Column(
                    children: <Widget>[
                      const SizedBox(height: AppSpacing.md),
                      Container(
                        width: double.infinity,
                        padding: const EdgeInsets.symmetric(
                          vertical: 36,
                          horizontal: 24,
                        ),
                        decoration: BoxDecoration(
                          color: colors.mintSurface,
                          borderRadius: AppRadius.cardRadius,
                          border: Border.all(color: colors.cardBorder),
                        ),
                        child: Column(
                          children: <Widget>[
                            Container(
                              width: 92,
                              height: 92,
                              decoration: BoxDecoration(
                                color: colors.whiteCard,
                                shape: BoxShape.circle,
                                border: Border.all(
                                  color: slide.accent.withValues(alpha: 0.25),
                                  width: 2,
                                ),
                              ),
                              child: Icon(
                                slide.icon,
                                size: 46,
                                color: slide.accent,
                              ),
                            ),
                            const SizedBox(height: AppSpacing.lg),
                            Text(
                              slide.title,
                              textAlign: TextAlign.center,
                              style: Theme.of(context).textTheme.headlineMedium,
                            ),
                            const SizedBox(height: AppSpacing.sm),
                            Text(
                              slide.body,
                              textAlign: TextAlign.center,
                              style: Theme.of(context).textTheme.bodyLarge
                                  ?.copyWith(color: colors.secondaryText),
                            ),
                            const SizedBox(height: AppSpacing.md),
                            SpeakerReplayButton(
                              tooltip: l10n.languagePreview,
                              onPressed: () =>
                                  _speakCard('${slide.title}. ${slide.body}'),
                            ),
                          ],
                        ),
                      ),
                    ],
                  ),
                );
              },
            ),
          ),
          Row(
            mainAxisAlignment: MainAxisAlignment.center,
            children: List<Widget>.generate(slides.length, (i) {
              final active = i == _pageIndex;
              return AnimatedContainer(
                duration: AppMotion.resolveDuration(
                  context,
                  AppMotion.smallTransition,
                ),
                margin: const EdgeInsets.symmetric(horizontal: 4),
                width: active ? 24 : 8,
                height: 8,
                decoration: BoxDecoration(
                  color: active ? colors.forestGreen : colors.cardBorder,
                  borderRadius: AppRadius.pillRadius,
                ),
              );
            }),
          ),
          Padding(
            padding: AppSpacing.screenInsets,
            child: NidharaPrimaryButton(
              label: isLast ? l10n.onboardingStart : l10n.continueAction,
              onPressed: () {
                if (isLast) {
                  _finishOnboarding();
                } else {
                  _pageController.nextPage(
                    duration: AppMotion.resolveDuration(
                      context,
                      AppMotion.screenTransition,
                    ),
                    curve: AppMotion.standardCurve,
                  );
                }
              },
            ),
          ),
        ],
      ),
    );
  }
}
