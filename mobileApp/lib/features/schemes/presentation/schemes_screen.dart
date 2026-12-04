import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:url_launcher/url_launcher.dart';

import '../../../app/theme/app_spacing.dart';
import '../../../app/theme/theme_extensions.dart';
import '../../../l10n/app_localizations.dart';
import '../../../shared/providers/core_providers.dart';
import '../../../shared/widgets/motion_widgets.dart';
import '../../../shared/widgets/nidhara_common_widgets.dart';
import '../../../shared/widgets/nidhara_scaffold.dart';
import '../../../shared/widgets/status_badges.dart';
import '../domain/scheme_models.dart';

/// Screen 15 — AI Scheme Matching & Official Source Requirements.
///
/// Clearly distinguishes scheme eligibility, lender terms, and guarantee
/// schemes, and never displays arbitrary approval percentages.
class SchemesScreen extends ConsumerWidget {
  const SchemesScreen({super.key});

  Future<void> _openOfficialSource(BuildContext context, String url) async {
    final uri = Uri.tryParse(url);
    if (uri == null || uri.scheme != 'https') return;
    final launched = await launchUrl(uri, mode: LaunchMode.externalApplication);
    if (!launched && context.mounted) {
      ScaffoldMessenger.of(context)
          .showSnackBar(SnackBar(content: Text('Official portal: $url')));
    }
  }

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l10n = AppLocalizations.of(context);
    final lang = ref.watch(languageProvider);
    final schemes = ref.watch(schemesProvider);
    final colors = context.nidharaColors;

    return NidharaScaffold(
      appBar: NidharaAppBar(title: l10n.schemesTitle),
      body: ListView(
        padding: AppSpacing.screenInsets,
        children: <Widget>[
          Text(
            l10n.schemesSubtitle,
            style: Theme.of(context).textTheme.bodyMedium
                ?.copyWith(color: colors.secondaryText),
          ),
          const SizedBox(height: AppSpacing.sm),
          NidharaCard(
            backgroundColor: colors.inProgressBackground,
            borderColor: colors.sunriseOrange.withValues(alpha: 0.4),
            padding: const EdgeInsets.all(14),
            child: Row(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: <Widget>[
                Icon(Icons.info_outline_rounded, color: colors.inProgressText),
                const SizedBox(width: AppSpacing.xs),
                Expanded(
                  child: Text(
                    l10n.schemesDisclaimer,
                    style: Theme.of(context).textTheme.bodySmall?.copyWith(
                      color: colors.inProgressText,
                      fontWeight: FontWeight.w600,
                    ),
                  ),
                ),
              ],
            ),
          ),
          const SizedBox(height: AppSpacing.md),
          ...schemes.asMap().entries.map((entry) {
            final index = entry.key;
            final scheme = entry.value;
            final tone = switch (scheme.matchStatus) {
              PreliminaryMatchStatus.potentialMatch => StatusTone.completed,
              PreliminaryMatchStatus.needsMoreRecords => StatusTone.inProgress,
              PreliminaryMatchStatus.guaranteeSupport => StatusTone.info,
            };

            return StaggeredSlideIn(
              key: ValueKey<String>('scheme-${scheme.id}'),
              index: index,
              child: Padding(
                padding: const EdgeInsets.only(bottom: AppSpacing.md),
                child: NidharaCard(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: <Widget>[
                      Wrap(
                        spacing: 8,
                        runSpacing: 6,
                        children: <Widget>[
                          StatusChip(
                            label: scheme.matchStatus.labelForLanguage(
                              lang.code,
                            ),
                            tone: tone,
                          ),
                          StatusChip(
                            label: scheme.shortTag,
                            tone: scheme.isGuaranteeScheme
                                ? StatusTone.info
                                : StatusTone.neutral,
                            icon: scheme.isGuaranteeScheme
                                ? Icons.shield_outlined
                                : Icons.account_balance_outlined,
                          ),
                        ],
                      ),
                      const SizedBox(height: AppSpacing.sm),
                      Text(
                        scheme.name,
                        style: Theme.of(context).textTheme.titleLarge
                            ?.copyWith(color: colors.brandNavy),
                      ),
                      const SizedBox(height: 6),
                      Text(
                        scheme.purposeForLanguage(lang.code),
                        style: Theme.of(context).textTheme.bodyMedium,
                      ),
                      if (scheme.verifiedTermsSummary != null) ...<Widget>[
                        const SizedBox(height: AppSpacing.sm),
                        Container(
                          width: double.infinity,
                          padding: const EdgeInsets.all(12),
                          decoration: BoxDecoration(
                            color: colors.subtleMintSurface,
                            borderRadius: BorderRadius.circular(12),
                          ),
                          child: Text(
                            scheme.verifiedTermsSummary!,
                            style: Theme.of(context).textTheme.bodySmall,
                          ),
                        ),
                      ],
                      const SizedBox(height: AppSpacing.md),
                      _RequirementGroup(
                        title: l10n.schemesSatisfied,
                        items: scheme.satisfiedRequirements,
                        icon: Icons.check_circle_outline_rounded,
                        iconColor: colors.forestGreen,
                      ),
                      if (scheme.missingRequirements.isNotEmpty) ...<Widget>[
                        const SizedBox(height: AppSpacing.sm),
                        _RequirementGroup(
                          title: l10n.schemesMissing,
                          items: scheme.missingRequirements,
                          icon: Icons.pending_actions_rounded,
                          iconColor: colors.inProgressText,
                        ),
                      ],
                      if (scheme.unverifiedRequirements.isNotEmpty) ...<Widget>[
                        const SizedBox(height: AppSpacing.sm),
                        _RequirementGroup(
                          title: l10n.schemesUnverified,
                          items: scheme.unverifiedRequirements,
                          icon: Icons.help_outline_rounded,
                          iconColor: colors.brandNavy,
                        ),
                      ],
                      const SizedBox(height: AppSpacing.md),
                      Row(
                        children: <Widget>[
                          Expanded(
                            child: Column(
                              crossAxisAlignment: CrossAxisAlignment.start,
                              children: <Widget>[
                                Text(
                                  l10n.schemesNextAction,
                                  style: Theme.of(context)
                                      .textTheme
                                      .labelMedium,
                                ),
                                Text(
                                  scheme.nextActionForLanguage(lang.code),
                                  style: Theme.of(context).textTheme.bodyMedium,
                                ),
                              ],
                            ),
                          ),
                        ],
                      ),
                      const SizedBox(height: AppSpacing.sm),
                      OutlinedButton.icon(
                        onPressed: () => _openOfficialSource(
                          context,
                          scheme.officialSourceUrl,
                        ),
                        icon: const Icon(Icons.open_in_new_rounded, size: 18),
                        label: Text(
                          '${l10n.schemesOfficialSource}: ${scheme.officialSourceName}',
                        ),
                      ),
                    ],
                  ),
                ),
              ),
            );
          }),
        ],
      ),
    );
  }
}

class _RequirementGroup extends StatelessWidget {
  const _RequirementGroup({
    required this.title,
    required this.items,
    required this.icon,
    required this.iconColor,
  });

  final String title;
  final List<String> items;
  final IconData icon;
  final Color iconColor;

  @override
  Widget build(BuildContext context) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: <Widget>[
        Text(
          title,
          style: Theme.of(context).textTheme.labelMedium
              ?.copyWith(fontWeight: FontWeight.w700),
        ),
        const SizedBox(height: 4),
        ...items.map(
          (item) => Padding(
            padding: const EdgeInsets.only(bottom: 4),
            child: Row(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: <Widget>[
                Padding(
                  padding: const EdgeInsets.only(top: 2),
                  child: Icon(icon, size: 16, color: iconColor),
                ),
                const SizedBox(width: 8),
                Expanded(
                  child: Text(
                    item,
                    style: Theme.of(context).textTheme.bodySmall?.copyWith(
                      color: Theme.of(context).colorScheme.onSurface,
                    ),
                  ),
                ),
              ],
            ),
          ),
        ),
      ],
    );
  }
}
