import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../app/theme/app_colors.dart';
import '../../app/theme/app_spacing.dart';
import '../../app/theme/theme_extensions.dart';
import '../providers/core_providers.dart';
import 'nidhara_common_widgets.dart';
import 'nidhara_logo_mark.dart';

/// Unified scaffold respecting safe areas, offline banner, and warm cream canvas.
class NidharaScaffold extends ConsumerWidget {
  const NidharaScaffold({
    super.key,
    this.appBar,
    required this.body,
    this.bottomNavigationBar,
    this.floatingActionButton,
    this.backgroundColor,
  });

  final PreferredSizeWidget? appBar;
  final Widget body;
  final Widget? bottomNavigationBar;
  final Widget? floatingActionButton;
  final Color? backgroundColor;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final isOffline = ref.watch(isOfflineProvider);
    final colors = context.nidharaColors;
    return Scaffold(
      backgroundColor: backgroundColor ?? colors.warmCream,
      extendBody: true,
      appBar: appBar,
      bottomNavigationBar: bottomNavigationBar,
      floatingActionButton: floatingActionButton,
      body: SafeArea(
        child: Column(
          children: <Widget>[
            if (isOffline)
              OfflineBanner(
                onRetry: () =>
                    ref.read(isOfflineProvider.notifier).setOffline(false),
              ),
            Expanded(child: body),
          ],
        ),
      ),
    );
  }
}

/// Branded top app bar with accessible back navigation and optional actions.
class NidharaAppBar extends StatelessWidget implements PreferredSizeWidget {
  const NidharaAppBar({
    super.key,
    required this.title,
    this.showLogo = false,
    this.actions,
    this.leading,
  });

  final String title;
  final bool showLogo;
  final List<Widget>? actions;
  final Widget? leading;

  @override
  Size get preferredSize => const Size.fromHeight(kToolbarHeight + 4);

  @override
  Widget build(BuildContext context) {
    final colors = context.nidharaColors;
    return AppBar(
      backgroundColor: colors.warmCream,
      leading: leading,
      titleSpacing: showLogo ? AppSpacing.md : null,
      title: Row(
        children: <Widget>[
          if (showLogo) ...<Widget>[
            const NidharaLogoMark(size: 34),
            const SizedBox(width: AppSpacing.xs),
          ],
          Expanded(child: Text(title, overflow: TextOverflow.ellipsis)),
        ],
      ),
      actions: actions,
    );
  }
}

/// Floating frosted-glass bottom navigation dock strictly reproducing Google Stitch design
/// (`nidhara_agritech_micro_enterprise/DESIGN.md`): 4 tabs (Home, Money, Credit, Profile)
/// and a circular floating mic action button with animated pulse.
class NidharaBottomNav extends StatefulWidget {
  const NidharaBottomNav({
    super.key,
    required this.currentIndex,
    required this.onTap,
    required this.onVoiceTap,
  });

  final int currentIndex;
  final ValueChanged<int> onTap;
  final VoidCallback onVoiceTap;

  @override
  State<NidharaBottomNav> createState() => _NidharaBottomNavState();
}

class _NidharaBottomNavState extends State<NidharaBottomNav>
    with SingleTickerProviderStateMixin {
  late final AnimationController _pulseController;
  late final Animation<double> _pulseScale;
  late final Animation<double> _pulseOpacity;

  @override
  void initState() {
    super.initState();
    _pulseController = AnimationController(
      vsync: this,
      duration: const Duration(milliseconds: 2600),
    )..repeat();

    _pulseScale = Tween<double>(begin: 0.95, end: 1.35).animate(
      CurvedAnimation(parent: _pulseController, curve: Curves.easeOutCubic),
    );

    _pulseOpacity = Tween<double>(begin: 0.45, end: 0.0).animate(
      CurvedAnimation(parent: _pulseController, curve: Curves.easeOutCubic),
    );
  }

  @override
  void dispose() {
    _pulseController.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final navItems = <({IconData icon, String label})>[
      (icon: Icons.home_rounded, label: 'Home'),
      (icon: Icons.account_balance_wallet_rounded, label: 'Money'),
      (icon: Icons.verified_user_rounded, label: 'Credit'),
      (icon: Icons.person_rounded, label: 'Profile'),
    ];

    return SafeArea(
      top: false,
      child: Container(
        color: Colors.transparent,
        padding: const EdgeInsets.fromLTRB(16, 4, 16, 12),
        child: Row(
          children: <Widget>[
            // Floating Frosted Glass Bar
            Expanded(
              child: Container(
                height: 54,
                padding: const EdgeInsets.symmetric(horizontal: 6, vertical: 4),
                decoration: BoxDecoration(
                  color: Colors.white.withValues(alpha: 0.92),
                  borderRadius: BorderRadius.circular(9999),
                  border: Border.all(
                    color: AppColors.cardBorder.withValues(alpha: 0.8),
                  ),
                  boxShadow: const <BoxShadow>[
                    BoxShadow(
                      color: Color(0x120F2A5C),
                      blurRadius: 16,
                      offset: Offset(0, 4),
                    ),
                  ],
                ),
                child: Row(
                  mainAxisAlignment: MainAxisAlignment.spaceAround,
                  children: List<Widget>.generate(navItems.length, (index) {
                    final item = navItems[index];
                    final isSelected = index == widget.currentIndex;

                    return GestureDetector(
                      onTap: () => widget.onTap(index),
                      behavior: HitTestBehavior.opaque,
                      child: AnimatedContainer(
                        duration: const Duration(milliseconds: 200),
                        curve: Curves.easeInOut,
                        padding: EdgeInsets.symmetric(
                          horizontal: isSelected ? 14 : 10,
                          vertical: 6,
                        ),
                        decoration: BoxDecoration(
                          color: isSelected
                              ? AppColors.mintSurface
                              : Colors.transparent,
                          borderRadius: BorderRadius.circular(9999),
                        ),
                        child: Row(
                          mainAxisSize: MainAxisSize.min,
                          children: <Widget>[
                            Icon(
                              item.icon,
                              size: 20,
                              color: isSelected
                                  ? AppColors.primaryContainer
                                  : AppColors.textSecondary,
                            ),
                            if (isSelected) ...<Widget>[
                              const SizedBox(width: 6),
                              Text(
                                item.label,
                                style: const TextStyle(
                                  fontFamily: 'Plus Jakarta Sans',
                                  fontSize: 12,
                                  fontWeight: FontWeight.w700,
                                  color: AppColors.primaryContainer,
                                ),
                              ),
                            ],
                          ],
                        ),
                      ),
                    );
                  }),
                ),
              ),
            ),
            const SizedBox(width: 12),
            // Floating Voice Mic Action Hub with Concentric Pulse Ring
            Stack(
              alignment: Alignment.center,
              children: <Widget>[
                AnimatedBuilder(
                  animation: _pulseController,
                  builder: (context, child) {
                    return Transform.scale(
                      scale: _pulseScale.value,
                      child: Opacity(
                        opacity: _pulseOpacity.value,
                        child: Container(
                          width: 48,
                          height: 48,
                          decoration: const BoxDecoration(
                            color: Color(0x550B5D3B),
                            shape: BoxShape.circle,
                          ),
                        ),
                      ),
                    );
                  },
                ),
                Material(
                  color: AppColors.primaryContainer,
                  shape: const CircleBorder(),
                  elevation: 6,
                  shadowColor: const Color(0x400B5D3B),
                  child: InkWell(
                    onTap: widget.onVoiceTap,
                    customBorder: const CircleBorder(),
                    child: const SizedBox(
                      width: 48,
                      height: 48,
                      child: Icon(
                        Icons.mic_rounded,
                        size: 26,
                        color: Colors.white,
                      ),
                    ),
                  ),
                ),
              ],
            ),
          ],
        ),
      ),
    );
  }
}
