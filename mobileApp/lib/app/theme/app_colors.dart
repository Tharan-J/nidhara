import 'package:flutter/material.dart';

/// Centralized color palette for the NIDHARA design system.
///
/// Philosophy: Warm Indian Organic Modernism + Voice-First Tactile Utility.
/// Screens must consume these tokens or [NidharaColors] rather than
/// hardcoding color hex values.
abstract final class AppColors {
  static const Color forestGreen = Color(0xFF0B5D3B);
  static const Color leafGreen = Color(0xFF2E9E3E);
  static const Color sunriseOrange = Color(0xFFF59A1B);
  static const Color warmCream = Color(0xFFFAF8F3);
  static const Color brandNavy = Color(0xFF0F2A5C);
  static const Color mintSurface = Color(0xFFE3F2EA);
  static const Color subtleMintSurface = Color(0xFFF1F8F4);
  static const Color whiteCard = Color(0xFFFFFFFF);
  static const Color cardBorder = Color(0xFFE9E5DD);
  static const Color primaryText = Color(0xFF132219);
  static const Color secondaryText = Color(0xFF58695F);
  static const Color destructiveRed = Color(0xFFE03A3A);
  static const Color destructiveSurface = Color(0xFFFDECEC);
  static const Color assistantChatBubble = Color(0xFFEBF3FB);
  static const Color userChatBubble = Color(0xFFFDE6D2);
  static const Color completedBackground = Color(0xFFDCF5E6);
  static const Color inProgressBackground = Color(0xFFFFF1C9);
  static const Color inProgressText = Color(0xFF8C5200);
  static const Color infoSurface = Color(0xFFE8F0FA);
  static const Color infoText = Color(0xFF15437E);
  static const Color neutralPill = Color(0xFFF1EFE9);
  static const Color shadowColor = Color(0x140B5D3B);

  static const LinearGradient mintHeroGradient = LinearGradient(
    begin: Alignment.topLeft,
    end: Alignment.bottomRight,
    colors: <Color>[subtleMintSurface, mintSurface],
  );

  static const LinearGradient voiceCtaGradient = LinearGradient(
    begin: Alignment.topLeft,
    end: Alignment.bottomRight,
    colors: <Color>[forestGreen, Color(0xFF127A4E)],
  );
}
