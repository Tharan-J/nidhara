import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../../app/router/app_routes.dart';
import '../../../app/theme/app_colors.dart';
import '../../../app/theme/app_radius.dart';
import '../../../app/theme/app_spacing.dart';
import '../../../app/theme/theme_extensions.dart';
import '../../../core/utils/currency_formatter.dart';
import '../../../l10n/app_localizations.dart';
import '../../../shared/providers/core_providers.dart';
import '../../../shared/widgets/financial_widgets.dart';
import '../../../shared/widgets/motion_widgets.dart';
import '../../../shared/widgets/nidhara_common_widgets.dart';
import '../../../shared/widgets/nidhara_scaffold.dart';
import '../../../shared/widgets/status_badges.dart';
import '../../../shared/widgets/voice_widgets.dart';
import '../../business_profile/domain/business_profile.dart';
import '../../credit_journey/domain/credit_journey_models.dart';
import '../../financial_evidence/domain/financial_evidence_models.dart';
import '../../notifications/domain/notification_item.dart';
import '../../schemes/domain/scheme_models.dart';

/// Screen 06 — Home Dashboard.
class HomeDashboardScreen extends ConsumerWidget {
  const HomeDashboardScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l10n = AppLocalizations.of(context);
    final colors = context.nidharaColors;
    final lang = ref.watch(languageProvider);
    final session = ref.watch(appSessionProvider);
    final profile = ref.watch(businessProfileProvider);
    final evidence = ref.watch(financialEvidenceProvider);
    final journey = ref.watch(creditJourneyProvider);
    final schemes = ref.watch(schemesProvider);
    final notifications = ref.watch(notificationsProvider);
    final unreadCount = notifications.where((n) => !n.isRead).length;
    final visitCount = ref.watch(tabVisitProvider.select((m) => m[0] ?? 1));

    return NidharaScaffold(
      appBar: NidharaAppBar(
        title: l10n.appName,
        showLogo: true,
        actions: <Widget>[
          Padding(
            padding: const EdgeInsets.only(right: 4),
            child: ActionChip(
              avatar: Icon(
                Icons.translate_rounded,
                size: 16,
                color: colors.forestGreen,
              ),
              label: Text(lang.nativeName),
              backgroundColor: colors.whiteCard,
              side: BorderSide(color: colors.cardBorder),
              onPressed: () => context.push(AppRoutes.language),
            ),
          ),
          Stack(
            alignment: Alignment.center,
            children: <Widget>[
              AccessibleIconButton(
                icon: Icons.notifications_outlined,
                tooltip: l10n.notificationsTitle,
                onPressed: () => context.push(AppRoutes.notifications),
              ),
              if (unreadCount > 0)
                Positioned(
                  top: 8,
                  right: 8,
                  child: Container(
                    width: 16,
                    height: 16,
                    decoration: BoxDecoration(
                      color: colors.sunriseOrange,
                      shape: BoxShape.circle,
                    ),
                    alignment: Alignment.center,
                    child: Text(
                      '$unreadCount',
                      style: const TextStyle(
                        fontSize: 10,
                        fontWeight: FontWeight.w800,
                        color: AppColors.primaryText,
                      ),
                    ),
                  ),
                ),
            ],
          ),
          const SizedBox(width: 6),
        ],
      ),
      body: ListView(
        padding: AppSpacing.screenInsets,
        children: <Widget>[
          if (session.isDemoMode) ...<Widget>[
            Align(
              alignment: Alignment.centerLeft,
              child: DemoModePill(label: l10n.demoModeBadge),
            ),
            const SizedBox(height: AppSpacing.sm),
          ],
          // Personalized Greeting + Business Profile Card
          StaggeredSlideIn(
            key: ValueKey<String>('home-$visitCount-0'),
            index: 0,
            child: NidharaCard(
              gradient: AppColors.mintHeroGradient,
              onTap: () => context.push(AppRoutes.businessProfile),
              child: Row(
                children: <Widget>[
                  Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: <Widget>[
                        Text(
                          '${l10n.greetingWelcome}, ${profile.ownerName.split(' ').first}',
                          style: Theme.of(context).textTheme.headlineMedium,
                        ),
                        const SizedBox(height: 4),
                        Text(
                          profile.businessName,
                          style: Theme.of(context).textTheme.titleMedium
                              ?.copyWith(color: colors.forestGreen),
                        ),
                        const SizedBox(height: 2),
                        Text(
                          '${profile.category} • ${profile.location}',
                          style: Theme.of(context).textTheme.bodySmall,
                        ),
                      ],
                    ),
                  ),
                  Container(
                    padding: const EdgeInsets.all(10),
                    decoration: BoxDecoration(
                      color: colors.whiteCard,
                      borderRadius: AppRadius.chipRadius,
                      border: Border.all(color: colors.cardBorder),
                    ),
                    child: Icon(
                      Icons.storefront_rounded,
                      color: colors.forestGreen,
                      size: 28,
                    ),
                  ),
                ],
              ),
            ),
          ),
          const SizedBox(height: AppSpacing.md),

          // Prominent Animated Speak Now CTA
          StaggeredSlideIn(
            key: ValueKey<String>('home-$visitCount-1'),
            index: 1,
            child: VoiceActionButton(
              label: l10n.speakNow,
              subtitle: l10n.tapToSpeak,
              onPressed: () => context.push(AppRoutes.voiceAssistant),
            ),
          ),
          const SizedBox(height: AppSpacing.md),

          // Preparation Readiness Card (computed from real stage completion rules)
          StaggeredSlideIn(
            key: ValueKey<String>('home-$visitCount-2'),
            index: 2,
            child: NidharaCard(
              onTap: () => context.push(AppRoutes.creditJourney),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: <Widget>[
                  Row(
                    children: <Widget>[
                      ProgressRing(
                        progress: journey.completionRatio,
                        centerText:
                            '${journey.completedCount}/${journey.totalCount}',
                      ),
                      const SizedBox(width: AppSpacing.md),
                      Expanded(
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: <Widget>[
                            Text(
                              l10n.homePreparationStatus,
                              style: Theme.of(context).textTheme.titleMedium,
                            ),
                            const SizedBox(height: 4),
                            Text(
                              l10n.homePreparationSummary(
                                journey.completedCount,
                                journey.totalCount,
                              ),
                              style: Theme.of(context).textTheme.bodyMedium,
                            ),
                            const SizedBox(height: 6),
                            StatusChip(
                              label: l10n.moreCreditJourney,
                              tone: StatusTone.info,
                              icon: Icons.timeline_rounded,
                            ),
                          ],
                        ),
                      ),
                    ],
                  ),
                  const SizedBox(height: AppSpacing.sm),
                  Text(
                    l10n.homeReadinessDisclaimer,
                    style: Theme.of(context).textTheme.bodySmall,
                  ),
                ],
              ),
            ),
          ),
          const SizedBox(height: AppSpacing.md),

          // Declared vs Evidence-Supported Revenue Comparison
          StaggeredSlideIn(
            key: ValueKey<String>('home-$visitCount-3'),
            index: 3,
            child: LayoutBuilder(
              builder: (context, constraints) {
                final narrow = constraints.maxWidth < 340;
                final declaredCard = FinancialAmountCard(
                  title: l10n.homeDeclaredRevenue,
                  amount: profile.declaredMonthlyRevenueInr,
                  subtitle: 'Self-declared figure',
                  tone: StatusTone.neutral,
                  onTap: () => context.push(AppRoutes.evidenceExplorer),
                );
                final supportedCard = FinancialAmountCard(
                  title: l10n.homeSupportedRevenue,
                  amount: evidence.supportedRevenueFloorInr,
                  subtitle: 'Verified bills & UPI',
                  tone: StatusTone.completed,
                  badgeText: 'T1–T3',
                  onTap: () => context.push(AppRoutes.evidenceExplorer),
                );

                if (narrow) {
                  return Column(
                    children: <Widget>[
                      declaredCard,
                      const SizedBox(height: AppSpacing.sm),
                      supportedCard,
                    ],
                  );
                }
                return Row(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: <Widget>[
                    Expanded(child: declaredCard),
                    const SizedBox(width: AppSpacing.sm),
                    Expanded(child: supportedCard),
                  ],
                );
              },
            ),
          ),
          const SizedBox(height: AppSpacing.md),

          // Quick Actions: Document Upload & Record Sale/Expense
          Row(
            children: <Widget>[
              Expanded(
                child: _QuickActionTile(
                  icon: Icons.document_scanner_rounded,
                  label: l10n.homeUploadDocAction,
                  accent: colors.forestGreen,
                  onTap: () => context.push(AppRoutes.documentCapture),
                ),
              ),
              const SizedBox(width: AppSpacing.sm),
              Expanded(
                child: _QuickActionTile(
                  icon: Icons.add_chart_rounded,
                  label: l10n.homeRecordSaleAction,
                  accent: colors.sunriseOrange,
                  onTap: () => context.push(AppRoutes.dailyLedger),
                ),
              ),
            ],
          ),
          const SizedBox(height: AppSpacing.md),

          // Preliminary Scheme Match Preview
          NidharaCard(
            onTap: () => context.go(AppRoutes.schemes),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: <Widget>[
                Row(
                  children: <Widget>[
                    Expanded(
                      child: Text(
                        l10n.homeSchemeStatusTitle,
                        style: Theme.of(context).textTheme.titleMedium,
                      ),
                    ),
                    Text(
                      l10n.homeViewAll,
                      style: Theme.of(context).textTheme.labelLarge
                          ?.copyWith(color: colors.forestGreen),
                    ),
                  ],
                ),
                const SizedBox(height: AppSpacing.xs),
                Text(
                  schemes.first.name,
                  style: Theme.of(context).textTheme.titleMedium
                      ?.copyWith(color: colors.brandNavy),
                ),
                const SizedBox(height: 4),
                Text(
                  schemes.first.purposeForLanguage(lang.code),
                  style: Theme.of(context).textTheme.bodySmall,
                ),
                const SizedBox(height: AppSpacing.xs),
                StatusChip(
                  label: schemes.first.matchStatus.labelForLanguage(lang.code),
                  tone: StatusTone.completed,
                ),
              ],
            ),
          ),
          const SizedBox(height: AppSpacing.md),

          // Collapsible Four-Agent Activity Timeline
          AgentTimelineCard(
            events: evidence.agentEvents,
            title: l10n.agentTimelineTitle,
            simulatedLabel: l10n.agentTimelineDemoTag,
            languageCode: lang.code,
            isDemoMode: session.isDemoMode,
          ),
          const SizedBox(height: AppSpacing.md),

          // Personalized Next Steps
          Text(
            l10n.homeNextStepsTitle,
            style: Theme.of(context).textTheme.titleLarge,
          ),
          const SizedBox(height: AppSpacing.sm),
          _NextStepTile(
            icon: Icons.help_outline_rounded,
            title: lang.code == 'ta'
                ? '₹6,000 குடும்பப் பரிமாற்றத்திற்கு குறிப்பு சேர்க்கவும்'
                : 'Clarify ₹6,000 family transfer in records',
            subtitle: lang.code == 'ta'
                ? 'விற்பனையா அல்லது குடும்ப உதவியா என உறுதிப்படுத்தவும்'
                : 'Confirm whether customer repayment or household transfer',
            onTap: () => context.push(AppRoutes.evidenceExplorer),
          ),
          const SizedBox(height: AppSpacing.xs),
          _NextStepTile(
            icon: Icons.receipt_rounded,
            title: lang.code == 'ta'
                ? 'பள்ளி சீருடை பில் #104-ஐ உறுதிப்படுத்தவும்'
                : 'Confirm OCR details on School Uniform Bill #104',
            subtitle: lang.code == 'ta'
                ? 'ஆவணப் பெட்டகத்தில் படிக்கப்பட்ட விவரங்களைச் சரிபார்க்கவும்'
                : 'Invoice amount ${CurrencyFormatter.formatInr(10500)}',
            onTap: () => context.go(AppRoutes.documents),
          ),
          const SizedBox(height: AppSpacing.xs),
          _NextStepTile(
            icon: Icons.description_outlined,
            title: lang.code == 'ta'
                ? 'உங்கள் தொழில் அறிக்கையைப் பார்வையிடவும்'
                : 'Preview Your Business Report',
            subtitle: lang.code == 'ta'
                ? 'வங்கியுடன் பகிர்வதற்கு முன் முழு சுருக்கத்தையும் பார்க்கவும்'
                : 'Review proof summary & scheme checklist before sharing',
            onTap: () => context.push(AppRoutes.businessReport),
          ),
          const SizedBox(height: AppSpacing.lg),
        ],
      ),
    );
  }
}

class _QuickActionTile extends StatelessWidget {
  const _QuickActionTile({
    required this.icon,
    required this.label,
    required this.accent,
    required this.onTap,
  });

  final IconData icon;
  final String label;
  final Color accent;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final colors = context.nidharaColors;
    return NidharaCard(
      padding: const EdgeInsets.all(14),
      onTap: onTap,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: <Widget>[
          Container(
            width: 44,
            height: 44,
            decoration: BoxDecoration(
              color: colors.subtleMintSurface,
              borderRadius: AppRadius.chipRadius,
            ),
            child: Icon(icon, color: accent, size: 24),
          ),
          const SizedBox(height: AppSpacing.sm),
          Text(
            label,
            style: Theme.of(context).textTheme.titleMedium
                ?.copyWith(fontSize: 15),
            maxLines: 2,
            overflow: TextOverflow.ellipsis,
          ),
        ],
      ),
    );
  }
}

class _NextStepTile extends StatelessWidget {
  const _NextStepTile({
    required this.icon,
    required this.title,
    required this.subtitle,
    required this.onTap,
  });

  final IconData icon;
  final String title;
  final String subtitle;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final colors = context.nidharaColors;
    return NidharaCard(
      padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 12),
      onTap: onTap,
      child: Row(
        children: <Widget>[
          Icon(icon, color: colors.forestGreen),
          const SizedBox(width: AppSpacing.sm),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: <Widget>[
                Text(
                  title,
                  style: Theme.of(context).textTheme.titleMedium
                      ?.copyWith(fontSize: 15),
                ),
                const SizedBox(height: 2),
                Text(subtitle, style: Theme.of(context).textTheme.bodySmall),
              ],
            ),
          ),
          Icon(Icons.chevron_right_rounded, color: colors.secondaryText),
        ],
      ),
    );
  }
}
