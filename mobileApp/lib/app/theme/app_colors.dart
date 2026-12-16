import 'package:flutter/material.dart';

/// Centralized color palette for the NIDHARA design system, strictly mapped to
/// the Google Stitch design specification (`nidhara_agritech_micro_enterprise/DESIGN.md`).
abstract final class AppColors {
  // Primary Brand Colors
  static const Color primary = Color(0xFF004429);
  static const Color primaryContainer = Color(0xFF0B5D3B);
  static const Color onPrimaryContainer = Color(0xFF8AD4A8);
  static const Color forestGreen = Color(0xFF0B5D3B);
  static const Color leafGreen = Color(0xFF2E9E3E);
  static const Color sunriseOrange = Color(0xFFF59A1B);

  // Surfaces & Canvas
  static const Color background = Color(0xFFFBF9F4);
  static const Color surfaceBright = Color(0xFFFBF9F4);
  static const Color warmCream = Color(0xFFFAF8F3);
  static const Color surfaceCard = Color(0xFFFFFFFF);
  static const Color whiteCard = Color(0xFFFFFFFF);
  static const Color cardBorder = Color(0xFFE9E5DD);
  static const Color borderCard = Color(0xFFE9E5DD);

  // Surface Container Hierarchy
  static const Color surfaceContainerLow = Color(0xFFF5F3EE);
  static const Color surfaceContainer = Color(0xFFF0EEE9);
  static const Color surfaceContainerHigh = Color(0xFFEAE8E3);
  static const Color surfaceContainerHighest = Color(0xFFE4E2DD);
  static const Color outlineVariant = Color(0xFFBFC9C0);
  static const Color outline = Color(0xFF707A72);

  // Mint & Accent Washes
  static const Color mintSurface = Color(0xFFE3F2EA);
  static const Color subtleMintSurface = Color(0xFFF1F8F4);
  static const Color mintSurfaceSubtle = Color(0xFFF1F8F4);

  // Status & Badges
  static const Color badgeMintBg = Color(0xFFDCF5E6);
  static const Color badgeMintText = Color(0xFF0B5D3B);
  static const Color badgeAmberBg = Color(0xFFFFF1C9);
  static const Color badgeAmberText = Color(0xFF8C5200);
  static const Color completedBackground = Color(0xFFDCF5E6);
  static const Color inProgressBackground = Color(0xFFFFF1C9);
  static const Color inProgressText = Color(0xFF8C5200);

  // Text Colors
  static const Color textPrimary = Color(0xFF132219);
  static const Color primaryText = Color(0xFF132219);
  static const Color textSecondary = Color(0xFF58695F);
  static const Color secondaryText = Color(0xFF58695F);
  static const Color brandNavy = Color(0xFF0F2A5C);

  // Destructive & Chat
  static const Color destructiveRed = Color(0xFFE03A3A);
  static const Color destructiveSurface = Color(0xFFFDECEC);
  static const Color assistantChatBubble = Color(0xFFEBF3FB);
  static const Color chatAssistantBg = Color(0xFFEBF3FB);
  static const Color userChatBubble = Color(0xFFFDE6D2);
  static const Color chatUserBg = Color(0xFFFDE6D2);
  static const Color infoSurface = Color(0xFFE8F0FA);
  static const Color infoText = Color(0xFF15437E);
  static const Color neutralPill = Color(0xFFF1EFE9);
  static const Color shadowColor = Color(0x140B5D3B);

  // Gradients
  static const LinearGradient mintHeroGradient = LinearGradient(
    begin: Alignment.topLeft,
    end: Alignment.bottomRight,
    colors: <Color>[subtleMintSurface, mintSurface],
  );

  static const LinearGradient voiceCtaGradient = LinearGradient(
    begin: Alignment.topLeft,
    end: Alignment.bottomRight,
    colors: <Color>[primaryContainer, Color(0xFF127A4E)],
  );
}
