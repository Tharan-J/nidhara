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

import '../../business_profile/domain/business_profile.dart';

/// Tab 4 — More & Tools Menu preserving the 4-tab bottom navigation structure.
class MoreScreen extends ConsumerWidget {
  const MoreScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l10n = AppLocalizations.of(context);
    final colors = context.nidharaColors;
    final visitCount = ref.watch(tabVisitProvider.select((m) => m[3] ?? 0));
    final profile = ref.watch(businessProfileProvider);

    final profileSubtitle = profile.businessName.isNotEmpty
        ? (profile.location.isNotEmpty && profile.location != 'Pending Intake'
            ? '${profile.businessName} • ${profile.location}'
            : profile.businessName)
        : 'View and manage business details';

    final items =
        <({IconData icon, String title, String subtitle, String route})>[
          (
            icon: Icons.storefront_outlined,
            title: l10n.moreBusinessProfile,
            subtitle: profileSubtitle,
            route: AppRoutes.businessProfile,
          ),
          (
            icon: Icons.receipt_long_outlined,
            title: l10n.moreSalesExpenses,
            subtitle: 'Record daily cash, UPI, and expenses',
            route: AppRoutes.dailyLedger,
          ),
          (
            icon: Icons.fact_check_outlined,
            title: l10n.moreFinancialEvidence,
            subtitle: 'Declared vs records-supported breakdown',
            route: AppRoutes.evidenceExplorer,
          ),
          (
            icon: Icons.account_tree_outlined,
            title: l10n.moreEvidenceGraph,
            subtitle: 'Orders, instalments, suppliers & bank links',
            route: AppRoutes.evidenceGraph,
          ),
          (
            icon: Icons.calculate_outlined,
            title: l10n.moreIncomeFloor,
            subtitle: 'Calculation details & replayable proof',
            route: AppRoutes.incomeFloor,
          ),
          (
            icon: Icons.timeline_rounded,
            title: l10n.moreCreditJourney,
            subtitle: '5-stage preparation checklist',
            route: AppRoutes.creditJourney,
          ),
          (
            icon: Icons.assignment_outlined,
            title: l10n.moreBusinessReport,
            subtitle: 'Lender-ready summary & sharing approval',
            route: AppRoutes.businessReport,
          ),
          (
            icon: Icons.shield_outlined,
            title: l10n.moreConsentPrivacy,
            subtitle: 'Manage or withdraw data permissions',
            route: AppRoutes.consent,
          ),
          (
            icon: Icons.translate_rounded,
            title: l10n.moreLanguageSettings,
            subtitle: 'Switch between English, Tamil & regional scripts',
            route: AppRoutes.language,
          ),
          (
            icon: Icons.notifications_outlined,
            title: l10n.moreNotifications,
            subtitle: 'Missing bills & clarification reminders',
            route: AppRoutes.notifications,
          ),
          (
            icon: Icons.settings_outlined,
            title: l10n.settingsTitle,
            subtitle: 'Voice preferences, offline test mode, sign out',
            route: AppRoutes.settings,
          ),
        ];

    return NidharaScaffold(
      appBar: NidharaAppBar(title: l10n.moreTitle),
      body: ListView(
        padding: AppSpacing.screenInsets,
        children: <Widget>[
          ...items.asMap().entries.map((entry) {
            final index = entry.key;
            final item = entry.value;
            return StaggeredSlideIn(
              key: ValueKey<String>('more-$visitCount-$index'),
              index: index,
              child: Padding(
                padding: const EdgeInsets.only(bottom: AppSpacing.xs),
                child: NidharaCard(
                  padding: const EdgeInsets.symmetric(
                    horizontal: 14,
                    vertical: 12,
                  ),
                  onTap: () => context.push(item.route),
                  child: Row(
                    children: <Widget>[
                      Container(
                        width: 44,
                        height: 44,
                        decoration: BoxDecoration(
                          color: colors.subtleMintSurface,
                          borderRadius: BorderRadius.circular(12),
                        ),
                        child: Icon(item.icon, color: colors.forestGreen),
                      ),
                      const SizedBox(width: AppSpacing.sm),
                      Expanded(
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: <Widget>[
                            Text(
                              item.title,
                              style: Theme.of(context).textTheme.titleMedium,
                            ),
                            const SizedBox(height: 2),
                            Text(
                              item.subtitle,
                              style: Theme.of(context).textTheme.bodySmall,
                            ),
                          ],
                        ),
                      ),
                      Icon(
                        Icons.chevron_right_rounded,
                        color: colors.secondaryText,
                      ),
                    ],
                  ),
                ),
              ),
            );
          }),
          const SizedBox(height: AppSpacing.xs),
          StaggeredSlideIn(
            key: ValueKey<String>('more-$visitCount-help'),
            index: items.length,
            child: NidharaCard(
              backgroundColor: colors.subtleMintSurface,
              onTap: () => _showHelpDialog(context, l10n.moreHelpSupport),
              child: Row(
                children: <Widget>[
                  Icon(Icons.support_agent_rounded, color: colors.brandNavy),
                  const SizedBox(width: AppSpacing.sm),
                  Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: <Widget>[
                        Text(
                          l10n.moreHelpSupport,
                          style: Theme.of(context).textTheme.titleMedium,
                        ),
                        Text(
                          'Speak with NIDHARA or view how calculations work.',
                          style: Theme.of(context).textTheme.bodySmall,
                        ),
                      ],
                    ),
                  ),
                  const Icon(Icons.chevron_right_rounded),
                ],
              ),
            ),
          ),
        ],
      ),
    );
  }

  void _showHelpDialog(BuildContext context, String title) {
    showDialog<void>(
      context: context,
      builder: (context) => AlertDialog(
        title: Text(title),
        content: const Text(
          'NIDHARA prepares your business records for formal credit and schemes. '
          'It never approves loans directly or shares your information without explicit approval.\n\n'
          'Team Secants • Tech4Bharat 2026',
        ),
        actions: <Widget>[
          TextButton(
            onPressed: () => Navigator.of(context).pop(),
            child: const Text('OK'),
          ),
        ],
      ),
    );
  }
}
