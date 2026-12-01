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
    return const <NidharaNotification>[
      NidharaNotification(
        id: 'not-1',
        category: NotificationCategory.clarificationNeeded,
        titleEn: 'Clarify 1 bank transfer (₹6,000)',
        titleTa: 'ஒரு வங்கிப் பரிமாற்றத்திற்கு விளக்கம் தேவை (₹6,000)',
        bodyEn: 'A transfer from a family account needs a short note before it can count toward your supported income.',
        bodyTa: 'குடும்பக் கணக்கிலிருந்து வந்த ₹6,000 தொழில் வருமானமா என்பதை உறுதிப்படுத்த சிறு குறிப்பு தேவை.',
        timeLabel: 'Today, 4:20 PM',
        actionLabelEn: 'Review record',
        actionLabelTa: 'பதிவைச் சரிபார்',
        targetRoute: '/evidence',
      ),
      NidharaNotification(
        id: 'not-2',
        category: NotificationCategory.missingDocument,
        titleEn: 'Confirm details on School Uniform Bill #104',
        titleTa: 'பள்ளி சீருடை பில் #104 விவரங்களை உறுதிப்படுத்தவும்',
        bodyEn: 'Text was read from your invoice. Confirm customer details to strengthen your business proof.',
        bodyTa: 'ரசீது விவரங்கள் படிக்கப்பட்டுள்ளன. வாடிக்கையாளர் விவரத்தை உறுதிப்படுத்தவும்.',
        timeLabel: 'Yesterday',
        actionLabelEn: 'Open documents',
        actionLabelTa: 'ஆவணங்களைத் திற',
        targetRoute: '/documents',
      ),
      NidharaNotification(
        id: 'not-3',
        category: NotificationCategory.verificationDone,
        titleEn: 'Indian Bank statement processed',
        titleTa: 'வங்கி அறிக்கை சரிபார்க்கப்பட்டது',
        bodyEn: '₹14,500 in bridal order UPI instalments were matched and linked to Order #98.',
        bodyTa:
            'மணப்பெண் ஆடை ஆர்டர் #98-க்கான ₹14,500 UPI தவணைகள் இணைக்கப்பட்டன.',
        timeLabel: '2 days ago',
        actionLabelEn: 'View income proof',
        actionLabelTa: 'வருமான ஆதாரத்தைப் பார்',
        targetRoute: '/evidence/income-floor',
        isRead: true,
      ),
      NidharaNotification(
        id: 'not-4',
        category: NotificationCategory.schemeUpdate,
        titleEn: 'Preliminary PMMY MUDRA checklist updated',
        titleTa: 'PMMY MUDRA ஆரம்பத் தகுதிப் பட்டியல் புதுப்பிக்கப்பட்டது',
        bodyEn: 'Adding an industrial sewing machine quotation completes your MUDRA Kishore preparation checklist.',
        bodyTa: 'தையல் இயந்திர விலைப்பட்டியல் சேர்த்தால் MUDRA தயாரிப்புப் பட்டியல் முழுமையடையும்.',
        timeLabel: '3 days ago',
        actionLabelEn: 'View schemes',
        actionLabelTa: 'திட்டங்களைப் பார்',
        targetRoute: '/schemes',
        isRead: true,
      ),
    ];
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
