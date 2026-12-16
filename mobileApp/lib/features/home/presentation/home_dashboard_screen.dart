import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../../app/router/app_routes.dart';
import '../../../app/theme/app_colors.dart';
import '../../../app/theme/app_typography.dart';
import '../../../shared/providers/core_providers.dart';
import '../../../shared/providers/live_workflow_providers.dart';
import '../../../shared/widgets/live_state_widgets.dart';
import '../../../shared/widgets/nidhara_scaffold.dart';
import '../../../shared/widgets/status_badges.dart';

/// Screen 01 — Home (MSME Companion)
/// 100% faithful replication of `nidhara_home_msme_companion/code.html`.
class HomeDashboardScreen extends ConsumerStatefulWidget {
  const HomeDashboardScreen({super.key});

  @override
  ConsumerState<HomeDashboardScreen> createState() => _HomeDashboardScreenState();
}

class _HomeDashboardScreenState extends ConsumerState<HomeDashboardScreen> {
  void _showRadialAddMenu() {
    showModalBottomSheet<void>(
      context: context,
      backgroundColor: Colors.transparent,
      isScrollControlled: true,
      builder: (context) {
        return Container(
          height: 280,
          decoration: const BoxDecoration(
            color: AppColors.surfaceCard,
            borderRadius: BorderRadius.vertical(top: Radius.circular(32)),
            boxShadow: <BoxShadow>[
              BoxShadow(
                color: Color(0x1F002111),
                blurRadius: 24,
                offset: Offset(0, -4),
              ),
            ],
          ),
          child: Column(
            children: <Widget>[
              const SizedBox(height: 12),
              Container(
                width: 40,
                height: 4,
                decoration: BoxDecoration(
                  color: AppColors.borderCard,
                  borderRadius: BorderRadius.circular(9999),
                ),
              ),
              const SizedBox(height: 16),
              Text(
                'Quick Add Entry',
                style: AppTypography.headlineSm.copyWith(
                  color: AppColors.primary,
                ),
              ),
              const SizedBox(height: 4),
              Text(
                'Select entry mode to upload bill, receipt or photo',
                style: AppTypography.bodySm,
              ),
              const SizedBox(height: 24),
              // Quick Add Options Row
              Row(
                mainAxisAlignment: MainAxisAlignment.spaceEvenly,
                children: <Widget>[
                  _buildRadialOption(
                    icon: Icons.photo_camera_rounded,
                    label: 'Shop Photo',
                    color: AppColors.badgeMintBg,
                    iconColor: AppColors.badgeMintText,
                    onTap: () {
                      Navigator.pop(context);
                      context.push(AppRoutes.businessProfile);
                    },
                  ),
                  _buildRadialOption(
                    icon: Icons.upload_file_rounded,
                    label: 'Bill / Receipt',
                    color: AppColors.mintSurface,
                    iconColor: AppColors.primaryContainer,
                    onTap: () {
                      Navigator.pop(context);
                      context.push(AppRoutes.journey);
                    },
                  ),
                  _buildRadialOption(
                    icon: Icons.mic_rounded,
                    label: 'Voice Entry',
                    color: AppColors.primaryContainer,
                    iconColor: Colors.white,
                    onTap: () {
                      Navigator.pop(context);
                      context.push(AppRoutes.voiceAssistant);
                    },
                  ),
                  _buildRadialOption(
                    icon: Icons.edit_note_rounded,
                    label: 'Text Entry',
                    color: AppColors.badgeAmberBg,
                    iconColor: AppColors.badgeAmberText,
                    onTap: () {
                      Navigator.pop(context);
                      context.push(AppRoutes.moneyHistory);
                    },
                  ),
                ],
              ),
            ],
          ),
        );
      },
    );
  }

  Widget _buildRadialOption({
    required IconData icon,
    required String label,
    required Color color,
    required Color iconColor,
    required VoidCallback onTap,
  }) {
    return GestureDetector(
      onTap: onTap,
      child: Column(
        mainAxisSize: MainAxisSize.min,
        children: <Widget>[
          Container(
            width: 56,
            height: 56,
            decoration: BoxDecoration(
              color: color,
              shape: BoxShape.circle,
              boxShadow: const <BoxShadow>[
                BoxShadow(
                  color: Color(0x120F2A5C),
                  blurRadius: 10,
                  offset: Offset(0, 4),
                ),
              ],
            ),
            child: Icon(icon, size: 26, color: iconColor),
          ),
          const SizedBox(height: 8),
          Text(
            label,
            style: AppTypography.labelSm.copyWith(
              color: AppColors.textPrimary,
              fontWeight: FontWeight.w600,
            ),
          ),
        ],
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final isMock = ref.watch(appModeProvider).isMock;
    if (!isMock) {
      return _buildLiveHome(context);
    }
    return NidharaScaffold(
      backgroundColor: AppColors.background,
      body: Stack(
        children: <Widget>[
          // Main Scrollable Viewport
          ListView(
            padding: const EdgeInsets.only(bottom: 160),
            children: <Widget>[
              // Top Deep Forest Green Hero Header
              Container(
                width: double.infinity,
                padding: const EdgeInsets.fromLTRB(20, 24, 20, 80),
                decoration: const BoxDecoration(
                  gradient: LinearGradient(
                    begin: Alignment.topCenter,
                    end: Alignment.bottomCenter,
                    colors: <Color>[
                      AppColors.primaryContainer,
                      AppColors.primary,
                    ],
                  ),
                  borderRadius: BorderRadius.vertical(
                    bottom: Radius.circular(32),
                  ),
                ),
                child: Row(
                  mainAxisAlignment: MainAxisAlignment.spaceBetween,
                  crossAxisAlignment: CrossAxisAlignment.center,
                  children: <Widget>[
                    Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      mainAxisSize: MainAxisSize.min,
                      children: <Widget>[
                        Text(
                          'Namaste, Lakshmi',
                          style: AppTypography.headlineLg.copyWith(
                            color: Colors.white,
                            fontWeight: FontWeight.w700,
                            fontSize: 24,
                          ),
                        ),
                        const SizedBox(height: 2),
                        Text(
                          'Lakshmi Tailoring & Boutique',
                          style: AppTypography.bodySm.copyWith(
                            color: AppColors.onPrimaryContainer,
                            fontSize: 13,
                          ),
                        ),
                      ],
                    ),
                    // Frosted Glass Notification Button
                    GestureDetector(
                      onTap: () {},
                      child: Stack(
                        clipBehavior: Clip.none,
                        children: <Widget>[
                          Container(
                            width: 44,
                            height: 44,
                            decoration: BoxDecoration(
                              color: Colors.white.withValues(alpha: 0.15),
                              shape: BoxShape.circle,
                              border: Border.all(
                                color: Colors.white.withValues(alpha: 0.20),
                              ),
                            ),
                            child: const Icon(
                              Icons.notifications_outlined,
                              size: 22,
                              color: Colors.white,
                            ),
                          ),
                          Positioned(
                            top: -2,
                            right: -2,
                            child: Container(
                              padding: const EdgeInsets.symmetric(
                                horizontal: 6,
                                vertical: 2,
                              ),
                              decoration: BoxDecoration(
                                color: AppColors.destructiveRed,
                                borderRadius: BorderRadius.circular(9999),
                              ),
                              child: const Text(
                                '2',
                                style: TextStyle(
                                  fontFamily: 'Plus Jakarta Sans',
                                  fontSize: 11,
                                  fontWeight: FontWeight.w700,
                                  color: Colors.white,
                                ),
                              ),
                            ),
                          ),
                        ],
                      ),
                    ),
                  ],
                ),
              ),

              // Today Summary Card Overlapping Deep Green Header
              Transform.translate(
                offset: const Offset(0, -48),
                child: Padding(
                  padding: const EdgeInsets.symmetric(horizontal: 16),
                  child: Container(
                    padding: const EdgeInsets.all(20),
                    decoration: BoxDecoration(
                      color: AppColors.surfaceCard,
                      borderRadius: BorderRadius.circular(24),
                      border: Border.all(color: Colors.white),
                      boxShadow: const <BoxShadow>[
                        BoxShadow(
                          color: Color(0x1A002111),
                          blurRadius: 24,
                          offset: Offset(0, 8),
                        ),
                      ],
                    ),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: <Widget>[
                        Row(
                          mainAxisAlignment: MainAxisAlignment.spaceBetween,
                          children: <Widget>[
                            Container(
                              padding: const EdgeInsets.symmetric(
                                horizontal: 10,
                                vertical: 4,
                              ),
                              decoration: BoxDecoration(
                                color: AppColors.mintSurface,
                                borderRadius: BorderRadius.circular(9999),
                              ),
                              child: Row(
                                children: <Widget>[
                                  Container(
                                    width: 6,
                                    height: 6,
                                    decoration: const BoxDecoration(
                                      color: AppColors.primaryContainer,
                                      shape: BoxShape.circle,
                                    ),
                                  ),
                                  const SizedBox(width: 6),
                                  Text(
                                    'Today',
                                    style: AppTypography.labelSm.copyWith(
                                      color: AppColors.primaryContainer,
                                    ),
                                  ),
                                ],
                              ),
                            ),
                            Text(
                              'Daily Summary',
                              style: AppTypography.labelMd.copyWith(
                                color: AppColors.textSecondary,
                              ),
                            ),
                          ],
                        ),
                        const SizedBox(height: 12),
                        Row(
                          children: <Widget>[
                            Expanded(
                              child: Column(
                                crossAxisAlignment: CrossAxisAlignment.start,
                                children: <Widget>[
                                  Row(
                                    children: <Widget>[
                                      Container(
                                        width: 20,
                                        height: 20,
                                        decoration: const BoxDecoration(
                                          color: AppColors.badgeMintBg,
                                          shape: BoxShape.circle,
                                        ),
                                        child: const Icon(
                                          Icons.arrow_upward_rounded,
                                          size: 14,
                                          color: AppColors.primary,
                                        ),
                                      ),
                                      const SizedBox(width: 6),
                                      Text(
                                        'Money in',
                                        style: AppTypography.labelMd,
                                      ),
                                    ],
                                  ),
                                  const SizedBox(height: 4),
                                  Text(
                                    '₹4,850',
                                    style: AppTypography.displayHeroMobile
                                        .copyWith(color: AppColors.primary),
                                  ),
                                ],
                              ),
                            ),
                            Expanded(
                              child: Column(
                                crossAxisAlignment: CrossAxisAlignment.start,
                                children: <Widget>[
                                  Row(
                                    children: <Widget>[
                                      Container(
                                        width: 20,
                                        height: 20,
                                        decoration: const BoxDecoration(
                                          color: AppColors.badgeAmberBg,
                                          shape: BoxShape.circle,
                                        ),
                                        child: const Icon(
                                          Icons.arrow_downward_rounded,
                                          size: 14,
                                          color: AppColors.badgeAmberText,
                                        ),
                                      ),
                                      const SizedBox(width: 6),
                                      Text(
                                        'Money out',
                                        style: AppTypography.labelMd,
                                      ),
                                    ],
                                  ),
                                  const SizedBox(height: 4),
                                  Text(
                                    '₹2,750',
                                    style: AppTypography.displayHeroMobile,
                                  ),
                                ],
                              ),
                            ),
                          ],
                        ),
                        const SizedBox(height: 12),
                        const Divider(color: AppColors.borderCard, height: 1),
                        const SizedBox(height: 10),
                        RichText(
                          text: TextSpan(
                            style: AppTypography.bodyMd,
                            children: const <TextSpan>[
                              TextSpan(text: "You've kept "),
                              TextSpan(
                                text: '₹2,100',
                                style: TextStyle(
                                  fontWeight: FontWeight.w700,
                                  color: AppColors.primary,
                                ),
                              ),
                              TextSpan(text: ' today.'),
                            ],
                          ),
                        ),
                        const SizedBox(height: 2),
                        Text(
                          '1 of your 2 reminders got paid since yesterday',
                          style: AppTypography.bodySm,
                        ),
                      ],
                    ),
                  ),
                ),
              ),

              // Main Content Items Sitting Below Today Card
              Transform.translate(
                offset: const Offset(0, -32),
                child: Padding(
                  padding: const EdgeInsets.symmetric(horizontal: 16),
                  child: Column(
                    children: <Widget>[
                      // Who Owes You Card
                      GestureDetector(
                        onTap: () => context.push(AppRoutes.moneyHistory),
                        child: Container(
                          padding: const EdgeInsets.all(18),
                          decoration: BoxDecoration(
                            color: AppColors.mintSurface,
                            borderRadius: BorderRadius.circular(24),
                            border: Border.all(
                              color: AppColors.onPrimaryContainer.withValues(alpha: 0.40),
                            ),
                            boxShadow: const <BoxShadow>[
                              BoxShadow(
                                color: Color(0x0C0F2A5C),
                                blurRadius: 12,
                                offset: Offset(0, 4),
                              ),
                            ],
                          ),
                          child: Row(
                            mainAxisAlignment: MainAxisAlignment.spaceBetween,
                            children: <Widget>[
                              Column(
                                crossAxisAlignment: CrossAxisAlignment.start,
                                children: <Widget>[
                                  Text(
                                    'Who owes you',
                                    style: AppTypography.labelMd.copyWith(
                                      color: AppColors.primaryContainer,
                                    ),
                                  ),
                                  const SizedBox(height: 2),
                                  Text(
                                    '₹6,400',
                                    style: AppTypography.headlineLg.copyWith(
                                      color: AppColors.primary,
                                      fontWeight: FontWeight.w800,
                                    ),
                                  ),
                                  const SizedBox(height: 2),
                                  Text(
                                    '3 people · tap to remind',
                                    style: AppTypography.bodySm.copyWith(
                                      color: AppColors.primaryContainer,
                                      fontWeight: FontWeight.w600,
                                    ),
                                  ),
                                ],
                              ),
                              Container(
                                width: 44,
                                height: 44,
                                decoration: const BoxDecoration(
                                  color: AppColors.primaryContainer,
                                  shape: BoxShape.circle,
                                ),
                                child: const Icon(
                                  Icons.chevron_right_rounded,
                                  color: Colors.white,
                                  size: 22,
                                ),
                              ),
                            ],
                          ),
                        ),
                      ),
                      const SizedBox(height: 12),

                      // Pending Question Check-in Banner
                      Container(
                        padding: const EdgeInsets.all(16),
                        decoration: BoxDecoration(
                          color: AppColors.badgeAmberBg.withValues(alpha: 0.85),
                          borderRadius: BorderRadius.circular(16),
                          border: Border.all(
                            color: AppColors.badgeAmberText.withValues(alpha: 0.40),
                          ),
                        ),
                        child: Row(
                          children: <Widget>[
                            Container(
                              width: 40,
                              height: 40,
                              decoration: const BoxDecoration(
                                color: AppColors.surfaceCard,
                                shape: BoxShape.circle,
                              ),
                              child: const Icon(
                                Icons.chat_bubble_outline_rounded,
                                size: 20,
                                color: AppColors.badgeAmberText,
                              ),
                            ),
                            const SizedBox(width: 12),
                            Expanded(
                              child: Text(
                                'Is this ₹4,000 entry for the fabric purchase or something else?',
                                style: AppTypography.bodySm.copyWith(
                                  fontWeight: FontWeight.w600,
                                  color: AppColors.textPrimary,
                                ),
                              ),
                            ),
                            const Icon(
                              Icons.chevron_right_rounded,
                              size: 20,
                              color: AppColors.badgeAmberText,
                            ),
                          ],
                        ),
                      ),
                      const SizedBox(height: 12),

                      // Side-by-Side Highlights Grid
                      Row(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: <Widget>[
                          // Left Tile: This week vs last week
                          Expanded(
                            child: GestureDetector(
                              onTap: () => context.push(AppRoutes.moneyHistory),
                              child: Container(
                                height: 140,
                                padding: const EdgeInsets.all(16),
                                decoration: BoxDecoration(
                                  color: AppColors.surfaceCard,
                                  borderRadius: BorderRadius.circular(24),
                                  border: Border.all(color: AppColors.borderCard),
                                  boxShadow: const <BoxShadow>[
                                    BoxShadow(
                                      color: Color(0x0C0F2A5C),
                                      blurRadius: 12,
                                      offset: Offset(0, 4),
                                    ),
                                  ],
                                ),
                                child: Column(
                                  crossAxisAlignment: CrossAxisAlignment.start,
                                  mainAxisAlignment: MainAxisAlignment.spaceBetween,
                                  children: <Widget>[
                                    Column(
                                      crossAxisAlignment: CrossAxisAlignment.start,
                                      children: <Widget>[
                                        Text(
                                          'This week vs last week',
                                          style: AppTypography.labelMd,
                                        ),
                                        const SizedBox(height: 4),
                                        Row(
                                          children: <Widget>[
                                            const Icon(
                                              Icons.trending_up_rounded,
                                              size: 16,
                                              color: AppColors.primaryContainer,
                                            ),
                                            const SizedBox(width: 4),
                                            Text(
                                              'Profit up 18%',
                                              style: AppTypography.labelSm.copyWith(
                                                color: AppColors.primaryContainer,
                                              ),
                                            ),
                                          ],
                                        ),
                                      ],
                                    ),
                                    SizedBox(
                                      width: double.infinity,
                                      height: 36,
                                      child: CustomPaint(
                                        painter: _SparklinePainter(
                                          color: AppColors.primaryContainer,
                                        ),
                                      ),
                                    ),
                                  ],
                                ),
                              ),
                            ),
                          ),
                          const SizedBox(width: 12),

                          // Right Tile: What's working
                          Expanded(
                            child: Container(
                              height: 140,
                              padding: const EdgeInsets.all(16),
                              decoration: BoxDecoration(
                                color: AppColors.mintSurfaceSubtle,
                                borderRadius: BorderRadius.circular(24),
                                border: Border.all(color: AppColors.borderCard),
                                boxShadow: const <BoxShadow>[
                                  BoxShadow(
                                    color: Color(0x0C0F2A5C),
                                    blurRadius: 12,
                                    offset: Offset(0, 4),
                                  ),
                                ],
                              ),
                              child: Column(
                                crossAxisAlignment: CrossAxisAlignment.start,
                                children: <Widget>[
                                  Row(
                                    children: <Widget>[
                                      Container(
                                        width: 24,
                                        height: 24,
                                        decoration: const BoxDecoration(
                                          color: AppColors.badgeAmberBg,
                                          shape: BoxShape.circle,
                                        ),
                                        child: const Icon(
                                          Icons.lightbulb_outline_rounded,
                                          size: 15,
                                          color: AppColors.badgeAmberText,
                                        ),
                                      ),
                                      const SizedBox(width: 6),
                                      Text(
                                        "What's working",
                                        style: AppTypography.labelSm.copyWith(
                                          color: AppColors.primaryContainer,
                                        ),
                                      ),
                                    ],
                                  ),
                                  const SizedBox(height: 8),
                                  Text(
                                    'Your stitching orders earn more per hour than bulk uniforms.',
                                    style: AppTypography.bodySm.copyWith(
                                      color: AppColors.textPrimary,
                                      fontSize: 12,
                                    ),
                                    maxLines: 4,
                                    overflow: TextOverflow.ellipsis,
                                  ),
                                ],
                              ),
                            ),
                          ),
                        ],
                      ),
                      const SizedBox(height: 12),

                      // Profile Readiness Card
                      GestureDetector(
                        onTap: () => context.push(AppRoutes.journey),
                        child: Container(
                          padding: const EdgeInsets.all(16),
                          decoration: BoxDecoration(
                            color: AppColors.surfaceCard,
                            borderRadius: BorderRadius.circular(24),
                            border: Border.all(color: AppColors.borderCard),
                            boxShadow: const <BoxShadow>[
                              BoxShadow(
                                color: Color(0x0C0F2A5C),
                                blurRadius: 12,
                                offset: Offset(0, 4),
                              ),
                            ],
                          ),
                          child: Row(
                            children: <Widget>[
                              SizedBox(
                                width: 52,
                                height: 52,
                                child: Stack(
                                  alignment: Alignment.center,
                                  children: <Widget>[
                                    SizedBox(
                                      width: 52,
                                      height: 52,
                                      child: CircularProgressIndicator(
                                        value: 0.68,
                                        strokeWidth: 4.5,
                                        backgroundColor: AppColors.borderCard,
                                        valueColor: const AlwaysStoppedAnimation<Color>(
                                          AppColors.primaryContainer,
                                        ),
                                      ),
                                    ),
                                    const Center(
                                      child: Text(
                                        '68%',
                                        textAlign: TextAlign.center,
                                        style: TextStyle(
                                          fontFamily: 'Plus Jakarta Sans',
                                          fontSize: 11,
                                          fontWeight: FontWeight.w800,
                                          color: AppColors.primary,
                                          height: 1.0,
                                        ),
                                      ),
                                    ),
                                  ],
                                ),
                              ),
                              const SizedBox(width: 16),
                              Expanded(
                                child: Column(
                                  crossAxisAlignment: CrossAxisAlignment.start,
                                  children: <Widget>[
                                    Text(
                                      'Profile readiness',
                                      style: AppTypography.labelLg,
                                    ),
                                    Text(
                                      '68% ready',
                                      style: AppTypography.labelMd.copyWith(
                                        color: AppColors.primaryContainer,
                                      ),
                                    ),
                                    const SizedBox(height: 2),
                                    Text(
                                      '2 things left to add',
                                      style: AppTypography.bodySm,
                                    ),
                                  ],
                                ),
                              ),
                              const Icon(
                                Icons.chevron_right_rounded,
                                color: AppColors.textSecondary,
                                size: 20,
                              ),
                            ],
                          ),
                        ),
                      ),
                      const SizedBox(height: 12),

                      // Schemes You May Qualify For Card
                      GestureDetector(
                        onTap: () => context.push(AppRoutes.schemeDetail),
                        child: Container(
                          width: double.infinity,
                          padding: const EdgeInsets.all(18),
                          decoration: BoxDecoration(
                            color: AppColors.surfaceCard,
                            borderRadius: BorderRadius.circular(24),
                            border: Border.all(color: AppColors.borderCard),
                            boxShadow: const <BoxShadow>[
                              BoxShadow(
                                color: Color(0x0C0F2A5C),
                                blurRadius: 12,
                                offset: Offset(0, 4),
                              ),
                            ],
                          ),
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: <Widget>[
                              Text(
                                'Schemes you may qualify for',
                                style: AppTypography.labelMd.copyWith(
                                  color: AppColors.textSecondary,
                                  fontWeight: FontWeight.w600,
                                ),
                              ),
                              const SizedBox(height: 12),
                              Wrap(
                                spacing: 10,
                                runSpacing: 8,
                                children: <Widget>[
                                  Container(
                                    padding: const EdgeInsets.symmetric(
                                      horizontal: 16,
                                      vertical: 8,
                                    ),
                                    decoration: BoxDecoration(
                                      color: AppColors.badgeAmberBg,
                                      borderRadius: BorderRadius.circular(9999),
                                    ),
                                    child: Text(
                                      'MUDRA Shishu',
                                      style: AppTypography.labelLg.copyWith(
                                        color: AppColors.badgeAmberText,
                                        fontWeight: FontWeight.w700,
                                      ),
                                    ),
                                  ),
                                  Container(
                                    padding: const EdgeInsets.symmetric(
                                      horizontal: 16,
                                      vertical: 8,
                                    ),
                                    decoration: BoxDecoration(
                                      color: AppColors.badgeAmberBg,
                                      borderRadius: BorderRadius.circular(9999),
                                    ),
                                    child: Text(
                                      'PMEGP',
                                      style: AppTypography.labelLg.copyWith(
                                        color: AppColors.badgeAmberText,
                                        fontWeight: FontWeight.w700,
                                      ),
                                    ),
                                  ),
                                ],
                              ),
                            ],
                          ),
                        ),
                      ),
                    ],
                  ),
                ),
              ),
            ],
          ),

          // Bottom Curved Dome Backdrop fixed at bottom (Replicating code.html 100%)
          Positioned(
            left: 0,
            right: 0,
            bottom: 0,
            child: Container(
              padding: const EdgeInsets.fromLTRB(16, 12, 16, 92),
              decoration: BoxDecoration(
                gradient: const LinearGradient(
                  begin: Alignment.topCenter,
                  end: Alignment.bottomCenter,
                  colors: <Color>[
                    AppColors.surfaceCard,
                    AppColors.mintSurfaceSubtle,
                  ],
                ),
                borderRadius: const BorderRadius.vertical(
                  top: Radius.elliptical(360, 44),
                ),
                border: Border(
                  top: BorderSide(
                    color: AppColors.borderCard.withValues(alpha: 0.8),
                  ),
                ),
                boxShadow: const <BoxShadow>[
                  BoxShadow(
                    color: Color(0x1A002111),
                    blurRadius: 24,
                    offset: Offset(0, -6),
                  ),
                ],
              ),
              child: GestureDetector(
                onTap: _showRadialAddMenu,
                child: Row(
                  mainAxisAlignment: MainAxisAlignment.center,
                  mainAxisSize: MainAxisSize.min,
                  children: <Widget>[
                    const Icon(
                      Icons.add_rounded,
                      size: 18,
                      color: AppColors.primaryContainer,
                    ),
                    const SizedBox(width: 6),
                    Text(
                      'Add a bill, receipt, or shop photo',
                      style: AppTypography.labelMd.copyWith(
                        color: AppColors.primaryContainer,
                        fontWeight: FontWeight.w600,
                      ),
                    ),
                  ],
                ),
              ),
            ),
          ),
        ],
      ),
    );
  }

  Widget _buildLiveHome(BuildContext context) {
    final profileAsync = ref.watch(businessProfileLiveProvider);
    final biAsync = ref.watch(biSummaryProvider);
    final collectionAsync = ref.watch(collectionSessionProvider);
    final clarAsync = ref.watch(pendingClarificationsProvider);

    final profile = profileAsync.value;
    final ownerGreeting = profile?.ownerName ?? profile?.name ?? 'Business Owner';
    final businessLabel = profile?.name ?? 'Live Business Profile';

    return NidharaScaffold(
      backgroundColor: AppColors.background,
      body: ListView(
        padding: const EdgeInsets.only(bottom: 120),
        children: <Widget>[
          Container(
            width: double.infinity,
            padding: const EdgeInsets.fromLTRB(20, 24, 20, 28),
            decoration: const BoxDecoration(
              gradient: LinearGradient(
                begin: Alignment.topCenter,
                end: Alignment.bottomCenter,
                colors: <Color>[AppColors.primaryContainer, AppColors.primary],
              ),
              borderRadius: BorderRadius.vertical(bottom: Radius.circular(32)),
            ),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: <Widget>[
                Row(
                  mainAxisAlignment: MainAxisAlignment.spaceBetween,
                  children: <Widget>[
                    Expanded(
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: <Widget>[
                          Text(
                            'Namaste, $ownerGreeting',
                            style: AppTypography.headlineLg.copyWith(
                              color: Colors.white,
                              fontWeight: FontWeight.w700,
                              fontSize: 24,
                            ),
                          ),
                          const SizedBox(height: 2),
                          Text(
                            businessLabel,
                            style: AppTypography.bodySm.copyWith(
                              color: AppColors.onPrimaryContainer,
                              fontSize: 13,
                            ),
                          ),
                        ],
                      ),
                    ),
                    IconButton(
                      onPressed: () {
                        ref.invalidate(businessProfileLiveProvider);
                        ref.invalidate(biSummaryProvider);
                        ref.invalidate(collectionSessionProvider);
                        ref.invalidate(pendingClarificationsProvider);
                      },
                      icon: const Icon(Icons.refresh_rounded, color: Colors.white),
                    ),
                  ],
                ),
                const SizedBox(height: 16),
                collectionAsync.when(
                  loading: () => const LinearProgressIndicator(color: Colors.white),
                  error: (_, __) => const SizedBox.shrink(),
                  data: (coll) {
                    if (coll == null) return const SizedBox.shrink();
                    return Container(
                      padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
                      decoration: BoxDecoration(
                        color: Colors.white.withValues(alpha: 0.14),
                        borderRadius: BorderRadius.circular(14),
                      ),
                      child: Row(
                        mainAxisAlignment: MainAxisAlignment.spaceBetween,
                        children: <Widget>[
                          Text(
                            'Collection: ${coll.status} (${coll.completionPct}%)',
                            style: AppTypography.bodySm.copyWith(color: Colors.white),
                          ),
                          if (coll.isAwaitingClarification)
                            TextButton(
                              onPressed: () => context.go(AppRoutes.voiceAssistant),
                              child: const Text(
                                'Answer Clarification',
                                style: TextStyle(color: Colors.white),
                              ),
                            ),
                        ],
                      ),
                    );
                  },
                ),
              ],
            ),
          ),
          Padding(
            padding: const EdgeInsets.fromLTRB(20, 20, 20, 0),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: <Widget>[
                if ((clarAsync.value ?? const []).isNotEmpty) ...<Widget>[
                  Container(
                    padding: const EdgeInsets.all(14),
                    margin: const EdgeInsets.only(bottom: 16),
                    decoration: BoxDecoration(
                      color: AppColors.badgeAmberBg,
                      borderRadius: BorderRadius.circular(16),
                    ),
                    child: Row(
                      children: <Widget>[
                        const Icon(Icons.question_answer_outlined, color: AppColors.badgeAmberText),
                        const SizedBox(width: 10),
                        Expanded(
                          child: Text(
                            clarAsync.value!.first.question,
                            style: AppTypography.bodySm.copyWith(color: AppColors.badgeAmberText),
                          ),
                        ),
                        TextButton(
                          onPressed: () => context.go(AppRoutes.voiceAssistant),
                          child: const Text('Reply'),
                        ),
                      ],
                    ),
                  ),
                ],
                biAsync.when(
                  loading: () => const Center(
                    child: Padding(
                      padding: EdgeInsets.all(32),
                      child: CircularProgressIndicator(),
                    ),
                  ),
                  error: (err, _) => LiveErrorRetryCard(
                    message: err.toString(),
                    onRetry: () => ref.invalidate(biSummaryProvider),
                  ),
                  data: (bi) {
                    if (bi == null || !bi.hasAnyData) {
                      return Container(
                        padding: const EdgeInsets.all(20),
                        decoration: BoxDecoration(
                          color: AppColors.surfaceCard,
                          borderRadius: BorderRadius.circular(20),
                          border: Border.all(color: AppColors.borderCard),
                        ),
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: <Widget>[
                            Text('No financial records yet', style: AppTypography.headlineSm),
                            const SizedBox(height: 6),
                            Text(
                              'Upload bank statements, invoices, or speak to Nidhara to build your live financial profile.',
                              style: AppTypography.bodySm,
                            ),
                            const SizedBox(height: 14),
                            ElevatedButton.icon(
                              onPressed: () => context.go(AppRoutes.voiceAssistant),
                              icon: const Icon(Icons.mic_rounded),
                              label: const Text('Start Collection in Voice Assistant'),
                            ),
                          ],
                        ),
                      );
                    }

                    final totals = bi.totals;
                    final profitVal = totals.verifiedProfitInr ?? totals.estimatedProfitInr;
                    final profitLabel = totals.profitStatus == 'verified'
                        ? 'Verified Profit'
                        : 'Estimated Profit';

                    return Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: <Widget>[
                        Row(
                          mainAxisAlignment: MainAxisAlignment.spaceBetween,
                          children: <Widget>[
                            Text('Business Snapshot', style: AppTypography.headlineSm),
                            EvidenceTierBadge(
                              tier: bi.provenance.dominantTier,
                              languageCode: profile?.preferredLanguage ?? 'en',
                              showTechnicalCode: true,
                            ),
                          ],
                        ),
                        const SizedBox(height: 12),
                        Row(
                          children: <Widget>[
                            Expanded(
                              child: _liveMetricCard(
                                'Revenue',
                                formatInrOrDash(totals.revenueInr),
                                AppColors.primary,
                              ),
                            ),
                            const SizedBox(width: 12),
                            Expanded(
                              child: _liveMetricCard(
                                'Recorded Expenses',
                                formatInrOrDash(totals.recordedExpensesInr),
                                AppColors.textPrimary,
                              ),
                            ),
                          ],
                        ),
                        const SizedBox(height: 12),
                        Row(
                          children: <Widget>[
                            Expanded(
                              child: _liveMetricCard(
                                profitLabel,
                                formatInrOrDash(profitVal),
                                AppColors.primary,
                              ),
                            ),
                            const SizedBox(width: 12),
                            Expanded(
                              child: _liveMetricCard(
                                'Receivables Owed',
                                formatInrOrDash(totals.receivablesOwedInr),
                                AppColors.badgeAmberText,
                              ),
                            ),
                          ],
                        ),
                        const SizedBox(height: 14),
                        LiveMissingWarningsBanner(warnings: bi.missingDataWarnings),
                      ],
                    );
                  },
                ),
                const SizedBox(height: 16),
                OutlinedButton.icon(
                  onPressed: _showRadialAddMenu,
                  icon: const Icon(Icons.add_circle_outline_rounded),
                  label: const Text('Add Transaction or Upload Document'),
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }

  Widget _liveMetricCard(String label, String value, Color valueColor) {
    return Container(
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(
        color: AppColors.surfaceCard,
        borderRadius: BorderRadius.circular(18),
        border: Border.all(color: AppColors.borderCard),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: <Widget>[
          Text(label, style: AppTypography.bodySm),
          const SizedBox(height: 6),
          Text(
            value,
            style: AppTypography.headlineSm.copyWith(
              color: valueColor,
              fontWeight: FontWeight.w700,
            ),
          ),
        ],
      ),
    );
  }
}

class _SparklinePainter extends CustomPainter {
  const _SparklinePainter({required this.color});

  final Color color;

  @override
  void paint(Canvas canvas, Size size) {
    final paint = Paint()
      ..color = color
      ..strokeWidth = 2.5
      ..style = PaintingStyle.stroke
      ..strokeCap = StrokeCap.round
      ..strokeJoin = StrokeJoin.round;

    final path = Path()
      ..moveTo(4, size.height * 0.8)
      ..cubicTo(
        16,
        size.height * 0.75,
        22,
        size.height * 0.6,
        34,
        size.height * 0.625,
      )
      ..cubicTo(
        46,
        size.height * 0.65,
        52,
        size.height * 0.4,
        64,
        size.height * 0.425,
      )
      ..cubicTo(
        74,
        size.height * 0.45,
        82,
        size.height * 0.225,
        size.width - 4,
        size.height * 0.15,
      );

    canvas.drawPath(path, paint);

    final dotPaint = Paint()
      ..color = color
      ..style = PaintingStyle.fill;
    canvas.drawCircle(Offset(size.width - 4, size.height * 0.15), 3, dotPaint);
  }

  @override
  bool shouldRepaint(covariant CustomPainter oldDelegate) => false;
}
