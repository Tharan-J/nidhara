import 'package:flutter/material.dart';

import '../../app/theme/app_radius.dart';
import '../../app/theme/app_spacing.dart';
import '../../app/theme/theme_extensions.dart';
import '../../l10n/app_localizations.dart';
import 'motion_widgets.dart';

/// Shared offline banner displayed non-intrusively whenever offline mode is active.
class OfflineBanner extends StatelessWidget {
  const OfflineBanner({super.key, this.onRetry});

  final VoidCallback? onRetry;

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context);
    final colors = context.nidharaColors;
    return Semantics(
      liveRegion: true,
      child: Container(
        width: double.infinity,
        padding: const EdgeInsets.symmetric(
          horizontal: AppSpacing.md,
          vertical: AppSpacing.xs,
        ),
        color: colors.inProgressBackground,
        child: Row(
          children: <Widget>[
            Icon(
              Icons.cloud_off_rounded,
              size: 18,
              color: colors.inProgressText,
            ),
            const SizedBox(width: AppSpacing.xs),
            Expanded(
              child: Text(
                l10n.offlineBannerText,
                style: Theme.of(context).textTheme.bodySmall?.copyWith(
                  color: colors.inProgressText,
                  fontWeight: FontWeight.w600,
                ),
              ),
            ),
            if (onRetry != null)
              TextButton(
                onPressed: onRetry,
                child: Text(
                  l10n.retryAction,
                  style: TextStyle(color: colors.inProgressText),
                ),
              ),
          ],
        ),
      ),
    );
  }
}

/// Tactile, warm-bordered white or mint card used consistently across NIDHARA.
class NidharaCard extends StatelessWidget {
  const NidharaCard({
    super.key,
    required this.child,
    this.padding = AppSpacing.cardInsets,
    this.backgroundColor,
    this.borderColor,
    this.gradient,
    this.onTap,
    this.borderRadius,
  });

  final Widget child;
  final EdgeInsetsGeometry padding;
  final Color? backgroundColor;
  final Color? borderColor;
  final Gradient? gradient;
  final VoidCallback? onTap;
  final BorderRadius? borderRadius;

  @override
  Widget build(BuildContext context) {
    final colors = context.nidharaColors;
    final radius = borderRadius ?? AppRadius.cardRadius;
    final decoration = BoxDecoration(
      color: gradient == null ? (backgroundColor ?? colors.whiteCard) : null,
      gradient: gradient,
      borderRadius: radius,
      border: Border.all(color: borderColor ?? colors.cardBorder),
      boxShadow: const <BoxShadow>[
        BoxShadow(
          color: Color(0x090B5D3B),
          blurRadius: 10,
          offset: Offset(0, 3),
        ),
      ],
    );

    final content = Padding(padding: padding, child: child);

    if (onTap == null) {
      return Container(decoration: decoration, child: content);
    }

    return TactilePressScale(
      child: Material(
        color: Colors.transparent,
        borderRadius: radius,
        child: InkWell(
          onTap: onTap,
          borderRadius: radius,
          child: Ink(decoration: decoration, child: content),
        ),
      ),
    );
  }
}

/// Primary pill CTA button enforcing 52dp minimum height and accessible semantics.
class NidharaPrimaryButton extends StatelessWidget {
  const NidharaPrimaryButton({
    super.key,
    required this.label,
    required this.onPressed,
    this.icon,
    this.isLoading = false,
    this.backgroundColor,
  });

  final String label;
  final VoidCallback? onPressed;
  final IconData? icon;
  final bool isLoading;
  final Color? backgroundColor;

  @override
  Widget build(BuildContext context) {
    return SizedBox(
      width: double.infinity,
      height: AppSpacing.primaryButtonHeight,
      child: ElevatedButton(
        onPressed: isLoading ? null : onPressed,
        style: backgroundColor == null
            ? null
            : ElevatedButton.styleFrom(backgroundColor: backgroundColor),
        child: isLoading
            ? const SizedBox(
                width: 22,
                height: 22,
                child: CircularProgressIndicator(
                  strokeWidth: 2.5,
                  color: Colors.white,
                ),
              )
            : Row(
                mainAxisAlignment: MainAxisAlignment.center,
                mainAxisSize: MainAxisSize.min,
                children: <Widget>[
                  if (icon != null) ...<Widget>[
                    Icon(icon, size: 20),
                    const SizedBox(width: AppSpacing.xs),
                  ],
                  Flexible(
                    child: Text(
                      label,
                      overflow: TextOverflow.ellipsis,
                      maxLines: 1,
                    ),
                  ),
                ],
              ),
      ),
    );
  }
}

/// Secondary pill button for accessible non-destructive alternatives.
class NidharaSecondaryButton extends StatelessWidget {
  const NidharaSecondaryButton({
    super.key,
    required this.label,
    required this.onPressed,
    this.icon,
  });

  final String label;
  final VoidCallback? onPressed;
  final IconData? icon;

  @override
  Widget build(BuildContext context) {
    return SizedBox(
      width: double.infinity,
      height: AppSpacing.primaryButtonHeight,
      child: OutlinedButton(
        onPressed: onPressed,
        child: Row(
          mainAxisAlignment: MainAxisAlignment.center,
          mainAxisSize: MainAxisSize.min,
          children: <Widget>[
            if (icon != null) ...<Widget>[
              Icon(icon, size: 20),
              const SizedBox(width: AppSpacing.xs),
            ],
            Flexible(
              child: Text(label, overflow: TextOverflow.ellipsis, maxLines: 1),
            ),
          ],
        ),
      ),
    );
  }
}

/// Accessible icon button guaranteeing a minimum 48x48dp touch target.
class AccessibleIconButton extends StatelessWidget {
  const AccessibleIconButton({
    super.key,
    required this.icon,
    required this.tooltip,
    required this.onPressed,
    this.color,
    this.backgroundColor,
  });

  final IconData icon;
  final String tooltip;
  final VoidCallback? onPressed;
  final Color? color;
  final Color? backgroundColor;

  @override
  Widget build(BuildContext context) {
    final colors = context.nidharaColors;
    return Semantics(
      button: true,
      label: tooltip,
      child: Tooltip(
        message: tooltip,
        child: InkWell(
          onTap: onPressed,
          customBorder: const CircleBorder(),
          child: Container(
            constraints: const BoxConstraints(
              minWidth: AppSpacing.minTouchTarget,
              minHeight: AppSpacing.minTouchTarget,
            ),
            decoration: backgroundColor == null
                ? null
                : BoxDecoration(
                    color: backgroundColor,
                    shape: BoxShape.circle,
                    border: Border.all(color: colors.cardBorder),
                  ),
            alignment: Alignment.center,
            child: Icon(icon, size: 22, color: color ?? colors.primaryText),
          ),
        ),
      ),
    );
  }
}
