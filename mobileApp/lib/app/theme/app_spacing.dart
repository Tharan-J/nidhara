import 'package:flutter/widgets.dart';

/// Spacing, layout rhythm, and touch-target constants for NIDHARA.
abstract final class AppSpacing {
  static const double xxs = 4;
  static const double xs = 8;
  static const double sm = 12;
  static const double md = 16;
  static const double lg = 20;
  static const double xl = 24;
  static const double xxl = 32;

  /// Screen edge padding (16-20dp per design specification).
  static const double screenHorizontal = 16;
  static const double screenVertical = 16;

  /// Card internal padding (16-20dp).
  static const double cardPadding = 18;

  /// Minimum interactive touch target (48 x 48dp for low-literacy & outdoor access).
  static const double minTouchTarget = 48;

  /// Standard primary pill CTA height (52dp).
  static const double primaryButtonHeight = 52;

  /// Bottom navigation bar height excluding safe area inset.
  static const double bottomNavHeight = 64;

  static const EdgeInsets screenInsets = EdgeInsets.symmetric(
    horizontal: screenHorizontal,
    vertical: screenVertical,
  );

  static const EdgeInsets cardInsets = EdgeInsets.all(cardPadding);
}
