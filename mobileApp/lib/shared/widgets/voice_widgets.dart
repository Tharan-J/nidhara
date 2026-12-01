import 'dart:math' as math;

import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

import '../../app/theme/app_colors.dart';
import '../../app/theme/app_motion.dart';
import '../../app/theme/app_radius.dart';
import '../../app/theme/app_spacing.dart';
import '../../app/theme/theme_extensions.dart';

/// Concentric pulsing voice ripple around the microphone button.
class VoiceRipple extends StatefulWidget {
  const VoiceRipple({
    super.key,
    required this.isActive,
    required this.child,
    this.color = AppColors.forestGreen,
    this.size = 112,
  });

  final bool isActive;
  final Widget child;
  final Color color;
  final double size;

  @override
  State<VoiceRipple> createState() => _VoiceRippleState();
}

class _VoiceRippleState extends State<VoiceRipple>
    with SingleTickerProviderStateMixin {
  late final AnimationController _controller;

  @override
  void initState() {
    super.initState();
    _controller = AnimationController(
      vsync: this,
      duration: AppMotion.voicePulse,
    );
    if (widget.isActive) {
      _controller.repeat();
    }
  }

  @override
  void didUpdateWidget(covariant VoiceRipple oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (widget.isActive && !_controller.isAnimating) {
      _controller.repeat();
    } else if (!widget.isActive && _controller.isAnimating) {
      _controller.stop();
      _controller.value = 0;
    }
  }

  @override
  void dispose() {
    _controller.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final reducedMotion = AppMotion.isReducedMotion(context);
    return SizedBox(
      width: widget.size,
      height: widget.size,
      child: Stack(
        alignment: Alignment.center,
        children: <Widget>[
          if (widget.isActive && !reducedMotion)
            RepaintBoundary(
              child: AnimatedBuilder(
                animation: _controller,
                builder: (context, _) {
                  return CustomPaint(
                    size: Size.square(widget.size),
                    painter: _RipplePainter(
                      progress: _controller.value,
                      color: widget.color,
                    ),
                  );
                },
              ),
            ),
          widget.child,
        ],
      ),
    );
  }
}

class _RipplePainter extends CustomPainter {
  _RipplePainter({required this.progress, required this.color});

  final double progress;
  final Color color;

  @override
  void paint(Canvas canvas, Size size) {
    final center = Offset(size.width / 2, size.height / 2);
    final maxRadius = size.width / 2;
    for (int i = 0; i < 2; i++) {
      final t = (progress + i * 0.5) % 1.0;
      final radius = maxRadius * (0.48 + 0.52 * t);
      final opacity = (1.0 - t) * 0.28;
      final paint = Paint()
        ..color = color.withValues(alpha: opacity)
        ..style = PaintingStyle.fill;
      canvas.drawCircle(center, radius, paint);
    }
  }

  @override
  bool shouldRepaint(covariant _RipplePainter oldDelegate) =>
      oldDelegate.progress != progress || oldDelegate.color != color;
}

/// Real-time amplitude waveform rendered inside a RepaintBoundary.
class AudioWaveform extends StatelessWidget {
  const AudioWaveform({
    super.key,
    required this.amplitudes,
    this.isActive = false,
    this.color = AppColors.forestGreen,
    this.height = 44,
  });

  final List<double> amplitudes;
  final bool isActive;
  final Color color;
  final double height;

  @override
  Widget build(BuildContext context) {
    return RepaintBoundary(
      child: SizedBox(
        height: height,
        width: double.infinity,
        child: CustomPaint(
          painter: _WaveformPainter(
            amplitudes: amplitudes,
            isActive: isActive,
            color: color,
          ),
        ),
      ),
    );
  }
}

class _WaveformPainter extends CustomPainter {
  _WaveformPainter({
    required this.amplitudes,
    required this.isActive,
    required this.color,
  });

  final List<double> amplitudes;
  final bool isActive;
  final Color color;

  @override
  void paint(Canvas canvas, Size size) {
    final bars = amplitudes.isEmpty
        ? const <double>[0.2, 0.3, 0.25, 0.4, 0.3, 0.2, 0.35, 0.25]
        : amplitudes;
    final barCount = bars.length;
    final totalSpacing = size.width / barCount;
    final barWidth = math.max(3.5, totalSpacing * 0.48);
    final centerY = size.height / 2;

    final paint = Paint()
      ..color = isActive ? color : color.withValues(alpha: 0.32)
      ..strokeCap = StrokeCap.round
      ..style = PaintingStyle.fill;

    for (int i = 0; i < barCount; i++) {
      final amp = bars[i].clamp(0.12, 1.0);
      final barHeight = size.height * amp;
      final left = i * totalSpacing + (totalSpacing - barWidth) / 2;
      final rect = RRect.fromRectAndRadius(
        Rect.fromCenter(
          center: Offset(left + barWidth / 2, centerY),
          width: barWidth,
          height: barHeight,
        ),
        const Radius.circular(4),
      );
      canvas.drawRRect(rect, paint);
    }
  }

  @override
  bool shouldRepaint(covariant _WaveformPainter oldDelegate) =>
      oldDelegate.amplitudes != amplitudes ||
      oldDelegate.isActive != isActive ||
      oldDelegate.color != color;
}

/// Prominent, breathing Speak Now CTA card/button used on the Home Dashboard.
class VoiceActionButton extends StatefulWidget {
  const VoiceActionButton({
    super.key,
    required this.label,
    required this.subtitle,
    required this.onPressed,
  });

  final String label;
  final String subtitle;
  final VoidCallback onPressed;

  @override
  State<VoiceActionButton> createState() => _VoiceActionButtonState();
}

class _VoiceActionButtonState extends State<VoiceActionButton>
    with SingleTickerProviderStateMixin {
  late final AnimationController _breathController;

  @override
  void initState() {
    super.initState();
    _breathController = AnimationController(
      vsync: this,
      duration: const Duration(milliseconds: 2200),
    )..repeat(reverse: true);
  }

  @override
  void dispose() {
    _breathController.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final reducedMotion = AppMotion.isReducedMotion(context);
    final colors = context.nidharaColors;
    return Semantics(
      button: true,
      label: '${widget.label}. ${widget.subtitle}',
      child: Material(
        color: Colors.transparent,
        borderRadius: AppRadius.cardRadius,
        child: InkWell(
          onTap: () {
            HapticFeedback.mediumImpact();
            widget.onPressed();
          },
          borderRadius: AppRadius.cardRadius,
          child: Ink(
            decoration: BoxDecoration(
              gradient: AppColors.voiceCtaGradient,
              borderRadius: AppRadius.cardRadius,
              boxShadow: const <BoxShadow>[
                BoxShadow(
                  color: Color(0x280B5D3B),
                  blurRadius: 18,
                  offset: Offset(0, 8),
                ),
              ],
            ),
            padding: const EdgeInsets.symmetric(
              horizontal: AppSpacing.lg,
              vertical: AppSpacing.md,
            ),
            child: Row(
              children: <Widget>[
                AnimatedBuilder(
                  animation: _breathController,
                  builder: (context, child) {
                    final scale = reducedMotion
                        ? 1.0
                        : 1.0 + (_breathController.value * 0.08);
                    return Transform.scale(scale: scale, child: child);
                  },
                  child: Container(
                    width: 60,
                    height: 60,
                    decoration: BoxDecoration(
                      color: colors.sunriseOrange,
                      shape: BoxShape.circle,
                      border: Border.all(
                        color: Colors.white.withValues(alpha: 0.35),
                        width: 3,
                      ),
                    ),
                    child: const Icon(
                      Icons.mic_rounded,
                      size: 30,
                      color: AppColors.primaryText,
                    ),
                  ),
                ),
                const SizedBox(width: AppSpacing.md),
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: <Widget>[
                      Text(
                        widget.label,
                        style: Theme.of(context).textTheme.titleLarge
                            ?.copyWith(color: Colors.white),
                      ),
                      const SizedBox(height: 3),
                      Text(
                        widget.subtitle,
                        style: Theme.of(context).textTheme.bodySmall?.copyWith(
                          color: Colors.white.withValues(alpha: 0.90),
                        ),
                      ),
                    ],
                  ),
                ),
                const Icon(
                  Icons.arrow_forward_rounded,
                  color: Colors.white,
                  size: 24,
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}

/// Speaker replay icon button with clear accessible label.
class SpeakerReplayButton extends StatelessWidget {
  const SpeakerReplayButton({
    super.key,
    required this.onPressed,
    required this.tooltip,
    this.isPlaying = false,
  });

  final VoidCallback onPressed;
  final String tooltip;
  final bool isPlaying;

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
          borderRadius: AppRadius.pillRadius,
          child: Container(
            constraints: const BoxConstraints(
              minWidth: AppSpacing.minTouchTarget,
              minHeight: AppSpacing.minTouchTarget,
            ),
            padding: const EdgeInsets.symmetric(horizontal: 12),
            decoration: BoxDecoration(
              color: isPlaying
                  ? colors.forestGreen.withValues(alpha: 0.14)
                  : colors.whiteCard,
              borderRadius: AppRadius.pillRadius,
              border: Border.all(color: colors.cardBorder),
            ),
            child: Row(
              mainAxisSize: MainAxisSize.min,
              children: <Widget>[
                Icon(
                  isPlaying
                      ? Icons.volume_up_rounded
                      : Icons.volume_down_rounded,
                  size: 18,
                  color: colors.forestGreen,
                ),
                const SizedBox(width: 4),
                Text(
                  tooltip,
                  style: Theme.of(context).textTheme.labelMedium
                      ?.copyWith(color: colors.forestGreen),
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}

/// Left-aligned assistant message bubble with optional replay button.
class AssistantMessageBubble extends StatelessWidget {
  const AssistantMessageBubble({
    super.key,
    required this.text,
    required this.replayLabel,
    this.onReplay,
    this.isSpeaking = false,
    this.footer,
  });

  final String text;
  final String replayLabel;
  final VoidCallback? onReplay;
  final bool isSpeaking;
  final Widget? footer;

  @override
  Widget build(BuildContext context) {
    final colors = context.nidharaColors;
    return Align(
      alignment: Alignment.centerLeft,
      child: ConstrainedBox(
        constraints: const BoxConstraints(maxWidth: 320),
        child: Container(
          padding: const EdgeInsets.all(14),
          decoration: BoxDecoration(
            color: colors.assistantChatBubble,
            borderRadius: const BorderRadius.only(
              topLeft: Radius.circular(6),
              topRight: Radius.circular(20),
              bottomLeft: Radius.circular(20),
              bottomRight: Radius.circular(20),
            ),
            border: Border.all(color: colors.cardBorder),
          ),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: <Widget>[
              Text(text, style: Theme.of(context).textTheme.bodyMedium),
              if (footer != null) ...<Widget>[
                const SizedBox(height: AppSpacing.sm),
                footer!,
              ],
              if (onReplay != null) ...<Widget>[
                const SizedBox(height: AppSpacing.xs),
                SpeakerReplayButton(
                  onPressed: onReplay!,
                  tooltip: replayLabel,
                  isPlaying: isSpeaking,
                ),
              ],
            ],
          ),
        ),
      ),
    );
  }
}

/// Right-aligned user speech/text bubble.
class UserMessageBubble extends StatelessWidget {
  const UserMessageBubble({super.key, required this.text});

  final String text;

  @override
  Widget build(BuildContext context) {
    final colors = context.nidharaColors;
    return Align(
      alignment: Alignment.centerRight,
      child: ConstrainedBox(
        constraints: const BoxConstraints(maxWidth: 300),
        child: Container(
          padding: const EdgeInsets.all(14),
          decoration: BoxDecoration(
            color: colors.userChatBubble,
            borderRadius: const BorderRadius.only(
              topLeft: Radius.circular(20),
              topRight: Radius.circular(6),
              bottomLeft: Radius.circular(20),
              bottomRight: Radius.circular(20),
            ),
            border: Border.all(color: colors.cardBorder),
          ),
          child: Text(text, style: Theme.of(context).textTheme.bodyMedium),
        ),
      ),
    );
  }
}
