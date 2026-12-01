import 'package:flutter/foundation.dart';

/// Security-conscious logger that redacts phone numbers, bearer tokens,
/// OTPs, and account identifiers before emitting debug output.
abstract final class AppLogger {
  static final RegExp _phonePattern = RegExp(r'\b[6-9]\d{9}\b');
  static final RegExp _tokenPattern = RegExp(
    r'(Bearer\s+)[A-Za-z0-9\-._~+/]+=*',
    caseSensitive: false,
  );
  static final RegExp _accountPattern = RegExp(r'\b\d{9,18}\b');
  static final RegExp _otpPattern = RegExp(
    r'(otp["\s:=]+)\d{4,8}',
    caseSensitive: false,
  );

  static String redact(String input) {
    var sanitized = input.replaceAll(_tokenPattern, r'$1[REDACTED_TOKEN]');
    sanitized = sanitized.replaceAll(_otpPattern, r'$1[REDACTED_OTP]');
    sanitized = sanitized.replaceAll(_phonePattern, '[REDACTED_MOBILE]');
    sanitized = sanitized.replaceAll(_accountPattern, '[REDACTED_NUMBER]');
    return sanitized;
  }

  static void info(String tag, String message) {
    if (kDebugMode) {
      debugPrint('[NIDHARA][$tag] ${redact(message)}');
    }
  }

  static void warn(String tag, String message) {
    if (kDebugMode) {
      debugPrint('[NIDHARA][WARN][$tag] ${redact(message)}');
    }
  }

  static void error(String tag, String message, [Object? err]) {
    if (kDebugMode) {
      final errText = err == null ? '' : ' | ${redact(err.toString())}';
      debugPrint('[NIDHARA][ERR][$tag] ${redact(message)}$errText');
    }
  }
}
