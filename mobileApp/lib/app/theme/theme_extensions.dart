import 'package:flutter/material.dart';

import 'app_colors.dart';

/// Semantic theme extension exposing NIDHARA surface and status tokens.
@immutable
class NidharaColors extends ThemeExtension<NidharaColors> {
  const NidharaColors({
    required this.forestGreen,
    required this.leafGreen,
    required this.sunriseOrange,
    required this.warmCream,
    required this.brandNavy,
    required this.mintSurface,
    required this.subtleMintSurface,
    required this.whiteCard,
    required this.cardBorder,
    required this.primaryText,
    required this.secondaryText,
    required this.destructiveRed,
    required this.destructiveSurface,
    required this.assistantChatBubble,
    required this.userChatBubble,
    required this.completedBackground,
    required this.inProgressBackground,
    required this.inProgressText,
    required this.infoSurface,
    required this.infoText,
  });

  final Color forestGreen;
  final Color leafGreen;
  final Color sunriseOrange;
  final Color warmCream;
  final Color brandNavy;
  final Color mintSurface;
  final Color subtleMintSurface;
  final Color whiteCard;
  final Color cardBorder;
  final Color primaryText;
  final Color secondaryText;
  final Color destructiveRed;
  final Color destructiveSurface;
  final Color assistantChatBubble;
  final Color userChatBubble;
  final Color completedBackground;
  final Color inProgressBackground;
  final Color inProgressText;
  final Color infoSurface;
  final Color infoText;

  static const NidharaColors light = NidharaColors(
    forestGreen: AppColors.forestGreen,
    leafGreen: AppColors.leafGreen,
    sunriseOrange: AppColors.sunriseOrange,
    warmCream: AppColors.warmCream,
    brandNavy: AppColors.brandNavy,
    mintSurface: AppColors.mintSurface,
    subtleMintSurface: AppColors.subtleMintSurface,
    whiteCard: AppColors.whiteCard,
    cardBorder: AppColors.cardBorder,
    primaryText: AppColors.primaryText,
    secondaryText: AppColors.secondaryText,
    destructiveRed: AppColors.destructiveRed,
    destructiveSurface: AppColors.destructiveSurface,
    assistantChatBubble: AppColors.assistantChatBubble,
    userChatBubble: AppColors.userChatBubble,
    completedBackground: AppColors.completedBackground,
    inProgressBackground: AppColors.inProgressBackground,
    inProgressText: AppColors.inProgressText,
    infoSurface: AppColors.infoSurface,
    infoText: AppColors.infoText,
  );

  @override
  NidharaColors copyWith({
    Color? forestGreen,
    Color? leafGreen,
    Color? sunriseOrange,
    Color? warmCream,
    Color? brandNavy,
    Color? mintSurface,
    Color? subtleMintSurface,
    Color? whiteCard,
    Color? cardBorder,
    Color? primaryText,
    Color? secondaryText,
    Color? destructiveRed,
    Color? destructiveSurface,
    Color? assistantChatBubble,
    Color? userChatBubble,
    Color? completedBackground,
    Color? inProgressBackground,
    Color? inProgressText,
    Color? infoSurface,
    Color? infoText,
  }) {
    return NidharaColors(
      forestGreen: forestGreen ?? this.forestGreen,
      leafGreen: leafGreen ?? this.leafGreen,
      sunriseOrange: sunriseOrange ?? this.sunriseOrange,
      warmCream: warmCream ?? this.warmCream,
      brandNavy: brandNavy ?? this.brandNavy,
      mintSurface: mintSurface ?? this.mintSurface,
      subtleMintSurface: subtleMintSurface ?? this.subtleMintSurface,
      whiteCard: whiteCard ?? this.whiteCard,
      cardBorder: cardBorder ?? this.cardBorder,
      primaryText: primaryText ?? this.primaryText,
      secondaryText: secondaryText ?? this.secondaryText,
      destructiveRed: destructiveRed ?? this.destructiveRed,
      destructiveSurface: destructiveSurface ?? this.destructiveSurface,
      assistantChatBubble: assistantChatBubble ?? this.assistantChatBubble,
      userChatBubble: userChatBubble ?? this.userChatBubble,
      completedBackground: completedBackground ?? this.completedBackground,
      inProgressBackground: inProgressBackground ?? this.inProgressBackground,
      inProgressText: inProgressText ?? this.inProgressText,
      infoSurface: infoSurface ?? this.infoSurface,
      infoText: infoText ?? this.infoText,
    );
  }

  @override
  NidharaColors lerp(ThemeExtension<NidharaColors>? other, double t) {
    if (other is! NidharaColors) {
      return this;
    }
    return NidharaColors(
      forestGreen: Color.lerp(forestGreen, other.forestGreen, t)!,
      leafGreen: Color.lerp(leafGreen, other.leafGreen, t)!,
      sunriseOrange: Color.lerp(sunriseOrange, other.sunriseOrange, t)!,
      warmCream: Color.lerp(warmCream, other.warmCream, t)!,
      brandNavy: Color.lerp(brandNavy, other.brandNavy, t)!,
      mintSurface: Color.lerp(mintSurface, other.mintSurface, t)!,
      subtleMintSurface: Color.lerp(
        subtleMintSurface,
        other.subtleMintSurface,
        t,
      )!,
      whiteCard: Color.lerp(whiteCard, other.whiteCard, t)!,
      cardBorder: Color.lerp(cardBorder, other.cardBorder, t)!,
      primaryText: Color.lerp(primaryText, other.primaryText, t)!,
      secondaryText: Color.lerp(secondaryText, other.secondaryText, t)!,
      destructiveRed: Color.lerp(destructiveRed, other.destructiveRed, t)!,
      destructiveSurface: Color.lerp(
        destructiveSurface,
        other.destructiveSurface,
        t,
      )!,
      assistantChatBubble: Color.lerp(
        assistantChatBubble,
        other.assistantChatBubble,
        t,
      )!,
      userChatBubble: Color.lerp(userChatBubble, other.userChatBubble, t)!,
      completedBackground: Color.lerp(
        completedBackground,
        other.completedBackground,
        t,
      )!,
      inProgressBackground: Color.lerp(
        inProgressBackground,
        other.inProgressBackground,
        t,
      )!,
      inProgressText: Color.lerp(inProgressText, other.inProgressText, t)!,
      infoSurface: Color.lerp(infoSurface, other.infoSurface, t)!,
      infoText: Color.lerp(infoText, other.infoText, t)!,
    );
  }
}

extension NidharaThemeContext on BuildContext {
  NidharaColors get nidharaColors =>
      Theme.of(this).extension<NidharaColors>() ?? NidharaColors.light;
}
