import 'dart:async';

import 'package:flutter/material.dart';

import '../../app/theme/app_motion.dart';
import '../../core/utils/currency_formatter.dart';

/// Staggered fade + subtle upward slide entrance that plays once on mount
/// and never replays on parent widget rebuilds.
class StaggeredEntrance extends StatefulWidget {
  const StaggeredEntrance({
    super.key,
    required this.index,
    required this.child,
    this.duration = AppMotion.cardEntrance,
    this.staggerStep = AppMotion.staggerStep,
  });

  final int index;
  final Widget child;
  final Duration duration;
  final Duration staggerStep;

  @override
  State<StaggeredEntrance> createState() => _StaggeredEntranceState();
}

class _StaggeredEntranceState extends State<StaggeredEntrance>
    with SingleTickerProviderStateMixin {
  late final AnimationController _controller;
  late final Animation<double> _opacity;
  late final Animation<Offset> _slide;
  bool _hasStarted = false;
  Timer? _staggerTimer;

  @override
  void initState() {
    super.initState();
    _controller = AnimationController(vsync: this, duration: widget.duration);
    _opacity = CurvedAnimation(
      parent: _controller,
      curve: AppMotion.standardCurve,
    );
    _slide = Tween<Offset>(
      begin: const Offset(0, 0.04),
      end: Offset.zero,
    ).animate(_opacity);
  }

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    if (_hasStarted) return;
    _hasStarted = true;

    if (AppMotion.isReducedMotion(context)) {
      _controller.value = 1.0;
      return;
    }

    final delayMs = (widget.index * widget.staggerStep.inMilliseconds).clamp(
      0,
      480,
    );
    if (delayMs == 0) {
      _controller.forward();
    } else {
      _staggerTimer = Timer(Duration(milliseconds: delayMs), () {
        if (mounted) {
          _controller.forward();
        }
      });
    }
  }

  @override
  void dispose() {
    _staggerTimer?.cancel();
    _controller.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    if (AppMotion.isReducedMotion(context)) {
      return widget.child;
    }
    return AnimatedBuilder(
      animation: _opacity,
      builder: (context, child) {
        final t = _opacity.value;
        return Opacity(
          opacity: t.clamp(0.0, 1.0),
          child: Transform.translate(
            offset: Offset(-120.0 * (1.0 - t), 0),
            child: child,
          ),
        );
      },
      child: widget.child,
    );
  }
}

/// Global left-to-right sliding card entrance (620ms, 110ms stagger, easeOutCubic).
///
/// Plays once when the card is first mounted and never restarts on parent
/// rebuilds or scroll events. Honors reduced-motion accessibility settings.
class StaggeredSlideIn extends StatefulWidget {
  const StaggeredSlideIn({
    super.key,
    required this.index,
    required this.child,
    this.duration = const Duration(milliseconds: 650),
    this.staggerStep = const Duration(milliseconds: 120),
  });

  final int index;
  final Widget child;
  final Duration duration;
  final Duration staggerStep;

  @override
  State<StaggeredSlideIn> createState() => _StaggeredSlideInState();
}

class _StaggeredSlideInState extends State<StaggeredSlideIn>
    with SingleTickerProviderStateMixin {
  late final AnimationController _controller;
  late final Animation<double> _opacity;
  late final Animation<Offset> _slide;
  bool _hasStarted = false;
  Timer? _staggerTimer;

  @override
  void initState() {
    super.initState();
    _controller = AnimationController(vsync: this, duration: widget.duration);
    _opacity = CurvedAnimation(parent: _controller, curve: Curves.easeOutCubic);
    _slide = Tween<Offset>(
      begin: const Offset(-0.35, 0),
      end: Offset.zero,
    ).animate(_opacity);
  }

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    if (_hasStarted) return;
    _hasStarted = true;

    if (AppMotion.isReducedMotion(context)) {
      _controller.value = 1.0;
      return;
    }

    final delayMs = (widget.index * widget.staggerStep.inMilliseconds).clamp(
      0,
      770,
    );
    if (delayMs == 0) {
      _controller.forward();
    } else {
      _staggerTimer = Timer(Duration(milliseconds: delayMs), () {
        if (mounted) {
          _controller.forward();
        }
      });
    }
  }

  @override
  void dispose() {
    _staggerTimer?.cancel();
    _controller.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    if (AppMotion.isReducedMotion(context)) {
      return widget.child;
    }
    return AnimatedBuilder(
      animation: _opacity,
      builder: (context, child) {
        final t = _opacity.value;
        return Opacity(
          opacity: t.clamp(0.0, 1.0),
          child: Transform.translate(
            offset: Offset(-120.0 * (1.0 - t), 0),
            child: child,
          ),
        );
      },
      child: widget.child,
    );
  }
}

/// Tactile press scale feedback (1.0 -> 0.98) for buttons and interactive cards.
class TactilePressScale extends StatefulWidget {
  const TactilePressScale({
    super.key,
    required this.child,
    this.enabled = true,
    this.pressedScale = 0.98,
  });

  final Widget child;
  final bool enabled;
  final double pressedScale;

  @override
  State<TactilePressScale> createState() => _TactilePressScaleState();
}

class _TactilePressScaleState extends State<TactilePressScale> {
  bool _pressed = false;

  @override
  Widget build(BuildContext context) {
    if (!widget.enabled || AppMotion.isReducedMotion(context)) {
      return widget.child;
    }
    return Listener(
      onPointerDown: (_) => setState(() => _pressed = true),
      onPointerUp: (_) => setState(() => _pressed = false),
      onPointerCancel: (_) => setState(() => _pressed = false),
      child: AnimatedScale(
        scale: _pressed ? widget.pressedScale : 1.0,
        duration: AppMotion.buttonFeedback,
        curve: AppMotion.quickCurve,
        child: widget.child,
      ),
    );
  }
}

/// Smoothly interpolates Indian rupee amounts from previous value to new value.
class AnimatedInrCounter extends StatelessWidget {
  const AnimatedInrCounter({super.key, required this.amount, this.style});

  final double amount;
  final TextStyle? style;

  @override
  Widget build(BuildContext context) {
    final duration = AppMotion.resolveDuration(
      context,
      AppMotion.financialProgress,
    );
    if (duration == Duration.zero) {
      return Text(CurrencyFormatter.formatInr(amount), style: style);
    }
    return TweenAnimationBuilder<double>(
      tween: Tween<double>(end: amount),
      duration: duration,
      curve: AppMotion.standardCurve,
      builder: (context, value, _) {
        return Text(CurrencyFormatter.formatInr(value), style: style);
      },
    );
  }
}

/// Animated success checkmark shown after an operation completes.
class AnimatedSuccessCheck extends StatelessWidget {
  const AnimatedSuccessCheck({super.key, required this.color, this.size = 24});

  final Color color;
  final double size;

  @override
  Widget build(BuildContext context) {
    final duration = AppMotion.resolveDuration(
      context,
      AppMotion.successCheckmark,
    );
    if (duration == Duration.zero) {
      return Icon(Icons.check_circle_rounded, color: color, size: size);
    }
    return TweenAnimationBuilder<double>(
      tween: Tween<double>(begin: 0.4, end: 1.0),
      duration: duration,
      curve: AppMotion.celebrationCurve,
      builder: (context, value, child) {
        return Transform.scale(
          scale: value,
          child: Opacity(opacity: value.clamp(0.0, 1.0), child: child),
        );
      },
      child: Icon(Icons.check_circle_rounded, color: color, size: size),
    );
  }
}
