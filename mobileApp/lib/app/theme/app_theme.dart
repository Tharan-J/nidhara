import 'package:flutter/material.dart';

import 'app_colors.dart';
import 'app_radius.dart';
import 'app_spacing.dart';
import 'app_typography.dart';
import 'theme_extensions.dart';

/// Builds the customized Material 3 ThemeData for NIDHARA.
abstract final class AppTheme {
  static ThemeData light({String languageCode = 'en'}) {
    final TextTheme textTheme = AppTypography.buildTextTheme(
      languageCode: languageCode,
    );

    const ColorScheme colorScheme = ColorScheme(
      brightness: Brightness.light,
      primary: AppColors.forestGreen,
      onPrimary: AppColors.whiteCard,
      primaryContainer: AppColors.mintSurface,
      onPrimaryContainer: AppColors.forestGreen,
      secondary: AppColors.sunriseOrange,
      onSecondary: AppColors.primaryText,
      secondaryContainer: AppColors.inProgressBackground,
      onSecondaryContainer: AppColors.inProgressText,
      tertiary: AppColors.brandNavy,
      onTertiary: AppColors.whiteCard,
      tertiaryContainer: AppColors.assistantChatBubble,
      onTertiaryContainer: AppColors.brandNavy,
      error: AppColors.destructiveRed,
      onError: AppColors.whiteCard,
      errorContainer: AppColors.destructiveSurface,
      onErrorContainer: AppColors.destructiveRed,
      surface: AppColors.warmCream,
      onSurface: AppColors.primaryText,
      onSurfaceVariant: AppColors.secondaryText,
      outline: AppColors.cardBorder,
      outlineVariant: AppColors.cardBorder,
      surfaceContainerHighest: AppColors.subtleMintSurface,
      surfaceContainerLow: AppColors.whiteCard,
      shadow: AppColors.shadowColor,
    );

    return ThemeData(
      useMaterial3: true,
      colorScheme: colorScheme,
      scaffoldBackgroundColor: AppColors.warmCream,
      textTheme: textTheme,
      extensions: const <ThemeExtension<dynamic>>[NidharaColors.light],
      appBarTheme: AppBarTheme(
        backgroundColor: AppColors.warmCream,
        foregroundColor: AppColors.primaryText,
        elevation: 0,
        scrolledUnderElevation: 0,
        centerTitle: false,
        titleTextStyle: textTheme.titleLarge,
        iconTheme: const IconThemeData(color: AppColors.primaryText, size: 24),
      ),
      cardTheme: CardThemeData(
        color: AppColors.whiteCard,
        elevation: 0,
        margin: EdgeInsets.zero,
        shape: RoundedRectangleBorder(
          borderRadius: AppRadius.cardRadius,
          side: const BorderSide(color: AppColors.cardBorder),
        ),
      ),
      elevatedButtonTheme: ElevatedButtonThemeData(
        style: ElevatedButton.styleFrom(
          backgroundColor: AppColors.forestGreen,
          foregroundColor: AppColors.whiteCard,
          minimumSize: const Size(
            AppSpacing.minTouchTarget,
            AppSpacing.primaryButtonHeight,
          ),
          padding: const EdgeInsets.symmetric(horizontal: 22, vertical: 14),
          shape: const StadiumBorder(),
          elevation: 0,
          textStyle: textTheme.labelLarge,
        ),
      ),
      outlinedButtonTheme: OutlinedButtonThemeData(
        style: OutlinedButton.styleFrom(
          foregroundColor: AppColors.forestGreen,
          backgroundColor: AppColors.whiteCard,
          side: const BorderSide(color: AppColors.forestGreen, width: 1.5),
          minimumSize: const Size(
            AppSpacing.minTouchTarget,
            AppSpacing.primaryButtonHeight,
          ),
          padding: const EdgeInsets.symmetric(horizontal: 20, vertical: 14),
          shape: const StadiumBorder(),
          textStyle: textTheme.labelLarge,
        ),
      ),
      textButtonTheme: TextButtonThemeData(
        style: TextButton.styleFrom(
          foregroundColor: AppColors.forestGreen,
          minimumSize: const Size(
            AppSpacing.minTouchTarget,
            AppSpacing.minTouchTarget,
          ),
          shape: const StadiumBorder(),
          textStyle: textTheme.labelLarge,
        ),
      ),
      inputDecorationTheme: InputDecorationTheme(
        filled: true,
        fillColor: AppColors.whiteCard,
        contentPadding: const EdgeInsets.symmetric(
          horizontal: 18,
          vertical: 16,
        ),
        border: OutlineInputBorder(
          borderRadius: BorderRadius.circular(AppRadius.md),
          borderSide: const BorderSide(color: AppColors.cardBorder),
        ),
        enabledBorder: OutlineInputBorder(
          borderRadius: BorderRadius.circular(AppRadius.md),
          borderSide: const BorderSide(color: AppColors.cardBorder),
        ),
        focusedBorder: OutlineInputBorder(
          borderRadius: BorderRadius.circular(AppRadius.md),
          borderSide: const BorderSide(color: AppColors.forestGreen, width: 2),
        ),
        errorBorder: OutlineInputBorder(
          borderRadius: BorderRadius.circular(AppRadius.md),
          borderSide: const BorderSide(
            color: AppColors.destructiveRed,
            width: 1.5,
          ),
        ),
        labelStyle: textTheme.bodyMedium?.copyWith(
          color: AppColors.secondaryText,
        ),
        hintStyle: textTheme.bodyMedium?.copyWith(
          color: AppColors.secondaryText,
        ),
      ),
      dividerTheme: const DividerThemeData(
        color: AppColors.cardBorder,
        thickness: 1,
        space: 1,
      ),
      snackBarTheme: SnackBarThemeData(
        backgroundColor: AppColors.brandNavy,
        contentTextStyle: textTheme.bodyMedium?.copyWith(
          color: AppColors.whiteCard,
        ),
        behavior: SnackBarBehavior.floating,
        shape: RoundedRectangleBorder(
          borderRadius: BorderRadius.circular(AppRadius.md),
        ),
      ),
    );
  }
}
