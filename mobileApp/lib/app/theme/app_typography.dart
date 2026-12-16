import 'package:flutter/material.dart';

import 'app_colors.dart';

/// Typography definitions strictly matching Google Stitch specifications (`DESIGN.md`)
/// supporting Plus Jakarta Sans and Indian regional script fallbacks.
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

  // Exact Stitch Typography Extensions
  static const TextStyle displayHero = TextStyle(
    fontFamily: 'Plus Jakarta Sans',
    fontFamilyFallback: _indicFallbacks,
    fontSize: 36,
    height: 44 / 36,
    letterSpacing: -0.72,
    fontWeight: FontWeight.w800,
    color: AppColors.textPrimary,
  );

  static const TextStyle displayHeroMobile = TextStyle(
    fontFamily: 'Plus Jakarta Sans',
    fontFamilyFallback: _indicFallbacks,
    fontSize: 28,
    height: 36 / 28,
    letterSpacing: -0.56,
    fontWeight: FontWeight.w800,
    color: AppColors.textPrimary,
  );

  static const TextStyle headlineLg = TextStyle(
    fontFamily: 'Plus Jakarta Sans',
    fontFamilyFallback: _indicFallbacks,
    fontSize: 24,
    height: 32 / 24,
    letterSpacing: -0.24,
    fontWeight: FontWeight.w700,
    color: AppColors.textPrimary,
  );

  static const TextStyle headlineMd = TextStyle(
    fontFamily: 'Plus Jakarta Sans',
    fontFamilyFallback: _indicFallbacks,
    fontSize: 20,
    height: 28 / 20,
    fontWeight: FontWeight.w700,
    color: AppColors.textPrimary,
  );

  static const TextStyle headlineSm = TextStyle(
    fontFamily: 'Plus Jakarta Sans',
    fontFamilyFallback: _indicFallbacks,
    fontSize: 18,
    height: 24 / 18,
    fontWeight: FontWeight.w600,
    color: AppColors.textPrimary,
  );

  static const TextStyle titleMd = TextStyle(
    fontFamily: 'Plus Jakarta Sans',
    fontFamilyFallback: _indicFallbacks,
    fontSize: 16,
    height: 22 / 16,
    fontWeight: FontWeight.w600,
    color: AppColors.textPrimary,
  );

  static const TextStyle bodyLg = TextStyle(
    fontFamily: 'Plus Jakarta Sans',
    fontFamilyFallback: _indicFallbacks,
    fontSize: 16,
    height: 24 / 16,
    fontWeight: FontWeight.w400,
    color: AppColors.textPrimary,
  );

  static const TextStyle bodyMd = TextStyle(
    fontFamily: 'Plus Jakarta Sans',
    fontFamilyFallback: _indicFallbacks,
    fontSize: 15,
    height: 22 / 15,
    fontWeight: FontWeight.w400,
    color: AppColors.textPrimary,
  );

  static const TextStyle bodySm = TextStyle(
    fontFamily: 'Plus Jakarta Sans',
    fontFamilyFallback: _indicFallbacks,
    fontSize: 13,
    height: 18 / 13,
    fontWeight: FontWeight.w400,
    color: AppColors.textSecondary,
  );

  static const TextStyle labelLg = TextStyle(
    fontFamily: 'Plus Jakarta Sans',
    fontFamilyFallback: _indicFallbacks,
    fontSize: 14,
    height: 20 / 14,
    letterSpacing: 0.14,
    fontWeight: FontWeight.w600,
    color: AppColors.textPrimary,
  );

  static const TextStyle labelMd = TextStyle(
    fontFamily: 'Plus Jakarta Sans',
    fontFamilyFallback: _indicFallbacks,
    fontSize: 12,
    height: 16 / 12,
    letterSpacing: 0.24,
    fontWeight: FontWeight.w600,
    color: AppColors.textSecondary,
  );

  static const TextStyle labelSm = TextStyle(
    fontFamily: 'Plus Jakarta Sans',
    fontFamilyFallback: _indicFallbacks,
    fontSize: 11,
    height: 14 / 11,
    letterSpacing: 0.44,
    fontWeight: FontWeight.w700,
    color: AppColors.textSecondary,
  );

  static TextTheme buildTextTheme({required String languageCode}) {
    final bool indic = isIndicLocale(languageCode);
    final double bodyHeight = indic ? 1.50 : 1.40;
    final double headingHeight = indic ? 1.38 : 1.24;

    return TextTheme(
      displayLarge: displayHero.copyWith(height: headingHeight),
      displayMedium: displayHeroMobile.copyWith(height: headingHeight),
      displaySmall: headlineLg.copyWith(height: headingHeight),
      headlineLarge: headlineLg.copyWith(height: headingHeight),
      headlineMedium: headlineMd.copyWith(height: headingHeight),
      headlineSmall: headlineSm.copyWith(height: headingHeight),
      titleLarge: headlineSm.copyWith(height: headingHeight),
      titleMedium: bodyLg.copyWith(fontWeight: FontWeight.w600),
      titleSmall: bodyMd.copyWith(fontWeight: FontWeight.w600),
      bodyLarge: bodyLg.copyWith(height: bodyHeight),
      bodyMedium: bodyMd.copyWith(height: bodyHeight),
      bodySmall: bodySm.copyWith(height: bodyHeight),
      labelLarge: labelLg,
      labelMedium: labelMd,
      labelSmall: labelSm,
    );
  }
}
