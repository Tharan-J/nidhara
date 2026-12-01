import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../../app/theme/app_spacing.dart';
import '../../../app/theme/theme_extensions.dart';
import '../../../l10n/app_localizations.dart';
import '../../../shared/providers/core_providers.dart';
import '../../../shared/widgets/financial_widgets.dart';
import '../../../shared/widgets/nidhara_common_widgets.dart';
import '../../../shared/widgets/nidhara_scaffold.dart';
import '../../../shared/widgets/status_badges.dart';
import '../domain/notification_item.dart';

/// Screen 19 — Actionable Native-Language Notifications.
class NotificationsScreen extends ConsumerWidget {
  const NotificationsScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l10n = AppLocalizations.of(context);
    final notifications = ref.watch(notificationsProvider);
    final lang = ref.watch(languageProvider);
    final colors = context.nidharaColors;

    return NidharaScaffold(
      appBar: NidharaAppBar(
        title: l10n.notificationsTitle,
        actions: <Widget>[
          TextButton(
            onPressed: () =>
                ref.read(notificationsProvider.notifier).markAllRead(),
            child: const Text('Mark all read'),
          ),
        ],
      ),
      body: notifications.isEmpty
          ? const Padding(
              padding: AppSpacing.screenInsets,
              child: EmptyState(
                icon: Icons.notifications_none_rounded,
                title: 'No updates right now',
                message: 'Reminders and verification updates will appear here.',
              ),
            )
          : ListView.separated(
              padding: AppSpacing.screenInsets,
              itemCount: notifications.length,
              separatorBuilder: (_, _) => const SizedBox(height: AppSpacing.sm),
              itemBuilder: (context, index) {
                final item = notifications[index];
                final StatusTone tone = switch (item.category) {
                  NotificationCategory.clarificationNeeded =>
                    StatusTone.inProgress,
                  NotificationCategory.missingDocument => StatusTone.attention,
                  NotificationCategory.verificationDone => StatusTone.completed,
                  NotificationCategory.schemeUpdate => StatusTone.info,
                  NotificationCategory.recordReminder => StatusTone.neutral,
                };

                return NidharaCard(
                  backgroundColor: item.isRead
                      ? colors.whiteCard
                      : colors.subtleMintSurface,
                  onTap: () {
                    ref.read(notificationsProvider.notifier).markRead(item.id);
                    context.push(item.targetRoute);
                  },
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: <Widget>[
                      Row(
                        children: <Widget>[
                          Expanded(
                            child: Text(
                              item.titleForLanguage(lang.code),
                              style: Theme.of(context).textTheme.titleMedium,
                            ),
                          ),
                          if (!item.isRead)
                            const StatusChip(
                              label: 'New',
                              tone: StatusTone.inProgress,
                            ),
                        ],
                      ),
                      const SizedBox(height: 6),
                      Text(
                        item.bodyForLanguage(lang.code),
                        style: Theme.of(context).textTheme.bodySmall,
                      ),
                      const SizedBox(height: 8),
                      Row(
                        mainAxisAlignment: MainAxisAlignment.spaceBetween,
                        children: <Widget>[
                          Text(
                            item.timeLabel,
                            style: Theme.of(context).textTheme.labelMedium,
                          ),
                          StatusChip(
                            label: item.actionForLanguage(lang.code),
                            tone: tone,
                          ),
                        ],
                      ),
                    ],
                  ),
                );
              },
            ),
    );
  }
}
