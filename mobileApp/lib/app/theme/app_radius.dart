import 'package:flutter/widgets.dart';

/// Corner radius tokens matching Warm Indian Organic Modernism.
abstract final class AppRadius {
  static const double sm = 10;
  static const double md = 14;
  static const double lg = 20;
  static const double card = 22;
  static const double xl = 24;
  static const double pill = 999;

  static const BorderRadius cardRadius = BorderRadius.all(
    Radius.circular(card),
  );
  static const BorderRadius pillRadius = BorderRadius.all(
    Radius.circular(pill),
  );
  static const BorderRadius chipRadius = BorderRadius.all(Radius.circular(md));
  static const BorderRadius bubbleRadius = BorderRadius.all(
    Radius.circular(lg),
  );
}
