import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../../app/router/app_routes.dart';
import '../../../app/theme/app_motion.dart';
import '../../../app/theme/app_radius.dart';
import '../../../app/theme/app_spacing.dart';
import '../../../app/theme/theme_extensions.dart';
import '../../../core/localization/supported_language.dart';
import '../../../l10n/app_localizations.dart';
import '../../../shared/providers/core_providers.dart';
import '../../../shared/widgets/motion_widgets.dart';
import '../../../shared/widgets/nidhara_common_widgets.dart';
import '../../../shared/widgets/nidhara_scaffold.dart';
import '../../../shared/widgets/status_badges.dart';
import '../../consent/domain/consent_state.dart';

/// Screen 02 — Native-Script Language Selection.
class LanguageSelectionScreen extends ConsumerStatefulWidget {
  const LanguageSelectionScreen({super.key, this.isFromSettings = false});

  final bool isFromSettings;

  @override
  ConsumerState<LanguageSelectionScreen> createState() =>
      _LanguageSelectionScreenState();
}

class _LanguageSelectionScreenState
    extends ConsumerState<LanguageSelectionScreen> {
  String? _previewingCode;

  void _previewLanguage(SupportedLanguage lang) {
    setState(() => _previewingCode = lang.code);
    ScaffoldMessenger.of(context).hideCurrentSnackBar();
    ScaffoldMessenger.of(context).showSnackBar(
      SnackBar(
        content: Text('${lang.nativeName}: "${lang.previewPhrase}"'),
        duration: const Duration(seconds: 3),
      ),
    );
    Future<void>.delayed(const Duration(seconds: 2), () {
      if (mounted && _previewingCode == lang.code) {
        setState(() => _previewingCode = null);
      }
    });
  }

  Future<void> _continue() async {
    await ref.read(appSessionProvider.notifier).markLanguageSelected();
    if (!mounted) return;
    if (widget.isFromSettings) {
      context.pop();
    } else {
      context.go(AppRoutes.onboarding);
    }
  }

  Future<void> _launchTamilDemo() async {
    await ref.read(consentProvider.notifier).grantDemoConsents();
    await ref.read(appSessionProvider.notifier).enterInstantDemoSession();
    if (!mounted) return;
    context.go(AppRoutes.home);
  }

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context);
    final selected = ref.watch(languageProvider);
    final colors = context.nidharaColors;

    return NidharaScaffold(
      appBar: NidharaAppBar(
        title: l10n.languageTitle,
        showLogo: !widget.isFromSettings,
      ),
      body: Column(
        children: <Widget>[
          Expanded(
            child: ListView(
              padding: AppSpacing.screenInsets,
              children: <Widget>[
                Text(
                  l10n.languageSubtitle,
                  style: Theme.of(context).textTheme.bodyMedium
                      ?.copyWith(color: colors.secondaryText),
                ),
                const SizedBox(height: AppSpacing.md),
                ...SupportedLanguage.values.asMap().entries.map((entry) {
                  final index = entry.key;
                  final lang = entry.value;
                  final isSelected = lang == selected;
                  final isPreviewing = _previewingCode == lang.code;
                  return StaggeredSlideIn(
                    key: ValueKey<String>('lang-${lang.code}'),
                    index: index,
                    child: Padding(
                      padding: const EdgeInsets.only(bottom: AppSpacing.sm),
                      child: Semantics(
                        selected: isSelected,
                        button: true,
                        label: '${lang.nativeName} (${lang.englishName})',
                        child: AnimatedContainer(
                          duration: AppMotion.resolveDuration(
                            context,
                            AppMotion.smallTransition,
                          ),
                          decoration: BoxDecoration(
                            color: isSelected
                                ? colors.mintSurface
                                : colors.whiteCard,
                            borderRadius: AppRadius.cardRadius,
                            border: Border.all(
                              color: isSelected
                                  ? colors.forestGreen
                                  : colors.cardBorder,
                              width: isSelected ? 2 : 1,
                            ),
                          ),
                          child: InkWell(
                            onTap: () => ref
                                .read(languageProvider.notifier)
                                .selectLanguage(lang),
                            borderRadius: AppRadius.cardRadius,
                            child: Padding(
                              padding: const EdgeInsets.symmetric(
                                horizontal: AppSpacing.md,
                                vertical: 14,
                              ),
                              child: Row(
                                children: <Widget>[
                                  Icon(
                                    isSelected
                                        ? Icons.radio_button_checked_rounded
                                        : Icons.radio_button_unchecked_rounded,
                                    color: isSelected
                                        ? colors.forestGreen
                                        : colors.secondaryText,
                                  ),
                                  const SizedBox(width: AppSpacing.xs),
                                  Expanded(
                                    child: Column(
                                      crossAxisAlignment:
                                          CrossAxisAlignment.start,
                                      children: <Widget>[
                                        Text(
                                          lang.nativeName,
                                          style: Theme.of(context)
                                              .textTheme
                                              .titleLarge,
                                        ),
                                        const SizedBox(height: 2),
                                        Row(
                                          children: <Widget>[
                                            Text(
                                              '${lang.englishName} • ${lang.greeting}',
                                              style: Theme.of(context)
                                                  .textTheme
                                                  .bodySmall,
                                            ),
                                            if (lang.localizationStatus ==
                                                LanguageCoverageStatus
                                                    .coreStrings) ...<Widget>[
                                              const SizedBox(width: 6),
                                              const StatusChip(
                                                label: 'Beta',
                                                tone: StatusTone.neutral,
                                              ),
                                            ],
                                          ],
                                        ),
                                      ],
                                    ),
                                  ),
                                  AccessibleIconButton(
                                    icon: isPreviewing
                                        ? Icons.volume_up_rounded
                                        : Icons.volume_down_rounded,
                                    tooltip: l10n.languagePreview,
                                    color: colors.forestGreen,
                                    backgroundColor: colors.whiteCard,
                                    onPressed: () => _previewLanguage(lang),
                                  ),
                                ],
                              ),
                            ),
                          ),
                        ),
                      ),
                    ),
                  );
                }),
                if (!widget.isFromSettings) ...<Widget>[
                  const SizedBox(height: AppSpacing.xs),
                  NidharaCard(
                    backgroundColor: colors.subtleMintSurface,
                    onTap: _launchTamilDemo,
                    child: Row(
                      children: <Widget>[
                        Icon(
                          Icons.play_circle_fill_rounded,
                          color: colors.sunriseOrange,
                          size: 32,
                        ),
                        const SizedBox(width: AppSpacing.sm),
                        Expanded(
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: <Widget>[
                              Text(
                                'Try Instant Hackathon Demo (தமிழ்)',
                                style: Theme.of(context).textTheme.titleMedium,
                              ),
                              const SizedBox(height: 2),
                              Text(
                                'Explore Sri Lakshmi Tailoring directly with pre-filled sample data.',
                                style: Theme.of(context).textTheme.bodySmall,
                              ),
                            ],
                          ),
                        ),
                        const Icon(Icons.chevron_right_rounded),
                      ],
                    ),
                  ),
                ],
              ],
            ),
          ),
          Padding(
            padding: AppSpacing.screenInsets,
            child: NidharaPrimaryButton(
              label: l10n.continueAction,
              onPressed: _continue,
            ),
          ),
        ],
      ),
    );
  }
}
