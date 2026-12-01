import 'package:flutter/material.dart';

import '../../app/theme/app_radius.dart';
import '../../app/theme/app_spacing.dart';
import '../../app/theme/theme_extensions.dart';
import '../models/evidence_models.dart';

enum StatusTone { completed, inProgress, attention, neutral, info }

/// Accessible status chip combining color, icon, and text label.
class StatusChip extends StatelessWidget {
  const StatusChip({
    super.key,
    required this.label,
    required this.tone,
    this.icon,
  });

  final String label;
  final StatusTone tone;
  final IconData? icon;

  @override
  Widget build(BuildContext context) {
    final colors = context.nidharaColors;
    final (Color bg, Color fg, IconData fallbackIcon) = switch (tone) {
      StatusTone.completed => (
        colors.completedBackground,
        colors.forestGreen,
        Icons.check_circle_rounded,
      ),
      StatusTone.inProgress => (
        colors.inProgressBackground,
        colors.inProgressText,
        Icons.schedule_rounded,
      ),
      StatusTone.attention => (
        colors.destructiveSurface,
        colors.destructiveRed,
        Icons.error_outline_rounded,
      ),
      StatusTone.info => (
        colors.infoSurface,
        colors.infoText,
        Icons.info_outline_rounded,
      ),
      StatusTone.neutral => (
        const Color(0xFFF1EFE9),
        colors.secondaryText,
        Icons.circle_outlined,
      ),
    };

    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 6),
      decoration: BoxDecoration(color: bg, borderRadius: AppRadius.pillRadius),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: <Widget>[
          Icon(icon ?? fallbackIcon, size: 15, color: fg),
          const SizedBox(width: 5),
          Flexible(
            child: Text(
              label,
              style: Theme.of(context).textTheme.labelMedium
                  ?.copyWith(color: fg, fontWeight: FontWeight.w700),
              overflow: TextOverflow.ellipsis,
            ),
          ),
        ],
      ),
    );
  }
}

/// Displays T1–T4 evidence level alongside plain-language meaning.
class EvidenceTierBadge extends StatelessWidget {
  const EvidenceTierBadge({
    super.key,
    required this.tier,
    required this.languageCode,
    this.showTechnicalCode = false,
  });

  final EvidenceTier tier;
  final String languageCode;
  final bool showTechnicalCode;

  @override
  Widget build(BuildContext context) {
    final StatusTone tone = switch (tier) {
      EvidenceTier.t1 => StatusTone.completed,
      EvidenceTier.t2 => StatusTone.info,
      EvidenceTier.t3 => StatusTone.inProgress,
      EvidenceTier.t4 => StatusTone.neutral,
    };

    final label = showTechnicalCode
        ? '${tier.code} • ${tier.labelForLanguage(languageCode)}'
        : tier.labelForLanguage(languageCode);

    return StatusChip(
      label: label,
      tone: tone,
      icon: tier == EvidenceTier.t1 || tier == EvidenceTier.t2
          ? Icons.verified_outlined
          : tier == EvidenceTier.t3
          ? Icons.fact_check_outlined
          : Icons.edit_note_rounded,
    );
  }
}

/// Clearly distinguishes synthetic demo data from live backend state.
class DemoModePill extends StatelessWidget {
  const DemoModePill({super.key, required this.label});

  final String label;

  @override
  Widget build(BuildContext context) {
    final colors = context.nidharaColors;
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 5),
      decoration: BoxDecoration(
        color: colors.inProgressBackground,
        borderRadius: AppRadius.pillRadius,
        border: Border.all(color: colors.sunriseOrange.withValues(alpha: 0.4)),
      ),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: <Widget>[
          Icon(Icons.science_outlined, size: 14, color: colors.inProgressText),
          const SizedBox(width: AppSpacing.xxs),
          Text(
            label,
            style: Theme.of(context).textTheme.labelMedium
                ?.copyWith(color: colors.inProgressText, fontSize: 12),
          ),
        ],
      ),
    );
  }
}
