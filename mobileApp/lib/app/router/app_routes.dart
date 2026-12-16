/// Named route paths matching the Google Stitch NIDHARA architecture.
abstract final class AppRoutes {
  static const String splash = '/splash';
  static const String language = '/language';
  static const String onboarding = '/onboarding';
  static const String auth = '/auth';
  static const String consent = '/consent';

  // 4-tab bottom navigation shell roots
  static const String home = '/home';
  static const String money = '/money';
  static const String credit = '/credit';
  static const String settings = '/settings';

  // Primary voice assistant experience
  static const String voiceAssistant = '/voice';

  // Detail workflows matching Google Stitch design export
  static const String businessProfile = '/business-profile';
  static const String moneyHistory = '/history';
  static const String creditJourney = '/journey';
  static const String schemeDetail = '/scheme-detail';

  // Legacy route aliases for backwards-compatibility with Voice Repository & Tests
  static const String journey = creditJourney;
  static const String schemes = schemeDetail;
  static const String documents = creditJourney;
  static const String documentCapture = creditJourney;
  static const String evidenceExplorer = moneyHistory;
  static const String businessReport = businessProfile;
  static const String dailyLedger = moneyHistory;
  static const String notifications = home;
  static const String incomeFloor = moneyHistory;
  static const String evidenceGraph = moneyHistory;
  static const String applicationApproval = schemeDetail;
  static const String more = settings;

  /// Allowlist of routes that the Voice Action Router may navigate to.
  static const Set<String> voiceNavigableRoutes = <String>{
    home,
    money,
    credit,
    settings,
    businessProfile,
    moneyHistory,
    creditJourney,
    schemeDetail,
    consent,
  };
}
