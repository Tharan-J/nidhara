/// Named route paths for all 20 NIDHARA screens and the 4-tab shell.
abstract final class AppRoutes {
  static const String splash = '/splash';
  static const String language = '/language';
  static const String onboarding = '/onboarding';
  static const String auth = '/auth';
  static const String consent = '/consent';

  // 4-tab bottom navigation shell roots
  static const String home = '/home';
  static const String schemes = '/schemes';
  static const String documents = '/documents';
  static const String more = '/more';

  // Primary voice assistant experience
  static const String voiceAssistant = '/voice';

  // Secondary and detail workflows
  static const String businessProfile = '/business-profile';
  static const String dailyLedger = '/ledger';
  static const String documentCapture = '/documents/capture';
  static const String evidenceExplorer = '/evidence';
  static const String evidenceGraph = '/evidence/graph';
  static const String incomeFloor = '/evidence/income-floor';
  static const String creditJourney = '/journey';
  static const String businessReport = '/report';
  static const String applicationApproval = '/report/approval';
  static const String notifications = '/notifications';
  static const String settings = '/settings';

  /// Allowlist of routes that the Voice Action Router may navigate to.
  static const Set<String> voiceNavigableRoutes = <String>{
    home,
    schemes,
    documents,
    more,
    businessProfile,
    dailyLedger,
    documentCapture,
    evidenceExplorer,
    evidenceGraph,
    incomeFloor,
    creditJourney,
    businessReport,
    applicationApproval,
    notifications,
    settings,
    consent,
  };
}
