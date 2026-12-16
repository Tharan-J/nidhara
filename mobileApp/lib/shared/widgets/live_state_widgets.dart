import 'package:flutter/material.dart';
import 'package:intl/intl.dart';

import '../../app/theme/app_colors.dart';
import '../../app/theme/app_typography.dart';

final NumberFormat _inrFormat = NumberFormat('#,##,##0', 'en_IN');

/// Formats an optional INR amount; null always renders as '—' (never '₹0').
String formatInrOrDash(double? amount) {
  if (amount == null) return '—';
  final neg = amount < 0;
  final formatted = _inrFormat.format(amount.abs().round());
  return neg ? '-₹$formatted' : '₹$formatted';
}

class LiveErrorRetryCard extends StatelessWidget {
  const LiveErrorRetryCard({
    super.key,
    required this.message,
    required this.onRetry,
  });

  final String message;
  final VoidCallback onRetry;

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(
        color: AppColors.surfaceCard,
        borderRadius: BorderRadius.circular(16),
        border: Border.all(color: AppColors.destructiveRed.withValues(alpha: 0.35)),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: <Widget>[
          Row(
            children: <Widget>[
              const Icon(Icons.error_outline_rounded, color: AppColors.destructiveRed, size: 20),
              const SizedBox(width: 8),
              Expanded(
                child: Text(
                  'Could not load live data',
                  style: AppTypography.bodyLg.copyWith(
                    fontWeight: FontWeight.w600,
                    color: AppColors.destructiveRed,
                  ),
                ),
              ),
            ],
          ),
          const SizedBox(height: 6),
          Text(message, style: AppTypography.bodySm),
          const SizedBox(height: 12),
          OutlinedButton.icon(
            onPressed: onRetry,
            icon: const Icon(Icons.refresh_rounded, size: 18),
            label: const Text('Retry'),
          ),
        ],
      ),
    );
  }
}

class LiveMissingWarningsBanner extends StatelessWidget {
  const LiveMissingWarningsBanner({super.key, required this.warnings});

  final List<String> warnings;

  @override
  Widget build(BuildContext context) {
    if (warnings.isEmpty) return const SizedBox.shrink();
    return Container(
      padding: const EdgeInsets.all(14),
      decoration: BoxDecoration(
        color: AppColors.badgeAmberBg,
        borderRadius: BorderRadius.circular(14),
        border: Border.all(color: AppColors.badgeAmberText.withValues(alpha: 0.25)),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: warnings
            .map(
              (w) => Padding(
                padding: const EdgeInsets.only(bottom: 4),
                child: Row(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: <Widget>[
                    const Icon(
                      Icons.info_outline_rounded,
                      size: 16,
                      color: AppColors.badgeAmberText,
                    ),
                    const SizedBox(width: 8),
                    Expanded(
                      child: Text(
                        w,
                        style: AppTypography.bodySm.copyWith(
                          color: AppColors.badgeAmberText,
                        ),
                      ),
                    ),
                  ],
                ),
              ),
            )
            .toList(),
      ),
    );
  }
}
