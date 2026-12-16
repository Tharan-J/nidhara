import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../shared/providers/core_providers.dart';
import '../../shared/widgets/nidhara_scaffold.dart';
import 'app_routes.dart';

/// State-preserving 4-tab shell hosting Home, Money, Credit, and Business Profile
/// with an absolute floating Voice Assistant hub and nav dock directly on top of the plain background stack.
class MainShellScreen extends ConsumerWidget {
  const MainShellScreen({super.key, required this.navigationShell});

  final StatefulNavigationShell navigationShell;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    return Scaffold(
      backgroundColor: const Color(0xFFFBF9F4),
      body: Stack(
        children: <Widget>[
          // Page Content Stack filling screen
          Positioned.fill(child: navigationShell),

          // Floating Navbar & Mic Action Hub Overlay
          Positioned(
            left: 0,
            right: 0,
            bottom: 0,
            child: NidharaBottomNav(
              currentIndex: navigationShell.currentIndex,
              onTap: (index) {
                if (index != navigationShell.currentIndex) {
                  ref.read(tabVisitProvider.notifier).recordVisit(index);
                }
                navigationShell.goBranch(
                  index,
                  initialLocation: index == navigationShell.currentIndex,
                );
              },
              onVoiceTap: () {
                context.push(AppRoutes.voiceAssistant);
              },
            ),
          ),
        ],
      ),
    );
  }
}
