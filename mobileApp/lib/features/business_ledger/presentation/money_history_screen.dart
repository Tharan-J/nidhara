import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../app/theme/app_colors.dart';
import '../../../app/theme/app_typography.dart';
import '../../../shared/models/evidence_models.dart';
import '../../../shared/providers/core_providers.dart';
import '../../../shared/providers/live_workflow_providers.dart';
import '../../../shared/widgets/live_state_widgets.dart';
import '../../../shared/widgets/nidhara_scaffold.dart';
import '../../../shared/widgets/status_badges.dart';

/// Screen 06 — Transaction History (Money In / Out)
/// Uncarded layout placing transactions directly on plain background with clean dividers and generous vertical spacing.
class MoneyHistoryScreen extends ConsumerStatefulWidget {
  const MoneyHistoryScreen({super.key});

  @override
  ConsumerState<MoneyHistoryScreen> createState() => _MoneyHistoryScreenState();
}

class _MoneyHistoryScreenState extends ConsumerState<MoneyHistoryScreen> {
  String _selectedType = 'credit'; // 'credit' or 'debit'
  String _selectedPeriod = 'week'; // 'today', 'week', 'month'

  final Map<String, Map<String, ({String label, String amount, String note})>>
      _summaryMap = {
    'credit': {
      'today': (
        label: 'Total Money In · Today',
        amount: '₹2,050',
        note: '2 credit entries · Voice & UPI',
      ),
      'week': (
        label: 'Total Money In · This Week',
        amount: '₹18,400',
        note: '14 credit entries · Voice, UPI & Photo',
      ),
      'month': (
        label: 'Total Money In · This Month',
        amount: '₹64,800',
        note: '48 credit entries · Voice, UPI & Photo',
      ),
    },
    'debit': {
      'today': (
        label: 'Total Money Out · Today',
        amount: '₹480',
        note: '1 debit entry · Photo',
      ),
      'week': (
        label: 'Total Money Out · This Week',
        amount: '₹6,250',
        note: '6 debit entries · Voice, UPI & Photo',
      ),
      'month': (
        label: 'Total Money Out · This Month',
        amount: '₹22,900',
        note: '19 debit entries · Voice, UPI & Photo',
      ),
    },
  };

  @override
  Widget build(BuildContext context) {
    final isMock = ref.watch(appModeProvider).isMock;
    if (!isMock) {
      return _buildLiveHistory(context);
    }
    final summary = _summaryMap[_selectedType]![_selectedPeriod]!;
    final isCredit = _selectedType == 'credit';

    return NidharaScaffold(
      backgroundColor: AppColors.background,
      body: Column(
        children: <Widget>[
          // Header Bar
          Container(
            height: 56,
            padding: const EdgeInsets.symmetric(horizontal: 12),
            child: Row(
              children: <Widget>[
                IconButton(
                  onPressed: () => Navigator.of(context).pop(),
                  icon: const Icon(
                    Icons.arrow_back_rounded,
                    color: AppColors.textPrimary,
                  ),
                ),
                Expanded(
                  child: Text(
                    'Transaction History',
                    style: AppTypography.headlineMd.copyWith(
                      color: AppColors.textPrimary,
                      fontSize: 18,
                    ),
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                  ),
                ),
                const SizedBox(width: 8),
                Material(
                  color: AppColors.primaryContainer,
                  borderRadius: BorderRadius.circular(9999),
                  child: InkWell(
                    onTap: () {},
                    borderRadius: BorderRadius.circular(9999),
                    child: Container(
                      padding: const EdgeInsets.symmetric(
                        horizontal: 14,
                        vertical: 8,
                      ),
                      child: Row(
                        mainAxisSize: MainAxisSize.min,
                        mainAxisAlignment: MainAxisAlignment.center,
                        crossAxisAlignment: CrossAxisAlignment.center,
                        children: const <Widget>[
                          Icon(
                            Icons.add_rounded,
                            size: 18,
                            color: Colors.white,
                          ),
                          SizedBox(width: 4),
                          Text(
                            'Add entry',
                            style: TextStyle(
                              fontFamily: 'Plus Jakarta Sans',
                              fontSize: 13,
                              fontWeight: FontWeight.w600,
                              color: Colors.white,
                            ),
                          ),
                        ],
                      ),
                    ),
                  ),
                ),
              ],
            ),
          ),

          // Scrollable Uncarded Content List
          Expanded(
            child: ListView(
              padding: const EdgeInsets.symmetric(horizontal: 20, vertical: 8),
              children: <Widget>[
                // Segmented Toggle
                Container(
                  padding: const EdgeInsets.all(6),
                  decoration: BoxDecoration(
                    color: AppColors.surfaceContainer,
                    borderRadius: BorderRadius.circular(9999),
                  ),
                  child: Row(
                    children: <Widget>[
                      Expanded(
                        child: GestureDetector(
                          onTap: () => setState(() => _selectedType = 'credit'),
                          child: AnimatedContainer(
                            duration: const Duration(milliseconds: 150),
                            padding: const EdgeInsets.symmetric(vertical: 12),
                            decoration: BoxDecoration(
                              color: isCredit
                                  ? AppColors.primaryContainer
                                  : Colors.transparent,
                              borderRadius: BorderRadius.circular(9999),
                            ),
                            child: Row(
                              mainAxisAlignment: MainAxisAlignment.center,
                              children: <Widget>[
                                Icon(
                                  Icons.north_west_rounded,
                                  size: 18,
                                  color: isCredit
                                      ? Colors.white
                                      : AppColors.textSecondary,
                                ),
                                const SizedBox(width: 6),
                                Text(
                                  'Money In (Credit)',
                                  style: AppTypography.labelLg.copyWith(
                                    color: isCredit
                                        ? Colors.white
                                        : AppColors.textSecondary,
                                  ),
                                ),
                              ],
                            ),
                          ),
                        ),
                      ),
                      Expanded(
                        child: GestureDetector(
                          onTap: () => setState(() => _selectedType = 'debit'),
                          child: AnimatedContainer(
                            duration: const Duration(milliseconds: 150),
                            padding: const EdgeInsets.symmetric(vertical: 12),
                            decoration: BoxDecoration(
                              color: !isCredit
                                  ? AppColors.primaryContainer
                                  : Colors.transparent,
                              borderRadius: BorderRadius.circular(9999),
                            ),
                            child: Row(
                              mainAxisAlignment: MainAxisAlignment.center,
                              children: <Widget>[
                                Icon(
                                  Icons.south_east_rounded,
                                  size: 18,
                                  color: !isCredit
                                      ? Colors.white
                                      : AppColors.textSecondary,
                                ),
                                const SizedBox(width: 6),
                                Text(
                                  'Money Out (Debit)',
                                  style: AppTypography.labelLg.copyWith(
                                    color: !isCredit
                                        ? Colors.white
                                        : AppColors.textSecondary,
                                  ),
                                ),
                              ],
                            ),
                          ),
                        ),
                      ),
                    ],
                  ),
                ),
                const SizedBox(height: 16),

                // Period Filter Chips
                SingleChildScrollView(
                  scrollDirection: Axis.horizontal,
                  child: Row(
                    children: <Widget>[
                      _buildChip('today', 'Today'),
                      const SizedBox(width: 8),
                      _buildChip('week', 'This Week'),
                      const SizedBox(width: 8),
                      _buildChip('month', 'This Month'),
                    ],
                  ),
                ),
                const SizedBox(height: 20),

                // Summary Banner (Uncarded, Clean Outline)
                Container(
                  padding: const EdgeInsets.all(16),
                  decoration: BoxDecoration(
                    color: AppColors.mintSurfaceSubtle,
                    borderRadius: BorderRadius.circular(16),
                    border: Border.all(color: AppColors.borderCard),
                  ),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: <Widget>[
                      Row(
                        mainAxisAlignment: MainAxisAlignment.spaceBetween,
                        children: <Widget>[
                          Expanded(
                            child: Text(
                              summary.label,
                              style: AppTypography.labelLg,
                              overflow: TextOverflow.ellipsis,
                            ),
                          ),
                          const SizedBox(width: 8),
                          Container(
                            padding: const EdgeInsets.symmetric(
                              horizontal: 10,
                              vertical: 4,
                            ),
                            decoration: BoxDecoration(
                              color: isCredit
                                  ? AppColors.badgeMintBg
                                  : AppColors.badgeAmberBg,
                              borderRadius: BorderRadius.circular(9999),
                            ),
                            child: Row(
                              mainAxisSize: MainAxisSize.min,
                              children: <Widget>[
                                Icon(
                                  isCredit
                                      ? Icons.north_west_rounded
                                      : Icons.south_east_rounded,
                                  size: 14,
                                  color: isCredit
                                      ? AppColors.badgeMintText
                                      : AppColors.badgeAmberText,
                                ),
                                const SizedBox(width: 4),
                                Text(
                                  isCredit ? 'Credit' : 'Debit',
                                  style: AppTypography.labelSm.copyWith(
                                    color: isCredit
                                        ? AppColors.badgeMintText
                                        : AppColors.badgeAmberText,
                                  ),
                                ),
                              ],
                            ),
                          ),
                        ],
                      ),
                      const SizedBox(height: 8),
                      Text(
                        summary.amount,
                        style: AppTypography.displayHeroMobile.copyWith(
                          color: isCredit
                              ? AppColors.primary
                              : AppColors.badgeAmberText,
                        ),
                      ),
                      const SizedBox(height: 6),
                      Text(summary.note, style: AppTypography.bodySm),
                    ],
                  ),
                ),
                const SizedBox(height: 24),
                const Divider(color: AppColors.borderCard, height: 1),
                const SizedBox(height: 20),

                // Group: Today
                _buildGroupHeader('TODAY'),
                const SizedBox(height: 12),
                _buildTransactionRow(
                  title: isCredit
                      ? 'Blouse stitching — Meena'
                      : 'Fabric purchase — Modern Mills',
                  time: 'Today, 4:30 PM',
                  tag: 'Voice',
                  tagIcon: Icons.mic_rounded,
                  amount: isCredit ? '+₹1,200' : '-₹480',
                  isCredit: isCredit,
                ),
                const Divider(color: AppColors.borderCard, height: 24),
                _buildTransactionRow(
                  title: isCredit
                      ? 'UPI payment received'
                      : 'Lining cloth — Textile Hub',
                  time: 'Today, 11:15 AM',
                  tag: 'Auto UPI',
                  tagIcon: Icons.qr_code_2_rounded,
                  amount: isCredit ? '+₹850' : '-₹320',
                  isCredit: isCredit,
                ),
                const SizedBox(height: 24),
                const Divider(color: AppColors.borderCard, height: 1),
                const SizedBox(height: 20),

                // Group: Yesterday
                _buildGroupHeader('YESTERDAY'),
                const SizedBox(height: 12),
                _buildTransactionRow(
                  title: isCredit
                      ? 'Bridal saree fall & pico — Priya'
                      : 'Sewing machine oil & needles',
                  time: 'Yesterday, 6:05 PM',
                  tag: 'Auto UPI',
                  tagIcon: Icons.qr_code_2_rounded,
                  amount: isCredit ? '+₹2,400' : '-₹180',
                  isCredit: isCredit,
                ),
                const Divider(color: AppColors.borderCard, height: 24),
                _buildTransactionRow(
                  title: isCredit
                      ? 'Kurta alteration — Ramesh'
                      : 'Zippers & buttons stock',
                  time: 'Yesterday, 2:40 PM',
                  tag: 'Voice',
                  tagIcon: Icons.mic_rounded,
                  amount: isCredit ? '+₹650' : '-₹450',
                  isCredit: isCredit,
                ),
                const SizedBox(height: 24),
                const Divider(color: AppColors.borderCard, height: 1),
                const SizedBox(height: 20),

                // Group: Earlier this week
                _buildGroupHeader('EARLIER THIS WEEK'),
                const SizedBox(height: 12),
                _buildTransactionRow(
                  title: isCredit
                      ? 'School uniform order — Anand'
                      : 'Bulk cotton rolls purchase',
                  time: 'Mon, 11:20 AM',
                  tag: 'Photo',
                  tagIcon: Icons.photo_camera_outlined,
                  amount: isCredit ? '+₹3,500' : '-₹2,800',
                  isCredit: isCredit,
                ),
                const Divider(color: AppColors.borderCard, height: 24),
                _buildTransactionRow(
                  title: isCredit
                      ? '3 Salwar suits — Sunita'
                      : 'Electricity bill — Shop',
                  time: 'Sun, 5:10 PM',
                  tag: 'Voice',
                  tagIcon: Icons.mic_rounded,
                  amount: isCredit ? '+₹2,100' : '-₹950',
                  isCredit: isCredit,
                ),
                const SizedBox(height: 80),
              ],
            ),
          ),
        ],
      ),
    );
  }

  Widget _buildChip(String period, String label) {
    final isSelected = _selectedPeriod == period;
    return GestureDetector(
      onTap: () => setState(() => _selectedPeriod = period),
      child: AnimatedContainer(
        duration: const Duration(milliseconds: 150),
        padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 8),
        decoration: BoxDecoration(
          color: isSelected ? AppColors.mintSurface : AppColors.surfaceCard,
          borderRadius: BorderRadius.circular(9999),
          border: Border.all(
            color: isSelected
                ? AppColors.primaryContainer.withValues(alpha: 0.3)
                : AppColors.borderCard,
          ),
        ),
        child: Text(
          label,
          style: AppTypography.labelLg.copyWith(
            color: isSelected
                ? AppColors.badgeMintText
                : AppColors.textSecondary,
          ),
        ),
      ),
    );
  }

  Widget _buildGroupHeader(String text) {
    return Text(
      text,
      style: AppTypography.labelSm.copyWith(
        color: AppColors.textSecondary,
        fontWeight: FontWeight.w700,
        letterSpacing: 0.8,
      ),
    );
  }

  Widget _buildTransactionRow({
    required String title,
    required String time,
    required String tag,
    required IconData tagIcon,
    required String amount,
    required bool isCredit,
  }) {
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 4),
      child: Row(
        children: <Widget>[
          Container(
            width: 44,
            height: 44,
            decoration: BoxDecoration(
              color: isCredit
                  ? AppColors.mintSurface
                  : AppColors.badgeAmberBg,
              shape: BoxShape.circle,
            ),
            child: Icon(
              isCredit
                  ? Icons.north_west_rounded
                  : Icons.south_east_rounded,
              size: 20,
              color: isCredit
                  ? AppColors.badgeMintText
                  : AppColors.badgeAmberText,
            ),
          ),
          const SizedBox(width: 14),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: <Widget>[
                Text(
                  title,
                  style: AppTypography.bodyMd.copyWith(
                    fontWeight: FontWeight.w600,
                  ),
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                ),
                const SizedBox(height: 2),
                Row(
                  children: <Widget>[
                    Flexible(
                      child: Text(
                        time,
                        style: AppTypography.bodySm,
                        maxLines: 1,
                        overflow: TextOverflow.ellipsis,
                      ),
                    ),
                    const SizedBox(width: 4),
                    const Text('·', style: TextStyle(color: AppColors.textSecondary)),
                    const SizedBox(width: 4),
                    Icon(
                      tagIcon,
                      size: 13,
                      color: isCredit
                          ? AppColors.badgeMintText
                          : AppColors.brandNavy,
                    ),
                    const SizedBox(width: 2),
                    Text(
                      tag,
                      style: AppTypography.bodySm.copyWith(
                        color: isCredit
                            ? AppColors.badgeMintText
                            : AppColors.brandNavy,
                        fontWeight: FontWeight.w600,
                      ),
                    ),
                  ],
                ),
              ],
            ),
          ),
          const SizedBox(width: 8),
          Text(
            amount,
            style: AppTypography.headlineSm.copyWith(
              color: isCredit
                  ? AppColors.badgeMintText
                  : AppColors.textPrimary,
            ),
          ),
        ],
      ),
    );
  }

  Widget _buildLiveHistory(BuildContext context) {
    final docsAsync = ref.watch(uploadedDocumentsProvider);
    final lang = ref.watch(languageProvider).code;

    return NidharaScaffold(
      backgroundColor: AppColors.background,
      body: Column(
        children: <Widget>[
          Container(
            height: 56,
            padding: const EdgeInsets.symmetric(horizontal: 12),
            child: Row(
              children: <Widget>[
                IconButton(
                  onPressed: () => Navigator.of(context).maybePop(),
                  icon: const Icon(Icons.arrow_back_rounded, color: AppColors.primary),
                ),
                Text('Transaction & Document History', style: AppTypography.headlineSm),
              ],
            ),
          ),
          Expanded(
            child: docsAsync.when(
              loading: () => const Center(child: CircularProgressIndicator()),
              error: (err, _) => Padding(
                padding: const EdgeInsets.all(20),
                child: LiveErrorRetryCard(
                  message: err.toString(),
                  onRetry: () => ref.invalidate(uploadedDocumentsProvider),
                ),
              ),
              data: (docs) {
                if (docs.isEmpty) {
                  return Center(
                    child: Padding(
                      padding: const EdgeInsets.all(24),
                      child: Text(
                        'No persisted documents or transactions yet.',
                        style: AppTypography.bodyMd,
                      ),
                    ),
                  );
                }
                return ListView.separated(
                  padding: const EdgeInsets.all(20),
                  itemCount: docs.length,
                  separatorBuilder: (_, __) => const Divider(height: 24),
                  itemBuilder: (context, idx) {
                    final doc = docs[idx];
                    final cat = doc.classification?.category ?? '';
                    final tier = cat == 'bank_statement'
                        ? EvidenceTier.t1
                        : doc.processingStatus == 'failed'
                        ? EvidenceTier.t3
                        : EvidenceTier.t2;
                    final txns = (doc.extractedData?['transactions'] is List)
                        ? (doc.extractedData!['transactions'] as List)
                              .whereType<Map<String, dynamic>>()
                              .toList()
                        : const <Map<String, dynamic>>[];
                    return Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: <Widget>[
                        Row(
                          mainAxisAlignment: MainAxisAlignment.spaceBetween,
                          children: <Widget>[
                            Expanded(
                              child: Text(doc.originalFilename, style: AppTypography.titleMd),
                            ),
                            EvidenceTierBadge(
                              tier: tier,
                              languageCode: lang,
                              showTechnicalCode: true,
                            ),
                          ],
                        ),
                        const SizedBox(height: 4),
                        Text(
                          '${doc.classification?.displayLabel ?? 'Unclassified'} · Status: ${doc.processingStatus}',
                          style: AppTypography.bodySm,
                        ),
                        if (txns.isNotEmpty)
                          ...txns.map(
                            (t) => Padding(
                              padding: const EdgeInsets.only(top: 6),
                              child: Row(
                                mainAxisAlignment: MainAxisAlignment.spaceBetween,
                                children: <Widget>[
                                  Expanded(
                                    child: Text(
                                      '${t['description'] ?? t['category'] ?? 'Entry'} (${t['normalized_date'] ?? t['date'] ?? '—'})',
                                      style: AppTypography.bodySm,
                                    ),
                                  ),
                                  Text(
                                    formatInrOrDash((t['normalized_amount'] as num?)?.toDouble()),
                                    style: AppTypography.titleMd,
                                  ),
                                ],
                              ),
                            ),
                          ),
                      ],
                    );
                  },
                );
              },
            ),
          ),
        ],
      ),
    );
  }
}
