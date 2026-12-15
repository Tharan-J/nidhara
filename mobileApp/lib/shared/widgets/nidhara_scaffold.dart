import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../app/theme/app_motion.dart';
import '../../app/theme/app_radius.dart';
import '../../app/theme/app_spacing.dart';
import '../../app/theme/theme_extensions.dart';
import '../../l10n/app_localizations.dart';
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

/// 5-destination bottom navigation bar with central elevated prominent microphone.
class NidharaBottomNav extends StatelessWidget {
  const NidharaBottomNav({
    super.key,
    required this.currentIndex,
    required this.onTap,
  });

  final int currentIndex;
  final ValueChanged<int> onTap;

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context);
    final colors = context.nidharaColors;

    final items = <({
      IconData icon,
      IconData activeIcon,
      String label,
      bool isCenterMic,
    })>[
      (
        icon: Icons.home_outlined,
        activeIcon: Icons.home_rounded,
        label: l10n.navHome,
        isCenterMic: false,
      ),
      (
        icon: Icons.account_balance_outlined,
        activeIcon: Icons.account_balance_rounded,
        label: l10n.navSchemes,
        isCenterMic: false,
      ),
      (
        icon: Icons.mic_rounded,
        activeIcon: Icons.mic_rounded,
        label: 'Intake Agent',
        isCenterMic: true,
      ),
      (
        icon: Icons.folder_copy_outlined,
        activeIcon: Icons.folder_copy_rounded,
        label: l10n.navDocuments,
        isCenterMic: false,
      ),
      (
        icon: Icons.alt_route_outlined,
        activeIcon: Icons.alt_route_rounded,
        label: 'Credit Journey',
        isCenterMic: false,
      ),
    ];

    return Container(
      decoration: BoxDecoration(
        color: colors.whiteCard,
        border: Border(top: BorderSide(color: colors.cardBorder)),
        boxShadow: const <BoxShadow>[
          BoxShadow(
            color: Color(0x0C0B5D3B),
            blurRadius: 12,
            offset: Offset(0, -3),
          ),
        ],
      ),
      child: SafeArea(
        top: false,
        child: SizedBox(
          height: AppSpacing.bottomNavHeight + 4,
          child: Row(
            children: List<Widget>.generate(items.length, (index) {
              final item = items[index];
              final selected = index == currentIndex;

              if (item.isCenterMic) {
                return Expanded(
                  child: Semantics(
                    selected: selected,
                    button: true,
                    label: item.label,
                    child: InkWell(
                      onTap: () => onTap(index),
                      child: Column(
                        mainAxisAlignment: MainAxisAlignment.center,
                        children: <Widget>[
                          Container(
                            width: 46,
                            height: 46,
                            decoration: BoxDecoration(
                              color: colors.forestGreen,
                              shape: BoxShape.circle,
                              boxShadow: <BoxShadow>[
                                BoxShadow(
                                  color: colors.forestGreen.withValues(alpha: 0.35),
                                  blurRadius: 10,
                                  offset: const Offset(0, 3),
                                ),
                              ],
                            ),
                            child: const Icon(
                              Icons.mic_rounded,
                              size: 26,
                              color: Colors.white,
                            ),
                          ),
                        ],
                      ),
                    ),
                  ),
                );
              }

              return Expanded(
                child: Semantics(
                  selected: selected,
                  button: true,
                  label: item.label,
                  child: InkWell(
                    onTap: () => onTap(index),
                    child: AnimatedContainer(
                      duration: AppMotion.resolveDuration(
                        context,
                        AppMotion.smallTransition,
                      ),
                      padding: const EdgeInsets.symmetric(vertical: 6),
                      child: Column(
                        mainAxisAlignment: MainAxisAlignment.center,
                        children: <Widget>[
                          AnimatedContainer(
                            duration: AppMotion.resolveDuration(
                              context,
                              AppMotion.smallTransition,
                            ),
                            width: selected ? 24 : 0,
                            height: 3,
                            margin: const EdgeInsets.only(bottom: 4),
                            decoration: BoxDecoration(
                              color: selected
                                  ? colors.forestGreen
                                  : Colors.transparent,
                              borderRadius: AppRadius.pillRadius,
                            ),
                          ),
                          Icon(
                            selected ? item.activeIcon : item.icon,
                            size: 22,
                            color: selected
                                ? colors.forestGreen
                                : colors.secondaryText,
                          ),
                          const SizedBox(height: 2),
                          Text(
                            item.label,
                            maxLines: 1,
                            overflow: TextOverflow.ellipsis,
                            style: Theme.of(context).textTheme.labelMedium
                                ?.copyWith(
                                  fontSize: 11,
                                  color: selected
                                      ? colors.forestGreen
                                      : colors.secondaryText,
                                  fontWeight: selected
                                      ? FontWeight.w700
                                      : FontWeight.w500,
                                ),
                          ),
                        ],
                      ),
                    ),
                  ),
                ),
              );
            }),
          ),
        ),
      ),
    );
  }
}
