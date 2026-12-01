import 'package:flutter/material.dart';
import 'package:go_router/go_router.dart';

import '../../shared/widgets/nidhara_scaffold.dart';

/// State-preserving 4-tab shell hosting Home, Schemes, Documents, and More.
class MainShellScreen extends StatelessWidget {
  const MainShellScreen({super.key, required this.navigationShell});

  final StatefulNavigationShell navigationShell;

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      body: navigationShell,
      bottomNavigationBar: NidharaBottomNav(
        currentIndex: navigationShell.currentIndex,
        onTap: (index) {
          navigationShell.goBranch(
            index,
            initialLocation: index == navigationShell.currentIndex,
          );
        },
      ),
    );
  }
}
