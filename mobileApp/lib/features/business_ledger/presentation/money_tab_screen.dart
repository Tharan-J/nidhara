import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../../app/router/app_routes.dart';
import '../../../app/theme/app_colors.dart';
import '../../../app/theme/app_typography.dart';
import '../../../shared/widgets/nidhara_scaffold.dart';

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
}
