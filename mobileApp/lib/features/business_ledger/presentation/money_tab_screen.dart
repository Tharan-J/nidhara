import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../../app/router/app_routes.dart';
import '../../../app/theme/app_colors.dart';
import '../../../app/theme/app_typography.dart';
import '../../../shared/providers/core_providers.dart';
import '../../../shared/providers/live_workflow_providers.dart';
import '../../../shared/widgets/live_state_widgets.dart';
import '../../../shared/widgets/nidhara_scaffold.dart';
import '../../../shared/widgets/status_badges.dart';

/// Screen 02 — Money Tab
/// Rebuilt to strictly reproduce `nidhara_money_tab/code.html`.
class MoneyTabScreen extends ConsumerStatefulWidget {
  const MoneyTabScreen({super.key});

  @override
  ConsumerState<MoneyTabScreen> createState() => _MoneyTabScreenState();
}

class _MoneyTabScreenState extends ConsumerState<MoneyTabScreen> {
  String _selectedPeriod = 'week';
  final Set<String> _remindedUsers = <String>{};

  final Map<String, ({String inAmt, String outAmt, String keptAmt})> _data = {
    'today': (inAmt: '₹1,200', outAmt: '₹850', keptAmt: '₹350'),
    'week': (inAmt: '₹18,400', outAmt: '₹11,200', keptAmt: '₹7,200'),
    'month': (inAmt: '₹64,800', outAmt: '₹41,300', keptAmt: '₹23,500'),
  };

  @override
  Widget build(BuildContext context) {
    final isMock = ref.watch(appModeProvider).isMock;
    if (!isMock) {
      return _buildLiveMoneyTab(context);
    }
    final periodInfo = _data[_selectedPeriod]!;

    return NidharaScaffold(
      backgroundColor: AppColors.background,
      body: Stack(
        children: <Widget>[
          // Background ambient soft blur orbs
          Positioned(
            top: -64,
            right: -64,
            child: Container(
              width: 256,
              height: 256,
              decoration: BoxDecoration(
                shape: BoxShape.circle,
                color: AppColors.mintSurface.withValues(alpha: 0.70),
              ),
            ),
          ),
          Positioned(
            top: 288,
            left: -80,
            child: Container(
              width: 224,
              height: 224,
              decoration: BoxDecoration(
                shape: BoxShape.circle,
                color: AppColors.badgeAmberBg.withValues(alpha: 0.40),
              ),
            ),
          ),

          ListView(
            padding: const EdgeInsets.symmetric(horizontal: 20, vertical: 12),
            children: <Widget>[
              // Header Row
              Row(
                mainAxisAlignment: MainAxisAlignment.spaceBetween,
                children: <Widget>[
                  Text(
                    'Money',
                    style: AppTypography.displayHeroMobile.copyWith(
                      color: AppColors.textPrimary,
                    ),
                  ),
                  OutlinedButton.icon(
                    onPressed: () => context.push(AppRoutes.moneyHistory),
                    icon: const Icon(
                      Icons.add,
                      size: 18,
                      color: AppColors.primaryContainer,
                    ),
                    label: const Text(
                      'Add entry',
                      style: TextStyle(
                        fontFamily: 'Plus Jakarta Sans',
                        fontWeight: FontWeight.w600,
                        fontSize: 14,
                        color: AppColors.primaryContainer,
                      ),
                    ),
                    style: OutlinedButton.styleFrom(
                      backgroundColor: AppColors.surfaceCard,
                      side: const BorderSide(color: AppColors.borderCard),
                      shape: const StadiumBorder(),
                      padding: const EdgeInsets.symmetric(
                        horizontal: 16,
                        vertical: 10,
                      ),
                    ),
                  ),
                ],
              ),
              const SizedBox(height: 16),

              // Period Selector Pills
              Row(
                children: <Widget>[
                  _buildPeriodPill('today', 'Today'),
                  const SizedBox(width: 8),
                  _buildPeriodPill('week', 'This Week'),
                  const SizedBox(width: 8),
                  _buildPeriodPill('month', 'This Month'),
                ],
              ),
              const SizedBox(height: 16),

              // Prominent Summary Card
              Container(
                padding: const EdgeInsets.all(20),
                decoration: BoxDecoration(
                  color: AppColors.surfaceCard,
                  borderRadius: BorderRadius.circular(24),
                  border: Border.all(color: AppColors.borderCard),
                  boxShadow: const <BoxShadow>[
                    BoxShadow(
                      color: Color(0x0C0F2A5C),
                      blurRadius: 16,
                      offset: Offset(0, 4),
                    ),
                  ],
                ),
                child: Column(
                  children: <Widget>[
                    Row(
                      children: <Widget>[
                        // Money In
                        Expanded(
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: <Widget>[
                              Row(
                                children: <Widget>[
                                  Container(
                                    width: 28,
                                    height: 28,
                                    decoration: const BoxDecoration(
                                      color: AppColors.badgeMintBg,
                                      shape: BoxShape.circle,
                                    ),
                                    child: const Icon(
                                      Icons.arrow_upward_rounded,
                                      size: 16,
                                      color: AppColors.badgeMintText,
                                    ),
                                  ),
                                  const SizedBox(width: 8),
                                  Text(
                                    'Money in',
                                    style: AppTypography.bodySm,
                                  ),
                                ],
                              ),
                              const SizedBox(height: 6),
                              Text(
                                periodInfo.inAmt,
                                style: AppTypography.displayHeroMobile,
                              ),
                            ],
                          ),
                        ),
                        Container(width: 1, height: 48, color: AppColors.borderCard),
                        const SizedBox(width: 16),
                        // Money Out
                        Expanded(
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: <Widget>[
                              Row(
                                children: <Widget>[
                                  Container(
                                    width: 28,
                                    height: 28,
                                    decoration: const BoxDecoration(
                                      color: AppColors.badgeAmberBg,
                                      shape: BoxShape.circle,
                                    ),
                                    child: const Icon(
                                      Icons.arrow_downward_rounded,
                                      size: 16,
                                      color: AppColors.badgeAmberText,
                                    ),
                                  ),
                                  const SizedBox(width: 8),
                                  Text(
                                    'Money out',
                                    style: AppTypography.bodySm,
                                  ),
                                ],
                              ),
                              const SizedBox(height: 6),
                              Text(
                                periodInfo.outAmt,
                                style: AppTypography.displayHeroMobile,
                              ),
                            ],
                          ),
                        ),
                      ],
                    ),
                    const SizedBox(height: 14),
                    const Divider(color: AppColors.borderCard),
                    const SizedBox(height: 10),
                    Row(
                      children: <Widget>[
                        const Icon(
                          Icons.check_circle_rounded,
                          size: 20,
                          color: AppColors.primaryContainer,
                        ),
                        const SizedBox(width: 8),
                        Expanded(
                          child: RichText(
                            text: TextSpan(
                              style: AppTypography.bodyMd,
                              children: <TextSpan>[
                                const TextSpan(text: "You've kept "),
                                TextSpan(
                                  text: periodInfo.keptAmt,
                                  style: const TextStyle(
                                    fontWeight: FontWeight.w700,
                                    color: AppColors.primaryContainer,
                                  ),
                                ),
                                TextSpan(text: ' $_selectedPeriod.'),
                              ],
                            ),
                          ),
                        ),
                      ],
                    ),
                  ],
                ),
              ),
              const SizedBox(height: 16),

              // Who Owes You Card
              Container(
                padding: const EdgeInsets.all(20),
                decoration: BoxDecoration(
                  color: AppColors.mintSurface,
                  borderRadius: BorderRadius.circular(24),
                ),
                child: Column(
                  children: <Widget>[
                    Row(
                      mainAxisAlignment: MainAxisAlignment.spaceBetween,
                      children: <Widget>[
                        Text('Who owes you', style: AppTypography.headlineSm),
                        Text(
                          '₹6,400',
                          style: AppTypography.headlineMd.copyWith(
                            color: AppColors.primaryContainer,
                          ),
                        ),
                      ],
                    ),
                    const SizedBox(height: 14),
                    _buildOwesRow('Meena Devi', '2 days ago', '₹2,800'),
                    const SizedBox(height: 10),
                    _buildOwesRow('Ramesh', '5 days ago', '₹2,100'),
                    const SizedBox(height: 10),
                    _buildOwesRow('Sita Boutique', '1 week ago', '₹1,500'),
                  ],
                ),
              ),
              const SizedBox(height: 20),

              // Recent Entries Section
              Row(
                mainAxisAlignment: MainAxisAlignment.spaceBetween,
                children: <Widget>[
                  Text('Recent entries', style: AppTypography.headlineSm),
                  TextButton(
                    onPressed: () => context.push(AppRoutes.moneyHistory),
                    child: Text(
                      'See all',
                      style: AppTypography.labelMd.copyWith(
                        color: AppColors.primaryContainer,
                      ),
                    ),
                  ),
                ],
              ),
              const SizedBox(height: 10),
              _buildEntryTile(
                icon: Icons.south_west_rounded,
                bgColor: AppColors.badgeMintBg,
                iconColor: AppColors.badgeMintText,
                title: 'Blouse stitching — Meena',
                subtitle: 'Today, 4:30 PM · Voice',
                amount: '+₹1,200',
                amountColor: AppColors.primaryContainer,
              ),
              const SizedBox(height: 10),
              _buildEntryTile(
                icon: Icons.north_east_rounded,
                bgColor: AppColors.badgeAmberBg,
                iconColor: AppColors.badgeAmberText,
                title: 'Thread & fabric — Lakshmi Textiles',
                subtitle: 'Today, 1:15 PM · Photo',
                amount: '-₹850',
                amountColor: AppColors.textPrimary,
              ),
              const SizedBox(height: 10),
              _buildEntryTile(
                icon: Icons.south_west_rounded,
                bgColor: AppColors.badgeMintBg,
                iconColor: AppColors.badgeMintText,
                title: 'UPI payment received',
                subtitle: 'Yesterday · Auto',
                amount: '+₹2,400',
                amountColor: AppColors.primaryContainer,
              ),
              const SizedBox(height: 80),
            ],
          ),
        ],
      ),
    );
  }

  Widget _buildPeriodPill(String key, String label) {
    final isSelected = _selectedPeriod == key;
    return GestureDetector(
      onTap: () => setState(() => _selectedPeriod = key),
      child: AnimatedContainer(
        duration: const Duration(milliseconds: 150),
        padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 8),
        decoration: BoxDecoration(
          color: isSelected ? AppColors.primaryContainer : AppColors.surfaceCard,
          borderRadius: BorderRadius.circular(9999),
          border: isSelected ? null : Border.all(color: AppColors.borderCard),
        ),
        child: Text(
          label,
          style: AppTypography.labelLg.copyWith(
            color: isSelected ? Colors.white : AppColors.textSecondary,
          ),
        ),
      ),
    );
  }

  Widget _buildOwesRow(String name, String date, String amount) {
    final isReminded = _remindedUsers.contains(name);
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 12),
      decoration: BoxDecoration(
        color: AppColors.surfaceCard.withValues(alpha: 0.90),
        borderRadius: BorderRadius.circular(16),
      ),
      child: Row(
        mainAxisAlignment: MainAxisAlignment.spaceBetween,
        children: <Widget>[
          Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: <Widget>[
              Text(name, style: AppTypography.labelLg),
              Text(date, style: AppTypography.bodySm),
            ],
          ),
          Row(
            children: <Widget>[
              Text(amount, style: AppTypography.headlineSm),
              const SizedBox(width: 12),
              ElevatedButton(
                onPressed: isReminded
                    ? null
                    : () => setState(() => _remindedUsers.add(name)),
                style: ElevatedButton.styleFrom(
                  backgroundColor: isReminded
                      ? AppColors.badgeMintBg
                      : AppColors.mintSurface,
                  foregroundColor: isReminded
                      ? AppColors.badgeMintText
                      : AppColors.primaryContainer,
                  elevation: 0,
                  padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 6),
                  shape: const StadiumBorder(),
                  minimumSize: Size.zero,
                  tapTargetSize: MaterialTapTargetSize.shrinkWrap,
                ),
                child: Text(
                  isReminded ? 'Sent ✓' : 'Remind',
                  style: AppTypography.labelMd.copyWith(
                    color: isReminded
                        ? AppColors.badgeMintText
                        : AppColors.primaryContainer,
                  ),
                ),
              ),
            ],
          ),
        ],
      ),
    );
  }

  Widget _buildEntryTile({
    required IconData icon,
    required Color bgColor,
    required Color iconColor,
    required String title,
    required String subtitle,
    required String amount,
    required Color amountColor,
  }) {
    return Container(
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(
        color: AppColors.surfaceCard,
        borderRadius: BorderRadius.circular(16),
        border: Border.all(color: AppColors.borderCard),
        boxShadow: const <BoxShadow>[
          BoxShadow(
            color: Color(0x0C0F2A5C),
            blurRadius: 12,
            offset: Offset(0, 4),
          ),
        ],
      ),
      child: Row(
        children: <Widget>[
          Container(
            width: 40,
            height: 40,
            decoration: BoxDecoration(
              color: bgColor,
              shape: BoxShape.circle,
            ),
            child: Icon(icon, size: 20, color: iconColor),
          ),
          const SizedBox(width: 12),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: <Widget>[
                Text(
                  title,
                  style: AppTypography.labelLg,
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                ),
                Text(subtitle, style: AppTypography.bodySm),
              ],
            ),
          ),
          Text(
            amount,
            style: AppTypography.headlineSm.copyWith(color: amountColor),
          ),
        ],
      ),
    );
  }

  Widget _buildLiveMoneyTab(BuildContext context) {
    final activePeriod = ref.watch(biPeriodFilterProvider);
    final biAsync = ref.watch(biSummaryProvider);
    final lang = ref.watch(languageProvider).code;

    return NidharaScaffold(
      backgroundColor: AppColors.background,
      body: ListView(
        padding: const EdgeInsets.fromLTRB(20, 16, 20, 120),
        children: <Widget>[
          Row(
            mainAxisAlignment: MainAxisAlignment.spaceBetween,
            children: <Widget>[
              Text(
                'Money',
                style: AppTypography.headlineLg.copyWith(color: AppColors.textPrimary),
              ),
              TextButton.icon(
                onPressed: () => context.push(AppRoutes.moneyHistory),
                icon: const Icon(Icons.history_rounded, size: 18),
                label: const Text('History'),
              ),
            ],
          ),
          const SizedBox(height: 12),
          SingleChildScrollView(
            scrollDirection: Axis.horizontal,
            child: Row(
              children: <({String key, String label})>[
                (key: 'all_time', label: 'All Time'),
                (key: 'this_week', label: 'This Week'),
                (key: 'this_month', label: 'This Month'),
                (key: 'last_month', label: 'Last Month'),
                (key: 'this_fy', label: 'This FY'),
              ].map((p) {
                final selected = activePeriod == p.key;
                return Padding(
                  padding: const EdgeInsets.only(right: 8),
                  child: ChoiceChip(
                    label: Text(p.label),
                    selected: selected,
                    onSelected: (_) =>
                        ref.read(biPeriodFilterProvider.notifier).setPeriod(p.key),
                  ),
                );
              }).toList(),
            ),
          ),
          const SizedBox(height: 16),
          biAsync.when(
            loading: () => const Center(
              child: Padding(
                padding: EdgeInsets.all(32),
                child: CircularProgressIndicator(),
              ),
            ),
            error: (err, _) => LiveErrorRetryCard(
              message: err.toString(),
              onRetry: () => ref.invalidate(biSummaryProvider),
            ),
            data: (bi) {
              if (bi == null || !bi.hasAnyData) {
                return Container(
                  padding: const EdgeInsets.all(20),
                  decoration: BoxDecoration(
                    color: AppColors.surfaceCard,
                    borderRadius: BorderRadius.circular(20),
                    border: Border.all(color: AppColors.borderCard),
                  ),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: <Widget>[
                      Text('No transactions recorded for this period', style: AppTypography.titleMd),
                      const SizedBox(height: 6),
                      Text(
                        'Upload invoices, bank statements, or add entries via Voice Assistant.',
                        style: AppTypography.bodySm,
                      ),
                    ],
                  ),
                );
              }

              final totals = bi.totals;
              return Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: <Widget>[
                  Row(
                    mainAxisAlignment: MainAxisAlignment.spaceBetween,
                    children: <Widget>[
                      Text(
                        '${bi.supportingTransactionsCount} supporting entries',
                        style: AppTypography.bodySm,
                      ),
                      EvidenceTierBadge(
                        tier: bi.provenance.dominantTier,
                        languageCode: lang,
                        showTechnicalCode: true,
                      ),
                    ],
                  ),
                  const SizedBox(height: 12),
                  Container(
                    padding: const EdgeInsets.all(16),
                    decoration: BoxDecoration(
                      color: AppColors.surfaceCard,
                      borderRadius: BorderRadius.circular(20),
                      border: Border.all(color: AppColors.borderCard),
                    ),
                    child: Column(
                      children: <Widget>[
                        _liveMoneyRow('Total Revenue', formatInrOrDash(totals.revenueInr), AppColors.primary),
                        const Divider(height: 20),
                        _liveMoneyRow('Recorded Expenses', formatInrOrDash(totals.recordedExpensesInr), AppColors.textPrimary),
                        const Divider(height: 20),
                        _liveMoneyRow(
                          totals.verifiedProfitInr != null ? 'Verified Profit' : 'Estimated Profit',
                          formatInrOrDash(totals.verifiedProfitInr ?? totals.estimatedProfitInr),
                          AppColors.primary,
                        ),
                        const Divider(height: 20),
                        _liveMoneyRow('Net Cash Movement', formatInrOrDash(totals.netCashMovementInr), AppColors.textPrimary),
                      ],
                    ),
                  ),
                  const SizedBox(height: 12),
                  LiveMissingWarningsBanner(warnings: bi.missingDataWarnings),
                  if (bi.overdueCustomers.isNotEmpty) ...<Widget>[
                    const SizedBox(height: 20),
                    Text('Who Owes You (Receivables)', style: AppTypography.headlineSm),
                    const SizedBox(height: 8),
                    ...bi.overdueCustomers.map((c) {
                      final recId = (c['receivable_id'] ?? '').toString();
                      return Container(
                        margin: const EdgeInsets.only(bottom: 10),
                        padding: const EdgeInsets.all(14),
                        decoration: BoxDecoration(
                          color: AppColors.surfaceCard,
                          borderRadius: BorderRadius.circular(16),
                          border: Border.all(color: AppColors.borderCard),
                        ),
                        child: Row(
                          mainAxisAlignment: MainAxisAlignment.spaceBetween,
                          children: <Widget>[
                            Expanded(
                              child: Column(
                                crossAxisAlignment: CrossAxisAlignment.start,
                                children: <Widget>[
                                  Text((c['counterparty'] ?? 'Customer').toString(), style: AppTypography.titleMd),
                                  Text(
                                    '${formatInrOrDash((c['amount_inr'] as num?)?.toDouble())} · ${c['days_overdue'] ?? 0}d overdue',
                                    style: AppTypography.bodySm,
                                  ),
                                ],
                              ),
                            ),
                            OutlinedButton(
                              onPressed: recId.isEmpty
                                  ? null
                                  : () => ref.read(receivablesProvider.notifier).sendReminder(recId),
                              child: const Text('Remind'),
                            ),
                          ],
                        ),
                      );
                    }),
                  ],
                  if (bi.topCostCentres.isNotEmpty) ...<Widget>[
                    const SizedBox(height: 20),
                    Text('Top Expense Suppliers', style: AppTypography.headlineSm),
                    const SizedBox(height: 8),
                    ...bi.topCostCentres.map(
                      (cc) => ListTile(
                        contentPadding: EdgeInsets.zero,
                        title: Text((cc['cost_centre'] ?? 'Supplier').toString()),
                        trailing: Text(
                          formatInrOrDash((cc['amount_inr'] as num?)?.toDouble()),
                          style: AppTypography.titleMd,
                        ),
                      ),
                    ),
                  ],
                  if (bi.charts.monthlyComparison.isNotEmpty) ...<Widget>[
                    const SizedBox(height: 20),
                    Text('Monthly Performance', style: AppTypography.headlineSm),
                    const SizedBox(height: 8),
                    ...bi.charts.monthlyComparison.map(
                      (m) => ListTile(
                        contentPadding: EdgeInsets.zero,
                        title: Text((m['month'] ?? '').toString()),
                        subtitle: Text(
                          'In: ${formatInrOrDash((m['revenue_inr'] as num?)?.toDouble())} · Out: ${formatInrOrDash((m['expense_inr'] as num?)?.toDouble())}',
                        ),
                        trailing: Text(
                          formatInrOrDash((m['profit_inr'] as num?)?.toDouble()),
                          style: AppTypography.titleMd.copyWith(color: AppColors.primary),
                        ),
                      ),
                    ),
                  ],
                ],
              );
            },
          ),
        ],
      ),
    );
  }

  Widget _liveMoneyRow(String label, String value, Color color) {
    return Row(
      mainAxisAlignment: MainAxisAlignment.spaceBetween,
      children: <Widget>[
        Text(label, style: AppTypography.bodyMd),
        Text(value, style: AppTypography.titleMd.copyWith(color: color, fontWeight: FontWeight.w700)),
      ],
    );
  }
}
