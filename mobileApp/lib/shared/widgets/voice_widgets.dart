import 'dart:math' as math;

import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

import '../../app/theme/app_colors.dart';
import '../../app/theme/app_motion.dart';
import '../../app/theme/app_radius.dart';
import '../../app/theme/app_spacing.dart';
import '../../app/theme/theme_extensions.dart';

/// Three-ring concentric pulsing voice ripple around the microphone button.
///
/// Expands from 1.0x to 2.05x over a 2400ms cycle (800ms phase shift per ring)
/// when active, and displays a subtle static halo when idle.
class VoiceRipple extends StatefulWidget {
  const VoiceRipple({
    super.key,
    required this.isActive,
    required this.child,
    this.color = AppColors.forestGreen,
    this.size = 144,
    this.micDiameter = 68,
  });

  final bool isActive;
  final Widget child;
  final Color color;
  final double size;
  final double micDiameter;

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
      duration: const Duration(milliseconds: 2400),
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
        clipBehavior: Clip.none,
        alignment: Alignment.center,
        children: <Widget>[
          RepaintBoundary(
            child: widget.isActive && !reducedMotion
                ? AnimatedBuilder(
                    animation: _controller,
                    builder: (context, _) {
                      return CustomPaint(
                        size: Size.square(widget.size),
                        painter: _RipplePainter(
                          progress: _controller.value,
                          isActive: true,
                          baseRadius: widget.micDiameter / 2,
                          primaryColor: widget.color,
                          secondaryColor: AppColors.leafGreen,
                        ),
                      );
                    },
                  )
                : CustomPaint(
                    size: Size.square(widget.size),
                    painter: _RipplePainter(
                      progress: 0,
                      isActive: false,
                      baseRadius: widget.micDiameter / 2,
                      primaryColor: widget.color,
                      secondaryColor: AppColors.leafGreen,
                    ),
                  ),
          ),
          widget.child,
        ],
      ),
    );
  }
}

class _RipplePainter extends CustomPainter {
  _RipplePainter({
    required this.progress,
    required this.isActive,
    required this.baseRadius,
    required this.primaryColor,
    required this.secondaryColor,
  });

  final double progress;
  final bool isActive;
  final double baseRadius;
  final Color primaryColor;
  final Color secondaryColor;

  @override
  void paint(Canvas canvas, Size size) {
    final center = Offset(size.width / 2, size.height / 2);

    if (!isActive) {
      final haloPaint = Paint()
        ..color = primaryColor.withValues(alpha: 0.14)
        ..style = PaintingStyle.fill;
      canvas.drawCircle(center, baseRadius * 1.18, haloPaint);
      return;
    }

    // 3 concentric rings, phase-shifted by 800ms (1/3 of 2400ms cycle)
    for (int i = 0; i < 3; i++) {
      final t = (progress + (i / 3.0)) % 1.0;
      final radius = baseRadius * (1.0 + 1.05 * t);
      final opacity = (1.0 - t) * 0.42;
      final ringColor = i.isEven ? primaryColor : secondaryColor;
      final paint = Paint()
        ..color = ringColor.withValues(alpha: opacity)
        ..style = PaintingStyle.fill;
      canvas.drawCircle(center, radius, paint);
    }
  }

  @override
  bool shouldRepaint(covariant _RipplePainter oldDelegate) =>
      oldDelegate.progress != progress ||
      oldDelegate.isActive != isActive ||
      oldDelegate.primaryColor != primaryColor;
}

/// Centered 31-bar vertical audio waveform rendered inside a RepaintBoundary.
///
/// Stationary when idle; smoothly animates individual bar heights when active
/// using Forest Green and Leaf Green.
class AudioWaveform extends StatefulWidget {
  const AudioWaveform({
    super.key,
    required this.amplitudes,
    this.isActive = false,
    this.color = AppColors.forestGreen,
    this.height = 48,
  });

  final List<double> amplitudes;
  final bool isActive;
  final Color color;
  final double height;

  @override
  State<AudioWaveform> createState() => _AudioWaveformState();
}

class _AudioWaveformState extends State<AudioWaveform>
    with SingleTickerProviderStateMixin {
  late final AnimationController _controller;

  @override
  void initState() {
    super.initState();
    _controller = AnimationController(
      vsync: this,
      duration: const Duration(milliseconds: 900),
    );
    if (widget.isActive) {
      _controller.repeat();
    }
  }

  @override
  void didUpdateWidget(covariant AudioWaveform oldWidget) {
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
    return Center(
      child: RepaintBoundary(
        child: SizedBox(
          width: 240,
          height: widget.height,
          child: AnimatedBuilder(
            animation: _controller,
            builder: (context, _) {
              return CustomPaint(
                painter: _WaveformPainter(
                  amplitudes: widget.amplitudes,
                  isActive: widget.isActive && !reducedMotion,
                  phase: _controller.value * 2 * math.pi,
                  primaryColor: widget.color,
                  secondaryColor: AppColors.leafGreen,
                ),
              );
            },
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
    required this.phase,
    required this.primaryColor,
    required this.secondaryColor,
  });

  final List<double> amplitudes;
  final bool isActive;
  final double phase;
  final Color primaryColor;
  final Color secondaryColor;

  static const int _barCount = 31;

  @override
  void paint(Canvas canvas, Size size) {
    final totalSpacing = size.width / _barCount;
    const barWidth = 3.5;
    final centerY = size.height / 2;

    for (int i = 0; i < _barCount; i++) {
      final baseAmp = amplitudes.isEmpty
          ? 0.22
          : amplitudes[i % amplitudes.length].clamp(0.14, 1.0);
      final wave = isActive
          ? (0.28 + 0.62 * (0.5 + 0.5 * math.sin(phase + i * 0.45))) * baseAmp
          : 0.18 + (i % 3) * 0.05;
      final barHeight = (size.height * wave.clamp(0.14, 1.0));
      final left = i * totalSpacing + (totalSpacing - barWidth) / 2;

      final paint = Paint()
        ..color = isActive
            ? (i.isEven ? primaryColor : secondaryColor)
            : primaryColor.withValues(alpha: 0.28)
        ..style = PaintingStyle.fill;

      final rect = RRect.fromRectAndRadius(
        Rect.fromCenter(
          center: Offset(left + barWidth / 2, centerY),
          width: barWidth,
          height: barHeight,
        ),
        const Radius.circular(3),
      );
      canvas.drawRRect(rect, paint);
    }
  }

  @override
  bool shouldRepaint(covariant _WaveformPainter oldDelegate) =>
      oldDelegate.amplitudes != amplitudes ||
      oldDelegate.isActive != isActive ||
      oldDelegate.phase != phase ||
      oldDelegate.primaryColor != primaryColor;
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

/// Frosted 7-bar animated waveform pill matching voice assistant/code.html.
class FrostedWaveformPill extends StatefulWidget {
  const FrostedWaveformPill({super.key, required this.isListening});

  final bool isListening;

  @override
  State<FrostedWaveformPill> createState() => _FrostedWaveformPillState();
}

class _FrostedWaveformPillState extends State<FrostedWaveformPill>
    with SingleTickerProviderStateMixin {
  late final AnimationController _animController;

  static const List<({double height, double width, Color color})> _bars = [
    (height: 20, width: 8, color: Color(0xFF8DD6AB)),
    (height: 44, width: 10, color: Color(0xFF006E1F)),
    (height: 80, width: 12, color: Color(0xFF0B5D3B)),
    (height: 56, width: 10, color: Color(0xFF004429)),
    (height: 64, width: 10, color: Color(0xFF006E1F)),
    (height: 36, width: 8, color: Color(0xFFFFB869)),
    (height: 20, width: 8, color: Color(0xFF8DD6AB)),
  ];

  @override
  void initState() {
    super.initState();
    _animController = AnimationController(
      vsync: this,
      duration: const Duration(milliseconds: 1400),
    )..repeat(reverse: true);
  }

  @override
  void dispose() {
    _animController.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 24, vertical: 20),
      decoration: BoxDecoration(
        color: Colors.white.withValues(alpha: 0.55),
        borderRadius: BorderRadius.circular(9999),
        border: Border.all(color: Colors.white.withValues(alpha: 0.9)),
        boxShadow: const <BoxShadow>[
          BoxShadow(
            color: Color(0x0A0F2A5C),
            blurRadius: 16,
            offset: Offset(0, 4),
          ),
        ],
      ),
      child: AnimatedBuilder(
        animation: _animController,
        builder: (context, _) {
          final t = _animController.value;
          return Row(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.center,
            children: List<Widget>.generate(_bars.length, (index) {
              final bar = _bars[index];
              final wave = widget.isListening
                  ? 0.5 + 0.5 * math.sin((t * 2 * math.pi) + (index * 0.7))
                  : 1.0;
              final scaledHeight = bar.height * (0.45 + 0.55 * wave);
              return Container(
                margin: const EdgeInsets.symmetric(horizontal: 4),
                width: bar.width,
                height: scaledHeight,
                decoration: BoxDecoration(
                  color: bar.color,
                  borderRadius: BorderRadius.circular(9999),
                ),
              );
            }),
          );
        },
      ),
    );
  }
}

