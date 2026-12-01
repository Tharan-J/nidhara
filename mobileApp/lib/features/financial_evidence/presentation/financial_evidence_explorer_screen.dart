import 'package:fl_chart/fl_chart.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../../app/router/app_routes.dart';
import '../../../app/theme/app_spacing.dart';
import '../../../app/theme/theme_extensions.dart';
import '../../../core/utils/currency_formatter.dart';
import '../../../l10n/app_localizations.dart';
import '../../../shared/providers/core_providers.dart';
import '../../../shared/widgets/financial_widgets.dart';
import '../../../shared/widgets/nidhara_common_widgets.dart';
import '../../../shared/widgets/nidhara_scaffold.dart';
import '../../../shared/widgets/status_badges.dart';
import '../domain/financial_evidence_models.dart';

/// Screen 12 — Financial Evidence Explorer.
///
/// Clearly separates owner-declared sales, evidence-supported income floor,
/// claims under review, unsupported claims, excluded non-business transfers,
/// and cost-side estimated cash activity range.
class FinancialEvidenceExplorerScreen extends ConsumerStatefulWidget {
  const FinancialEvidenceExplorerScreen({super.key});

  @override
  ConsumerState<FinancialEvidenceExplorerScreen> createState() =>
      _FinancialEvidenceExplorerScreenState();
}

class _FinancialEvidenceExplorerScreenState
    extends ConsumerState<FinancialEvidenceExplorerScreen> {
  bool _technicalView = false;

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context);
    final summary = ref.watch(financialEvidenceProvider);
    final lang = ref.watch(languageProvider);
    final colors = context.nidharaColors;

    return NidharaScaffold(
      appBar: NidharaAppBar(
        title: l10n.evidenceExplorerTitle,
        actions: <Widget>[
          TextButton.icon(
            onPressed: () => setState(() => _technicalView = !_technicalView),
            icon: Icon(
              _technicalView ? Icons.visibility_outlined : Icons.code_rounded,
              size: 18,
            ),
            label: Text(
              _technicalView
                  ? l10n.evidenceSimpleView
                  : l10n.evidenceTechnicalView,
            ),
          ),
        ],
      ),
      body: ListView(
        padding: AppSpacing.screenInsets,
        children: <Widget>[
          if (summary.isDemoData) ...<Widget>[
            Align(
              alignment: Alignment.centerLeft,
              child: DemoModePill(label: l10n.demoModeBadge),
            ),
            const SizedBox(height: AppSpacing.xs),
          ],
          Text(
            summary.assessmentPeriod,
            style: Theme.of(context).textTheme.labelMedium,
          ),
          const SizedBox(height: AppSpacing.sm),

          // Primary comparison
          Row(
            children: <Widget>[
              Expanded(
                child: FinancialAmountCard(
                  title: l10n.evidenceDeclaredLabel,
                  amount: summary.ownerDeclaredRevenueInr,
                  subtitle: 'Total stated by owner',
                  tone: StatusTone.neutral,
                ),
              ),
              const SizedBox(width: AppSpacing.sm),
              Expanded(
                child: FinancialAmountCard(
                  title: l10n.evidenceSupportedLabel,
                  amount: summary.supportedRevenueFloorInr,
                  subtitle: 'Verified bills & UPI',
                  tone: StatusTone.completed,
                  badgeText: _technicalView ? 'Floor' : null,
                  onTap: () => context.push(AppRoutes.incomeFloor),
                ),
              ),
            ],
          ),
          const SizedBox(height: AppSpacing.sm),
          Row(
            children: <Widget>[
              Expanded(
                child: FinancialAmountCard(
                  title: l10n.evidenceUnderReviewLabel,
                  amount: summary.underReviewInr,
                  subtitle: 'Needs clarification',
                  tone: StatusTone.inProgress,
                ),
              ),
              const SizedBox(width: AppSpacing.sm),
              Expanded(
                child: FinancialAmountCard(
                  title: l10n.evidenceExcludedLabel,
                  amount: summary.excludedNonBusinessInr,
                  subtitle: 'Self-transfers & duplicates',
                  tone: StatusTone.attention,
                ),
              ),
            ],
          ),
          const SizedBox(height: AppSpacing.sm),
          FinancialAmountCard(
            title: l10n.evidenceUnsupportedLabel,
            amount: summary.unsupportedInr,
            subtitle: 'Self-declared cash claims without proof yet',
            tone: StatusTone.neutral,
          ),
          const SizedBox(height: AppSpacing.md),

          // Visual Breakdown Chart (when in technical view or for quick visual intuition)
          NidharaCard(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: <Widget>[
                Text(
                  'How your ₹80,000 claim breaks down',
                  style: Theme.of(context).textTheme.titleMedium,
                ),
                const SizedBox(height: AppSpacing.md),
                SizedBox(
                  height: 165,
                  child: BarChart(
                    BarChartData(
                      alignment: BarChartAlignment.spaceAround,
                      maxY: 30000,
                      borderData: FlBorderData(show: false),
                      gridData: const FlGridData(show: false),
                      titlesData: FlTitlesData(
                        leftTitles: const AxisTitles(
                          sideTitles: SideTitles(showTitles: false),
                        ),
                        topTitles: const AxisTitles(
                          sideTitles: SideTitles(showTitles: false),
                        ),
                        rightTitles: const AxisTitles(
                          sideTitles: SideTitles(showTitles: false),
                        ),
                        bottomTitles: AxisTitles(
                          sideTitles: SideTitles(
                            showTitles: true,
                            getTitlesWidget: (value, meta) {
                              final label = switch (value.toInt()) {
                                0 => 'Supported',
                                1 => 'Review',
                                2 => 'Unsup.',
                                _ => 'Excluded',
                              };
                              return Padding(
                                padding: const EdgeInsets.only(top: 6),
                                child: Text(
                                  label,
                                  style: Theme.of(context).textTheme.bodySmall,
                                ),
                              );
                            },
                          ),
                        ),
                      ),
                      barGroups: <BarChartGroupData>[
                        _bar(
                          0,
                          summary.supportedRevenueFloorInr,
                          colors.forestGreen,
                        ),
                        _bar(1, summary.underReviewInr, colors.sunriseOrange),
                        _bar(2, summary.unsupportedInr, colors.secondaryText),
                        _bar(
                          3,
                          summary.excludedNonBusinessInr,
                          colors.destructiveRed,
                        ),
                      ],
                    ),
                  ),
                ),
              ],
            ),
          ),
          const SizedBox(height: AppSpacing.md),

          // Cost-Side Cash Reconstruction (explicitly separated from proven revenue)
          NidharaCard(
            backgroundColor: colors.subtleMintSurface,
            borderColor: colors.forestGreen.withValues(alpha: 0.35),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: <Widget>[
                Row(
                  children: <Widget>[
                    Icon(Icons.insights_rounded, color: colors.brandNavy),
                    const SizedBox(width: 8),
                    Expanded(
                      child: Text(
                        l10n.evidenceEstimatedRangeLabel,
                        style: Theme.of(context).textTheme.titleMedium,
                      ),
                    ),
                    const StatusChip(
                      label: 'Estimate only',
                      tone: StatusTone.info,
                    ),
                  ],
                ),
                const SizedBox(height: 6),
                Text(
                  CurrencyFormatter.formatRange(
                    summary.estimatedCashActivityMinInr,
                    summary.estimatedCashActivityMaxInr,
                  ),
                  style: Theme.of(context).textTheme.titleLarge
                      ?.copyWith(color: colors.brandNavy),
                ),
                const SizedBox(height: 6),
                Text(
                  lang.code == 'ta'
                      ? summary.costReconstructionNoteTa
                      : summary.costReconstructionNoteEn,
                  style: Theme.of(context).textTheme.bodySmall,
                ),
                const SizedBox(height: 6),
                Text(
                  l10n.evidenceSummaryNote,
                  style: Theme.of(context).textTheme.labelMedium
                      ?.copyWith(color: colors.forestGreen),
                ),
              ],
            ),
          ),
          const SizedBox(height: AppSpacing.md),

          // Jump actions to Graph & Deterministic Income Floor Proof
          Row(
            children: <Widget>[
              Expanded(
                child: NidharaSecondaryButton(
                  label: 'Payment Links',
                  icon: Icons.account_tree_outlined,
                  onPressed: () => context.push(AppRoutes.evidenceGraph),
                ),
              ),
              const SizedBox(width: AppSpacing.sm),
              Expanded(
                child: NidharaPrimaryButton(
                  label: 'Replay Proof',
                  icon: Icons.calculate_outlined,
                  onPressed: () => context.push(AppRoutes.incomeFloor),
                ),
              ),
            ],
          ),
          const SizedBox(height: AppSpacing.lg),

          Text(
            'Source Records & Checks',
            style: Theme.of(context).textTheme.titleLarge,
          ),
          const SizedBox(height: AppSpacing.sm),
          ...summary.records.map((record) {
            final StatusTone tone = switch (record.classification) {
              ClaimClassification.supportedRevenue => StatusTone.completed,
              ClaimClassification.underReview => StatusTone.inProgress,
              ClaimClassification.unsupported => StatusTone.neutral,
              ClaimClassification.excludedNonBusiness => StatusTone.attention,
            };

            return Padding(
              padding: const EdgeInsets.only(bottom: AppSpacing.sm),
              child: NidharaCard(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: <Widget>[
                    Row(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: <Widget>[
                        Expanded(
                          child: Text(
                            record.titleForLanguage(lang.code),
                            style: Theme.of(context).textTheme.titleMedium,
                          ),
                        ),
                        const SizedBox(width: 8),
                        Text(
                          CurrencyFormatter.formatInr(record.amountInr),
                          style: Theme.of(context).textTheme.titleMedium
                              ?.copyWith(
                                fontWeight: FontWeight.w800,
                                color: colors.brandNavy,
                              ),
                        ),
                      ],
                    ),
                    const SizedBox(height: 8),
                    Wrap(
                      spacing: 8,
                      runSpacing: 6,
                      children: <Widget>[
                        EvidenceTierBadge(
                          tier: record.tier,
                          languageCode: lang.code,
                          showTechnicalCode: _technicalView,
                        ),
                        if (record.flagReason != null)
                          StatusChip(label: record.flagReason!, tone: tone),
                        if (record.isInstalmentGroup)
                          StatusChip(
                            label:
                                '${record.instalmentCount} instalments merged',
                            tone: StatusTone.info,
                          ),
                      ],
                    ),
                    const SizedBox(height: 8),
                    Text(
                      record.explanationForLanguage(lang.code),
                      style: Theme.of(context).textTheme.bodySmall,
                    ),
                    const SizedBox(height: 8),
                    Text(
                      'Independent sources: ${record.independentSources.join(' • ')}',
                      style: Theme.of(context).textTheme.labelMedium
                          ?.copyWith(color: colors.forestGreen),
                    ),
                  ],
                ),
              ),
            );
          }),
        ],
      ),
    );
  }

  BarChartGroupData _bar(int x, double y, Color color) {
    return BarChartGroupData(
      x: x,
      barRods: <BarChartRodData>[
        BarChartRodData(
          toY: y,
          color: color,
          width: 24,
          borderRadius: const BorderRadius.vertical(top: Radius.circular(6)),
        ),
      ],
    );
  }
}
