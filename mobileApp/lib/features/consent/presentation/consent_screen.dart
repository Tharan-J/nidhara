import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../../app/router/app_routes.dart';
import '../../../app/theme/app_spacing.dart';
import '../../../app/theme/theme_extensions.dart';
import '../../../l10n/app_localizations.dart';
import '../../../shared/providers/core_providers.dart';
import '../../../shared/widgets/motion_widgets.dart';
import '../../../shared/widgets/nidhara_common_widgets.dart';
import '../../../shared/widgets/nidhara_scaffold.dart';
import '../../../shared/widgets/status_badges.dart';
import '../domain/consent_state.dart';

/// Screen 05 — Granular Consent & Privacy Control.
///
/// No pre-selected permissions; explains what is collected, why, and who
/// receives it, and allows declining or withdrawing at any time.
class ConsentScreen extends ConsumerWidget {
  const ConsentScreen({super.key, this.isFromSettings = false});

  final bool isFromSettings;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l10n = AppLocalizations.of(context);
    final consents = ref.watch(consentProvider);
    final colors = context.nidharaColors;

    final items =
        <
          ({
            ConsentKey key,
            IconData icon,
            String title,
            String desc,
            String recipient,
          })
        >[
          (
            key: ConsentKey.financialRecords,
            icon: Icons.account_balance_wallet_outlined,
            title: l10n.consentFinancialTitle,
            desc: l10n.consentFinancialDesc,
            recipient: 'Stored for your business preparation only',
          ),
          (
            key: ConsentKey.documentOcr,
            icon: Icons.document_scanner_outlined,
            title: l10n.consentDocsTitle,
            desc: l10n.consentDocsDesc,
            recipient: 'Document extraction service (with your review)',
          ),
          (
            key: ConsentKey.microphoneVoice,
            icon: Icons.mic_none_rounded,
            title: l10n.consentMicTitle,
            desc: l10n.consentMicDesc,
            recipient: 'Speech-to-text only when you tap Speak Now',
          ),
          (
            key: ConsentKey.consistencyVerification,
            icon: Icons.fact_check_outlined,
            title: l10n.consentVerifyTitle,
            desc: l10n.consentVerifyDesc,
            recipient: 'NIDHARA verification checks',
          ),
          (
            key: ConsentKey.externalDossierSharing,
            icon: Icons.share_outlined,
            title: l10n.consentShareTitle,
            desc: l10n.consentShareDesc,
            recipient: 'Only the bank or scheme portal you approve',
          ),
        ];

    return NidharaScaffold(
      appBar: NidharaAppBar(title: l10n.consentTitle),
      body: Column(
        children: <Widget>[
          Expanded(
            child: ListView(
              padding: AppSpacing.screenInsets,
              children: <Widget>[
                Text(
                  l10n.consentSubtitle,
                  style: Theme.of(context).textTheme.bodyMedium,
                ),
                const SizedBox(height: AppSpacing.sm),
                StatusChip(
                  label: l10n.consentRequiredNote,
                  tone: StatusTone.info,
                  icon: Icons.shield_outlined,
                ),
                const SizedBox(height: AppSpacing.md),
                ...items.asMap().entries.map((entry) {
                  final index = entry.key;
                  final item = entry.value;
                  final granted = consents[item.key] ?? false;
                  return StaggeredSlideIn(
                    key: ValueKey<String>('consent-${item.key.name}'),
                    index: index,
                    child: Padding(
                      padding: const EdgeInsets.only(bottom: AppSpacing.sm),
                      child: NidharaCard(
                        backgroundColor: granted
                            ? colors.subtleMintSurface
                            : colors.whiteCard,
                        borderColor: granted
                            ? colors.forestGreen
                            : colors.cardBorder,
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: <Widget>[
                            Row(
                              children: <Widget>[
                                Icon(item.icon, color: colors.forestGreen),
                                const SizedBox(width: AppSpacing.xs),
                                Expanded(
                                  child: Text(
                                    item.title,
                                    style: Theme.of(context)
                                        .textTheme
                                        .titleMedium,
                                  ),
                                ),
                                if (granted) ...<Widget>[
                                  AnimatedSuccessCheck(
                                    color: colors.forestGreen,
                                    size: 20,
                                  ),
                                  const SizedBox(width: 4),
                                ],
                                Switch.adaptive(
                                  value: granted,
                                  onChanged: (val) => ref
                                      .read(consentProvider.notifier)
                                      .setConsent(item.key, val),
                                ),
                              ],
                            ),
                            const SizedBox(height: AppSpacing.xxs),
                            Text(
                              item.desc,
                              style: Theme.of(context).textTheme.bodySmall,
                            ),
                            const SizedBox(height: 6),
                            Text(
                              'Shared with: ${item.recipient}',
                              style: Theme.of(context).textTheme.labelMedium
                                  ?.copyWith(color: colors.brandNavy),
                            ),
                          ],
                        ),
                      ),
                    ),
                  );
                }),
              ],
            ),
          ),
          Padding(
            padding: AppSpacing.screenInsets,
            child: NidharaPrimaryButton(
              label: l10n.consentAcceptContinue,
              onPressed: () async {
                await ref.read(appSessionProvider.notifier).completeConsent();
                if (!context.mounted) return;
                if (context.canPop()) {
                  context.pop();
                } else {
                  context.go(AppRoutes.home);
                }
              },
            ),
          ),
        ],
      ),
    );
  }
}
