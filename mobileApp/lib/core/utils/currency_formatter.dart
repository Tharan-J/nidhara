import 'package:intl/intl.dart';

/// Indian numbering system currency and date formatting utilities.
abstract final class CurrencyFormatter {
  static final NumberFormat _inrWhole = NumberFormat.currency(
    locale: 'en_IN',
    symbol: '₹',
    decimalDigits: 0,
  );

  static final NumberFormat _inrExact = NumberFormat.currency(
    locale: 'en_IN',
    symbol: '₹',
    decimalDigits: 2,
  );

  static String formatInr(num amount, {bool showDecimals = false}) {
    if (showDecimals && amount % 1 != 0) {
      return _inrExact.format(amount);
    }
    return _inrWhole.format(amount.round());
  }

  static String formatRange(num minAmount, num maxAmount) {
    return '${formatInr(minAmount)} – ${formatInr(maxAmount)}';
  }
}
