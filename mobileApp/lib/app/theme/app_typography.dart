import 'package:flutter/material.dart';

import 'app_colors.dart';

/// Typography definitions supporting English and Indian regional scripts
/// without runtime remote font downloads.
abstract final class AppTypography {
  static const List<String> _indicFallbacks = <String>[
    'Noto Sans Tamil',
    'Mukta Malar',
    'Noto Sans Devanagari',
    'Noto Sans Telugu',
    'Noto Sans Kannada',
    'Noto Sans Malayalam',
    'Roboto',
    'sans-serif',
  ];

  static bool isIndicLocale(String languageCode) {
    return const <String>{
      'ta',
      'hi',
      'te',
      'kn',
      'ml',
      'mr',
    }.contains(languageCode);
  }

  static TextTheme buildTextTheme({required String languageCode}) {
    final bool indic = isIndicLocale(languageCode);
    final double bodyHeight = indic ? 1.50 : 1.40;
    final double headingHeight = indic ? 1.38 : 1.24;

    return TextTheme(
      displaySmall: TextStyle(
        fontFamily: 'Plus Jakarta Sans',
        fontFamilyFallback: _indicFallbacks,
        fontSize: 30,
        height: headingHeight,
        fontWeight: FontWeight.w800,
        letterSpacing: indic ? 0 : -0.4,
        color: AppColors.primaryText,
      ),
      headlineMedium: TextStyle(
        fontFamily: 'Plus Jakarta Sans',
        fontFamilyFallback: _indicFallbacks,
        fontSize: 24,
        height: headingHeight,
        fontWeight: FontWeight.w700,
        letterSpacing: indic ? 0 : -0.2,
        color: AppColors.primaryText,
      ),
      titleLarge: TextStyle(
        fontFamily: 'Plus Jakarta Sans',
        fontFamilyFallback: _indicFallbacks,
        fontSize: 19,
        height: headingHeight,
        fontWeight: FontWeight.w700,
        color: AppColors.primaryText,
      ),
      titleMedium: TextStyle(
        fontFamily: 'Plus Jakarta Sans',
        fontFamilyFallback: _indicFallbacks,
        fontSize: 16,
        height: bodyHeight,
        fontWeight: FontWeight.w600,
        color: AppColors.primaryText,
      ),
      bodyLarge: TextStyle(
        fontFamily: 'Plus Jakarta Sans',
        fontFamilyFallback: _indicFallbacks,
        fontSize: 16,
        height: bodyHeight,
        fontWeight: FontWeight.w400,
        color: AppColors.primaryText,
      ),
      bodyMedium: TextStyle(
        fontFamily: 'Plus Jakarta Sans',
        fontFamilyFallback: _indicFallbacks,
        fontSize: 15,
        height: bodyHeight,
        fontWeight: FontWeight.w400,
        color: AppColors.primaryText,
      ),
      bodySmall: TextStyle(
        fontFamily: 'Plus Jakarta Sans',
        fontFamilyFallback: _indicFallbacks,
        fontSize: 13.5,
        height: bodyHeight,
        fontWeight: FontWeight.w400,
        color: AppColors.secondaryText,
      ),
      labelLarge: TextStyle(
        fontFamily: 'Plus Jakarta Sans',
        fontFamilyFallback: _indicFallbacks,
        fontSize: 15.5,
        height: 1.30,
        fontWeight: FontWeight.w600,
        color: AppColors.primaryText,
      ),
      labelMedium: TextStyle(
        fontFamily: 'Plus Jakarta Sans',
        fontFamilyFallback: _indicFallbacks,
        fontSize: 13,
        height: 1.30,
        fontWeight: FontWeight.w600,
        color: AppColors.secondaryText,
      ),
    );
  }
}
