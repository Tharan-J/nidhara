import 'package:flutter/foundation.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

enum NotificationCategory {
  missingDocument,
  verificationDone,
  clarificationNeeded,
  recordReminder,
  schemeUpdate,
}

@immutable
class NidharaNotification {
  const NidharaNotification({
    required this.id,
    required this.category,
    required this.titleEn,
    required this.titleTa,
    required this.bodyEn,
    required this.bodyTa,
    required this.timeLabel,
    required this.actionLabelEn,
    required this.actionLabelTa,
    required this.targetRoute,
    this.isRead = false,
  });

  final String id;
  final NotificationCategory category;
  final String titleEn;
  final String titleTa;
  final String bodyEn;
  final String bodyTa;
  final String timeLabel;
  final String actionLabelEn;
  final String actionLabelTa;
  final String targetRoute;
  final bool isRead;

  String titleForLanguage(String lang) => lang == 'ta' ? titleTa : titleEn;
  String bodyForLanguage(String lang) => lang == 'ta' ? bodyTa : bodyEn;
  String actionForLanguage(String lang) =>
      lang == 'ta' ? actionLabelTa : actionLabelEn;

  NidharaNotification copyWith({bool? isRead}) {
    return NidharaNotification(
      id: id,
      category: category,
      titleEn: titleEn,
      titleTa: titleTa,
      bodyEn: bodyEn,
      bodyTa: bodyTa,
      timeLabel: timeLabel,
      actionLabelEn: actionLabelEn,
      actionLabelTa: actionLabelTa,
      targetRoute: targetRoute,
      isRead: isRead ?? this.isRead,
    );
  }
}

final notificationsProvider =
    NotifierProvider<NotificationsNotifier, List<NidharaNotification>>(
      NotificationsNotifier.new,
    );

class NotificationsNotifier extends Notifier<List<NidharaNotification>> {
  @override
  List<NidharaNotification> build() {
    return const <NidharaNotification>[];
  }

  void markRead(String id) {
    state = state
        .map((item) => item.id == id ? item.copyWith(isRead: true) : item)
        .toList();
  }

  void markAllRead() {
    state = state.map((item) => item.copyWith(isRead: true)).toList();
  }
}
