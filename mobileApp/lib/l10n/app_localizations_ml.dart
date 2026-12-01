// ignore: unused_import
import 'package:intl/intl.dart' as intl;

import 'app_localizations.dart';

// ignore_for_file: type=lint

/// The translations for Malayalam (`ml`).
class AppLocalizationsMl extends AppLocalizations {
  AppLocalizationsMl([String locale = 'ml']) : super(locale);

  @override
  String get appName => 'നിധാര';

  @override
  String get brandTagline => 'നിങ്ങളുടെ ബിസിനസ്സ്. ഞങ്ങളുടെ പിന്തുണ.';

  @override
  String get brandSubTagline => 'സ്വപ്നം കാണുക. ആസൂത്രണം ചെയ്യുക. വളരുക.';

  @override
  String get brandVision =>
      'Made in India. Powered by Indian AI. Speaking the Languages of Bharat.';

  @override
  String get demoModeBadge => 'Demo Scenario • Sample Data';

  @override
  String get navHome => 'ഹോം';

  @override
  String get navSchemes => 'പദ്ധതികൾ';

  @override
  String get navDocuments => 'രേഖകൾ';

  @override
  String get navMore => 'കൂടുതൽ';

  @override
  String get speakNow => 'ഇപ്പോൾ സംസാരിക്കുക';

  @override
  String get tapToSpeak => 'Tap to speak in your language';

  @override
  String get languageTitle => 'നിങ്ങളുടെ ഭാഷ തിരഞ്ഞെടുക്കുക';

  @override
  String get languageSubtitle =>
      'Speak and read NIDHARA in the language you are most comfortable with.';

  @override
  String get languagePreview => 'Hear preview';

  @override
  String get continueAction => 'തുടരുക';

  @override
  String get backAction => 'തിരികെ';

  @override
  String get cancelAction => 'റദ്ദാക്കുക';

  @override
  String get confirmAction => 'സ്ഥിരീകരിക്കുക';

  @override
  String get saveAction => 'Save';

  @override
  String get retryAction => 'Retry';

  @override
  String get skipForNow => 'Skip for now';

  @override
  String get onboardingTitle1 => 'Organize your business records';

  @override
  String get onboardingBody1 =>
      'NIDHARA turns daily sales, bills, and bank statements into clear financial proof.';

  @override
  String get onboardingTitle2 => 'Speak naturally, no typing needed';

  @override
  String get onboardingBody2 =>
      'Tell NIDHARA about your sales, expenses, or loan needs in Tamil, Hindi, or your native language.';

  @override
  String get onboardingTitle3 => 'Your data stays under your control';

  @override
  String get onboardingBody3 =>
      'Nothing is shared without your explicit consent. NIDHARA prepares you for credit — it does not approve loans.';

  @override
  String get onboardingStart => 'Get Started';

  @override
  String get authTitle => 'Sign in to NIDHARA';

  @override
  String get authSubtitle => 'Enter your mobile number to continue securely.';

  @override
  String get authDemoNotice =>
      'Demo Session: Backend authentication is offline. Enter any 10-digit number and OTP 123456 to test the workflow.';

  @override
  String get mobileNumberLabel => 'Mobile number';

  @override
  String get mobileNumberHint => '10-digit mobile number';

  @override
  String get sendOtp => 'Send OTP';

  @override
  String get enterOtp => 'Enter 6-digit OTP';

  @override
  String get verifyOtp => 'Verify & Continue';

  @override
  String get resendOtp => 'Resend OTP';

  @override
  String get invalidMobileError =>
      'Please enter a valid 10-digit mobile number.';

  @override
  String get invalidOtpError =>
      'Please enter the 6-digit OTP (use 123456 in demo mode).';

  @override
  String get consentTitle => 'Your Permission Matters';

  @override
  String get consentSubtitle =>
      'Choose what NIDHARA can access. You can change or withdraw any permission later.';

  @override
  String get consentRequiredNote =>
      'No permission is pre-selected. NIDHARA only uses what you allow.';

  @override
  String get consentFinancialTitle => 'Business & financial records';

  @override
  String get consentFinancialDesc =>
      'To organize your sales, expenses, and bank entries into structured business proof.';

  @override
  String get consentDocsTitle => 'Bill & document reading';

  @override
  String get consentDocsDesc =>
      'To read uploaded invoices, receipts, and bank statements so you do not have to type them.';

  @override
  String get consentMicTitle => 'Microphone for voice assistant';

  @override
  String get consentMicDesc =>
      'Only active when you tap the microphone to speak with NIDHARA.';

  @override
  String get consentVerifyTitle => 'Record consistency checks';

  @override
  String get consentVerifyDesc =>
      'To highlight missing details, duplicate bills, or transfers needing explanation.';

  @override
  String get consentShareTitle => 'External report sharing';

  @override
  String get consentShareDesc =>
      'Required separately every time you choose to share your report with a lender or scheme portal.';

  @override
  String get consentAcceptContinue => 'Save Permissions & Continue';

  @override
  String get greetingWelcome => 'നമസ്കാരം';

  @override
  String get homePreparationStatus => 'Preparation Readiness';

  @override
  String homePreparationSummary(int completed, int total) {
    return '$completed of $total preparation steps completed';
  }

  @override
  String get homeReadinessDisclaimer =>
      'Measures completed documents and checks — not a loan approval score.';

  @override
  String get homeDeclaredRevenue => 'Owner-declared monthly sales';

  @override
  String get homeSupportedRevenue => 'Income supported by your records';

  @override
  String get homeUploadDocAction => 'Add Bill / Statement';

  @override
  String get homeRecordSaleAction => 'Record Sale / Expense';

  @override
  String get homeNextStepsTitle => 'Recommended Next Steps';

  @override
  String get homeSchemeStatusTitle => 'Scheme Discovery';

  @override
  String get homeViewAll => 'View all';

  @override
  String get voiceTitle => 'NIDHARA Assistant';

  @override
  String get voiceTypeInstead => 'Type instead';

  @override
  String get voiceEndConversation => 'End';

  @override
  String get voiceListening => 'Listening... speak naturally';

  @override
  String get voiceThinking => 'Understanding your request...';

  @override
  String get voiceSpeaking => 'Speaking...';

  @override
  String get voiceIdle => 'Tap the mic or choose a quick prompt below';

  @override
  String get voicePermissionNeeded =>
      'Microphone permission is needed to listen. You can still type below.';

  @override
  String get voiceOffline =>
      'You appear offline. Showing local demo assistant.';

  @override
  String get voiceInputHint => 'Type a message in your language...';

  @override
  String get voiceReplay => 'Replay audio';

  @override
  String get voiceConfirmTitle => 'Please Confirm This Entry';

  @override
  String get voiceDemoBanner =>
      'Scripted Demo AI • Responses simulate Sarvam LLM, Saaras ASR & Bulbul TTS';

  @override
  String get schemesTitle => 'സർക്കാർ പദ്ധതികൾ';

  @override
  String get schemesSubtitle =>
      'Preliminary matches based on your business profile and records. Not a guaranteed approval.';

  @override
  String get schemesSatisfied => 'Requirements satisfied';

  @override
  String get schemesMissing => 'Requirements missing';

  @override
  String get schemesUnverified => 'Needs verification';

  @override
  String get schemesOfficialSource => 'Official source';

  @override
  String get schemesNextAction => 'Recommended next step';

  @override
  String get schemesDisclaimer =>
      'Loan terms, interest rates, and eligibility are governed by official scheme guidelines and participating lenders.';

  @override
  String get documentsTitle => 'ബിസിനസ്സ് രേഖകൾ';

  @override
  String get documentsUploadCta => 'Capture or Upload Document';

  @override
  String get documentsEmpty =>
      'No documents added yet. Add a bill, receipt, or bank statement to build proof.';

  @override
  String get documentsOcrReviewTitle => 'Check Extracted Details';

  @override
  String get documentsOcrNotice =>
      'Reading text from a bill does not verify it automatically. Please confirm details below.';

  @override
  String get journeyTitle => 'എന്റെ വായ്പാ തയ്യാറെടുപ്പ് യാത്ര';

  @override
  String get journeySubtitle =>
      'Track each step toward a complete, lender-ready business report.';

  @override
  String get moreTitle => 'കൂടുതൽ ഉപകരണങ്ങൾ';

  @override
  String get moreBusinessProfile => 'My business';

  @override
  String get moreSalesExpenses => 'Sales and expenses';

  @override
  String get moreFinancialEvidence => 'Checking your records';

  @override
  String get moreEvidenceGraph => 'Understanding your payments';

  @override
  String get moreIncomeFloor => 'Income supported by your records';

  @override
  String get moreCreditJourney => 'My credit journey';

  @override
  String get moreBusinessReport => 'Your Business Report';

  @override
  String get moreConsentPrivacy => 'Consent and privacy';

  @override
  String get moreLanguageSettings => 'Language settings';

  @override
  String get moreNotifications => 'Notifications';

  @override
  String get moreHelpSupport => 'Help and support';

  @override
  String get evidenceExplorerTitle => 'Checking Your Records';

  @override
  String get evidenceSummaryNote =>
      'Estimated activity is never mixed with income proven by verified records.';

  @override
  String get evidenceDeclaredLabel => 'Owner-declared sales';

  @override
  String get evidenceSupportedLabel => 'Income supported by records';

  @override
  String get evidenceUnderReviewLabel => 'Claims under review';

  @override
  String get evidenceUnsupportedLabel => 'Unsupported claims';

  @override
  String get evidenceExcludedLabel => 'Excluded non-business transfers';

  @override
  String get evidenceEstimatedRangeLabel => 'Estimated cash activity range';

  @override
  String get evidenceTechnicalView => 'Detailed view';

  @override
  String get evidenceSimpleView => 'Simple view';

  @override
  String get reportTitle => 'Your Business Report';

  @override
  String get reportSubtitle => 'Summary prepared for formal credit readiness.';

  @override
  String get reportShareReview => 'Review & Approve Sharing';

  @override
  String get approvalTitle => 'Review Before Sharing';

  @override
  String get approvalWarning =>
      'Nothing is submitted until you confirm. NIDHARA does not issue or approve loans.';

  @override
  String get approvalConfirmButton => 'Approve Report Preparation';

  @override
  String get notificationsTitle => 'Notifications';

  @override
  String get settingsTitle => 'Profile & Settings';

  @override
  String get signOutAction => 'Sign out';

  @override
  String get offlineBannerText =>
      'Offline mode: Changes stay on this device until connected.';

  @override
  String get agentTimelineTitle => 'How NIDHARA is helping';

  @override
  String get agentTimelineDemoTag => 'Simulated activity';
}
