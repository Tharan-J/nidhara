import 'dart:math' as math;

import 'package:flutter/material.dart';

import '../../app/theme/app_motion.dart';
import '../../app/theme/app_radius.dart';
import '../../app/theme/app_spacing.dart';
import '../../app/theme/theme_extensions.dart';
import '../../core/utils/currency_formatter.dart';
import '../models/evidence_models.dart';
import 'motion_widgets.dart';
import 'nidhara_common_widgets.dart';
import 'status_badges.dart';

/// Animated circular progress ring representing completed readiness steps.
class ProgressRing extends StatelessWidget {
  const ProgressRing({
    super.key,
    required this.progress,
    required this.centerText,
    this.size = 76,
    this.strokeWidth = 8,
  });

  final double progress;
  final String centerText;
  final double size;
  final double strokeWidth;

  @override
  Widget build(BuildContext context) {
    final colors = context.nidharaColors;
    final clamped = progress.clamp(0.0, 1.0);
    return TweenAnimationBuilder<double>(
      tween: Tween<double>(begin: 0, end: clamped),
      duration: AppMotion.resolveDuration(context, AppMotion.financialProgress),
      curve: AppMotion.standardCurve,
      builder: (context, value, _) {
        return SizedBox(
          width: size,
          height: size,
          child: CustomPaint(
            painter: _RingPainter(
              progress: value,
              trackColor: colors.mintSurface,
              progressColor: colors.forestGreen,
              strokeWidth: strokeWidth,
            ),
            child: Center(
              child: Text(
                centerText,
                style: Theme.of(context).textTheme.titleMedium?.copyWith(
                  color: colors.forestGreen,
                  fontWeight: FontWeight.w800,
                ),
              ),
            ),
          ),
        );
      },
    );
  }
}

class _RingPainter extends CustomPainter {
  _RingPainter({
    required this.progress,
    required this.trackColor,
    required this.progressColor,
    required this.strokeWidth,
  });

  final double progress;
  final Color trackColor;
  final Color progressColor;
  final double strokeWidth;

  @override
  void paint(Canvas canvas, Size size) {
    final center = Offset(size.width / 2, size.height / 2);
    final radius = (size.width - strokeWidth) / 2;
    final trackPaint = Paint()
      ..color = trackColor
      ..strokeWidth = strokeWidth
      ..style = PaintingStyle.stroke
      ..strokeCap = StrokeCap.round;

    final progressPaint = Paint()
      ..color = progressColor
      ..strokeWidth = strokeWidth
      ..style = PaintingStyle.stroke
      ..strokeCap = StrokeCap.round;

    canvas.drawCircle(center, radius, trackPaint);
    canvas.drawArc(
      Rect.fromCircle(center: center, radius: radius),
      -math.pi / 2,
      2 * math.pi * progress,
      false,
      progressPaint,
    );
  }

  @override
  bool shouldRepaint(covariant _RingPainter oldDelegate) =>
      oldDelegate.progress != progress;
}

/// Displays a clearly categorized financial amount (declared vs evidence-supported).
class FinancialAmountCard extends StatelessWidget {
  const FinancialAmountCard({
    super.key,
    required this.title,
    required this.amount,
    required this.subtitle,
    required this.tone,
    this.badgeText,
    this.onTap,
  });

  final String title;
  final double amount;
  final String subtitle;
  final StatusTone tone;
  final String? badgeText;
  final VoidCallback? onTap;

  @override
  Widget build(BuildContext context) {
    final colors = context.nidharaColors;
    final Color amountColor = switch (tone) {
      StatusTone.completed => colors.forestGreen,
      StatusTone.attention => colors.destructiveRed,
      StatusTone.inProgress => colors.inProgressText,
      _ => colors.brandNavy,
    };

    return NidharaCard(
      onTap: onTap,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: <Widget>[
          Row(
            children: <Widget>[
              Expanded(
                child: Text(
                  title,
                  style: Theme.of(context).textTheme.bodySmall?.copyWith(
                    fontWeight: FontWeight.w600,
                    color: colors.secondaryText,
                  ),
                ),
              ),
              if (badgeText != null) StatusChip(label: badgeText!, tone: tone),
            ],
          ),
          const SizedBox(height: AppSpacing.xs),
          Text(
            CurrencyFormatter.formatInr(amount),
            style: Theme.of(context).textTheme.headlineMedium
                ?.copyWith(color: amountColor, fontWeight: FontWeight.w800),
          ),
          const SizedBox(height: AppSpacing.xxs),
          Text(subtitle, style: Theme.of(context).textTheme.bodySmall),
        ],
      ),
    );
  }
}

/// Source citation tile linking an official scheme or financial figure to its origin.
class SourceCitationCard extends StatelessWidget {
  const SourceCitationCard({
    super.key,
    required this.title,
    required this.sourceName,
    required this.detail,
    this.tier,
    this.languageCode = 'en',
    this.onOpenSource,
  });

  final String title;
  final String sourceName;
  final String detail;
  final EvidenceTier? tier;
  final String languageCode;
  final VoidCallback? onOpenSource;

  @override
  Widget build(BuildContext context) {
    final colors = context.nidharaColors;
    return NidharaCard(
      backgroundColor: colors.subtleMintSurface,
      padding: const EdgeInsets.all(14),
      onTap: onOpenSource,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: <Widget>[
          Row(
            children: <Widget>[
              Icon(Icons.source_rounded, size: 18, color: colors.forestGreen),
              const SizedBox(width: AppSpacing.xs),
              Expanded(
                child: Text(
                  title,
                  style: Theme.of(context).textTheme.titleMedium,
                ),
              ),
              if (onOpenSource != null)
                Icon(
                  Icons.open_in_new_rounded,
                  size: 18,
                  color: colors.forestGreen,
                ),
            ],
          ),
          const SizedBox(height: 6),
          Text(detail, style: Theme.of(context).textTheme.bodySmall),
          const SizedBox(height: 8),
          Wrap(
            spacing: 8,
            runSpacing: 6,
            children: <Widget>[
              StatusChip(
                label: sourceName,
                tone: StatusTone.info,
                icon: Icons.verified_user_outlined,
              ),
              if (tier != null)
                EvidenceTierBadge(tier: tier!, languageCode: languageCode),
            ],
          ),
        ],
      ),
    );
  }
}

/// Collapsible 4-agent activity transparency panel.
class AgentTimelineCard extends StatefulWidget {
  const AgentTimelineCard({
    super.key,
    required this.events,
    required this.title,
    required this.simulatedLabel,
    required this.languageCode,
    this.isDemoMode = false,
  });

  final List<AgentActivityEvent> events;
  final String title;
  final String simulatedLabel;
  final String languageCode;
  final bool isDemoMode;

  @override
  State<AgentTimelineCard> createState() => _AgentTimelineCardState();
}

class _AgentTimelineCardState extends State<AgentTimelineCard> {
  bool _expanded = false;
  bool _showTechnicalNames = false;

  @override
  Widget build(BuildContext context) {
    final colors = context.nidharaColors;
    return NidharaCard(
      backgroundColor: colors.subtleMintSurface,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: <Widget>[
          InkWell(
            onTap: () => setState(() => _expanded = !_expanded),
            borderRadius: AppRadius.chipRadius,
            child: Padding(
              padding: const EdgeInsets.symmetric(vertical: 4),
              child: Row(
                children: <Widget>[
                  Icon(Icons.hub_outlined, color: colors.forestGreen, size: 22),
                  const SizedBox(width: AppSpacing.xs),
                  Expanded(
                    child: Text(
                      widget.title,
                      style: Theme.of(context).textTheme.titleMedium,
                    ),
                  ),
                  if (widget.isDemoMode)
                    StatusChip(
                      label: widget.simulatedLabel,
                      tone: StatusTone.inProgress,
                      icon: Icons.science_outlined,
                    ),
                  const SizedBox(width: 4),
                  Icon(
                    _expanded
                        ? Icons.keyboard_arrow_up_rounded
                        : Icons.keyboard_arrow_down_rounded,
                    color: colors.primaryText,
                  ),
                ],
              ),
            ),
          ),
          AnimatedCrossFade(
            firstChild: const SizedBox.shrink(),
            secondChild: Padding(
              padding: const EdgeInsets.only(top: AppSpacing.sm),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: <Widget>[
                  Align(
                    alignment: Alignment.centerRight,
                    child: TextButton.icon(
                      onPressed: () => setState(
                        () => _showTechnicalNames = !_showTechnicalNames,
                      ),
                      icon: const Icon(Icons.tune_rounded, size: 16),
                      label: Text(
                        _showTechnicalNames
                            ? 'Hide technical details'
                            : 'Show agent details',
                      ),
                    ),
                  ),
                  ...widget.events.map((event) {
                    final StatusTone tone = switch (event.status) {
                      AgentActivityStatus.completed => StatusTone.completed,
                      AgentActivityStatus.active => StatusTone.info,
                      AgentActivityStatus.attentionNeeded =>
                        StatusTone.inProgress,
                      AgentActivityStatus.pending => StatusTone.neutral,
                    };
                    return Padding(
                      padding: const EdgeInsets.only(bottom: AppSpacing.sm),
                      child: Container(
                        padding: const EdgeInsets.all(12),
                        decoration: BoxDecoration(
                          color: colors.whiteCard,
                          borderRadius: AppRadius.chipRadius,
                          border: Border.all(color: colors.cardBorder),
                        ),
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: <Widget>[
                            Row(
                              children: <Widget>[
                                Expanded(
                                  child: Text(
                                    _showTechnicalNames
                                        ? '${event.agent.technicalName} • ${event.agent.simpleTitle(widget.languageCode)}'
                                        : event.agent.simpleTitle(
                                            widget.languageCode,
                                          ),
                                    style: Theme.of(context)
                                        .textTheme
                                        .titleMedium
                                        ?.copyWith(fontSize: 15),
                                  ),
                                ),
                                StatusChip(
                                  label: event.timestampLabel,
                                  tone: tone,
                                ),
                              ],
                            ),
                            const SizedBox(height: 6),
                            Text(
                              event.summaryForLanguage(widget.languageCode),
                              style: Theme.of(context).textTheme.bodySmall,
                            ),
                            if (_showTechnicalNames) ...<Widget>[
                              const SizedBox(height: 6),
                              Text(
                                event.technicalDetail,
                                style: Theme.of(context).textTheme.bodySmall
                                    ?.copyWith(
                                      color: colors.brandNavy,
                                      fontSize: 12.5,
                                    ),
                              ),
                            ],
                          ],
                        ),
                      ),
                    );
                  }),
                ],
              ),
            ),
            crossFadeState: _expanded
                ? CrossFadeState.showSecond
                : CrossFadeState.showFirst,
            duration: AppMotion.resolveDuration(
              context,
              AppMotion.smallTransition,
            ),
          ),
        ],
      ),
    );
  }
}

/// Confirmation bottom sheet requiring explicit entrepreneur confirmation.
class ConfirmationSheet extends StatelessWidget {
  const ConfirmationSheet({
    super.key,
    required this.title,
    required this.description,
    required this.details,
    required this.confirmLabel,
    required this.cancelLabel,
    required this.onConfirm,
    required this.onCancel,
    this.isDestructive = false,
  });

  final String title;
  final String description;
  final Map<String, String> details;
  final String confirmLabel;
  final String cancelLabel;
  final VoidCallback onConfirm;
  final VoidCallback onCancel;
  final bool isDestructive;

  @override
  Widget build(BuildContext context) {
    final colors = context.nidharaColors;
    return SafeArea(
      child: Padding(
        padding: const EdgeInsets.fromLTRB(20, 12, 20, 20),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.start,
          children: <Widget>[
            Center(
              child: Container(
                width: 44,
                height: 4,
                decoration: BoxDecoration(
                  color: colors.cardBorder,
                  borderRadius: AppRadius.pillRadius,
                ),
              ),
            ),
            const SizedBox(height: AppSpacing.md),
            Text(title, style: Theme.of(context).textTheme.titleLarge),
            const SizedBox(height: AppSpacing.xs),
            Text(description, style: Theme.of(context).textTheme.bodyMedium),
            const SizedBox(height: AppSpacing.md),
            NidharaCard(
              backgroundColor: colors.subtleMintSurface,
              child: Column(
                children: details.entries
                    .map(
                      (e) => Padding(
                        padding: const EdgeInsets.symmetric(vertical: 6),
                        child: Row(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: <Widget>[
                            Expanded(
                              flex: 2,
                              child: Text(
                                e.key,
                                style: Theme.of(context).textTheme.bodySmall,
                              ),
                            ),
                            Expanded(
                              flex: 3,
                              child: Text(
                                e.value,
                                textAlign: TextAlign.right,
                                style: Theme.of(context).textTheme.bodyMedium
                                    ?.copyWith(fontWeight: FontWeight.w700),
                              ),
                            ),
                          ],
                        ),
                      ),
                    )
                    .toList(),
              ),
            ),
            const SizedBox(height: AppSpacing.lg),
            NidharaPrimaryButton(
              label: confirmLabel,
              onPressed: onConfirm,
              backgroundColor: isDestructive ? colors.destructiveRed : null,
            ),
            const SizedBox(height: AppSpacing.sm),
            NidharaSecondaryButton(label: cancelLabel, onPressed: onCancel),
          ],
        ),
      ),
    );
  }
}

class EmptyState extends StatelessWidget {
  const EmptyState({
    super.key,
    required this.icon,
    required this.title,
    required this.message,
    this.actionLabel,
    this.onAction,
  });

  final IconData icon;
  final String title;
  final String message;
  final String? actionLabel;
  final VoidCallback? onAction;

  @override
  Widget build(BuildContext context) {
    final colors = context.nidharaColors;
    return NidharaCard(
      child: Column(
        children: <Widget>[
          Icon(icon, size: 48, color: colors.forestGreen),
          const SizedBox(height: AppSpacing.sm),
          Text(
            title,
            style: Theme.of(context).textTheme.titleMedium,
            textAlign: TextAlign.center,
          ),
          const SizedBox(height: AppSpacing.xs),
          Text(
            message,
            style: Theme.of(context).textTheme.bodySmall,
            textAlign: TextAlign.center,
          ),
          if (actionLabel != null && onAction != null) ...<Widget>[
            const SizedBox(height: AppSpacing.md),
            NidharaPrimaryButton(label: actionLabel!, onPressed: onAction),
          ],
        ],
      ),
    );
  }
}

class ErrorState extends StatelessWidget {
  const ErrorState({
    super.key,
    required this.message,
    required this.retryLabel,
    required this.onRetry,
  });

  final String message;
  final String retryLabel;
  final VoidCallback onRetry;

  @override
  Widget build(BuildContext context) {
    final colors = context.nidharaColors;
    return NidharaCard(
      backgroundColor: colors.destructiveSurface,
      borderColor: colors.destructiveRed.withValues(alpha: 0.35),
      child: Column(
        children: <Widget>[
          Icon(
            Icons.error_outline_rounded,
            size: 40,
            color: colors.destructiveRed,
          ),
          const SizedBox(height: AppSpacing.xs),
          Text(
            message,
            style: Theme.of(context).textTheme.bodyMedium,
            textAlign: TextAlign.center,
          ),
          const SizedBox(height: AppSpacing.md),
          NidharaPrimaryButton(
            label: retryLabel,
            onPressed: onRetry,
            icon: Icons.refresh_rounded,
          ),
        ],
      ),
    );
  }
}

class LoadingSkeleton extends StatelessWidget {
  const LoadingSkeleton({super.key, this.height = 84});

  final double height;

  @override
  Widget build(BuildContext context) {
    final colors = context.nidharaColors;
    return Container(
      height: height,
      width: double.infinity,
      decoration: BoxDecoration(
        color: colors.subtleMintSurface,
        borderRadius: AppRadius.cardRadius,
        border: Border.all(color: colors.cardBorder),
      ),
    );
  }
}
