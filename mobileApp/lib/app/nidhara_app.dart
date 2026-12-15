import 'package:flutter/material.dart';
import 'package:flutter_localizations/flutter_localizations.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../l10n/app_localizations.dart';
import '../shared/providers/core_providers.dart';
import 'router/app_router.dart';
import 'theme/app_theme.dart';

/// Root MaterialApp.router configured with Riverpod, GoRouter,
/// centralized Material 3 NIDHARA theme, and 7-language localization.
class NidharaApp extends ConsumerStatefulWidget {
  const NidharaApp({super.key});

  @override
  ConsumerState<NidharaApp> createState() => _NidharaAppState();
}

class _NidharaAppState extends ConsumerState<NidharaApp> {
  @override
  void initState() {
    super.initState();
    Future<void>.microtask(
      () => ref.read(appSessionProvider.notifier).initialize(),
    );
  }

  @override
  Widget build(BuildContext context) {
    final activeLanguage = ref.watch(languageProvider);
    final router = ref.watch(appRouterProvider);

    return MaterialApp.router(
      title: 'NIDHARA',
      debugShowCheckedModeBanner: false,
      theme: AppTheme.light(languageCode: activeLanguage.code),
      locale: activeLanguage.locale,
      supportedLocales: AppLocalizations.supportedLocales,
      localizationsDelegates: const <LocalizationsDelegate<dynamic>>[
        AppLocalizations.delegate,
        GlobalMaterialLocalizations.delegate,
        GlobalWidgetsLocalizations.delegate,
        GlobalCupertinoLocalizations.delegate,
      ],
      routerConfig: router,
    );
  }
}
