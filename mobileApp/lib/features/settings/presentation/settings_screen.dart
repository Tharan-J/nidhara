import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../../app/router/app_routes.dart';
import '../../../app/theme/app_spacing.dart';
import '../../../l10n/app_localizations.dart';
import '../../../shared/providers/core_providers.dart';
import '../../../shared/widgets/nidhara_common_widgets.dart';
import '../../../shared/widgets/nidhara_scaffold.dart';

/// Screen 20 — Profile, Voice Preferences, Accessibility, Consent & Sign Out.
class SettingsScreen extends ConsumerWidget {
  const SettingsScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l10n = AppLocalizations.of(context);
    final lang = ref.watch(languageProvider);
    final session = ref.watch(appSessionProvider);
    final isOffline = ref.watch(isOfflineProvider);

    return NidharaScaffold(
      appBar: NidharaAppBar(title: l10n.settingsTitle),
      body: ListView(
        padding: AppSpacing.screenInsets,
        children: <Widget>[
          NidharaCard(
            child: Column(
              children: <Widget>[
                ListTile(
                  contentPadding: EdgeInsets.zero,
                  leading: const Icon(Icons.translate_rounded),
                  title: Text(l10n.moreLanguageSettings),
                  subtitle: Text('${lang.nativeName} (${lang.englishName})'),
                  trailing: const Icon(Icons.chevron_right_rounded),
                  onTap: () => context.push(AppRoutes.language),
                ),
                const Divider(),
                ListTile(
                  contentPadding: EdgeInsets.zero,
                  leading: const Icon(Icons.storefront_outlined),
                  title: Text(l10n.moreBusinessProfile),
                  subtitle: Text(session.phoneMasked ?? 'Active Session'),
                  trailing: const Icon(Icons.chevron_right_rounded),
                  onTap: () => context.push(AppRoutes.businessProfile),
                ),
                const Divider(),
                ListTile(
                  contentPadding: EdgeInsets.zero,
                  leading: const Icon(Icons.shield_outlined),
                  title: Text(l10n.moreConsentPrivacy),
                  subtitle: const Text('Review or withdraw permissions'),
                  trailing: const Icon(Icons.chevron_right_rounded),
                  onTap: () => context.push(AppRoutes.consent),
                ),
              ],
            ),
          ),
          const SizedBox(height: AppSpacing.md),
          NidharaCard(
            child: Column(
              children: <Widget>[
                SwitchListTile.adaptive(
                  contentPadding: EdgeInsets.zero,
                  value: session.autoPlayVoiceResponses,
                  onChanged: (val) => ref
                      .read(appSessionProvider.notifier)
                      .setAutoPlayVoice(val),
                  title: const Text('Auto-play assistant replies'),
                  subtitle: const Text('Speak NIDHARA answers aloud'),
                ),
                const Divider(),
                SwitchListTile.adaptive(
                  contentPadding: EdgeInsets.zero,
                  value: session.spokenGuidanceEnabled,
                  onChanged: (val) => ref
                      .read(appSessionProvider.notifier)
                      .setSpokenGuidance(val),
                  title: const Text('Spoken onboarding & screen tips'),
                  subtitle: const Text('Helpful audio hints on forms'),
                ),
                const Divider(),
                SwitchListTile.adaptive(
                  contentPadding: EdgeInsets.zero,
                  value: isOffline,
                  onChanged: (val) =>
                      ref.read(isOfflineProvider.notifier).setOffline(val),
                  title: const Text('Simulate offline mode'),
                  subtitle: const Text(
                    'Test graceful offline banner & fallbacks',
                  ),
                ),
              ],
            ),
          ),
          const SizedBox(height: AppSpacing.lg),
          NidharaSecondaryButton(
            label: l10n.signOutAction,
            icon: Icons.logout_rounded,
            onPressed: () async {
              await ref.read(appSessionProvider.notifier).signOut();
              if (!context.mounted) return;
              context.go(AppRoutes.auth);
            },
          ),
        ],
      ),
    );
  }
}
