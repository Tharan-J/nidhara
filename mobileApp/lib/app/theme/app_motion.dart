import 'package:flutter/material.dart';

/// Centralized motion timings and curves for NIDHARA.
///
/// Honors accessibility reduced-motion settings via [resolveDuration].
abstract final class AppMotion {
  static const Duration buttonFeedback = Duration(milliseconds: 120);
  static const Duration smallTransition = Duration(milliseconds: 180);
  static const Duration componentTransition = Duration(milliseconds: 240);
  static const Duration screenTransition = Duration(milliseconds: 280);
  static const Duration bottomSheet = Duration(milliseconds: 340);
  static const Duration cardEntrance = Duration(milliseconds: 450);
  static const Duration staggerStep = Duration(milliseconds: 60);
  static const Duration successCheckmark = Duration(milliseconds: 480);
  static const Duration financialProgress = Duration(milliseconds: 650);
  static const Duration graphReveal = Duration(milliseconds: 750);
  static const Duration brandReveal = Duration(milliseconds: 950);
  static const Duration shimmerCycle = Duration(milliseconds: 1200);
  static const Duration voicePulse = Duration(milliseconds: 1600);

  static const Curve standardCurve = Curves.easeOutCubic;
  static const Curve quickCurve = Curves.easeOut;
  static const Curve emphasizedCurve = Curves.easeInOutCubic;
  static const Curve celebrationCurve = Curves.easeOutBack;

  /// Returns [Duration.zero] when the user has enabled reduced motion.
  static Duration resolveDuration(BuildContext context, Duration desired) {
    if (MediaQuery.maybeDisableAnimationsOf(context) ?? false) {
      return Duration.zero;
    }
    return desired;
  }

  /// Whether motion effects should be minimized for accessibility.
  static bool isReducedMotion(BuildContext context) {
    return MediaQuery.maybeDisableAnimationsOf(context) ?? false;
  }
}
