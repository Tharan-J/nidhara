// ignore: unused_import
import 'package:intl/intl.dart' as intl;

import 'app_localizations.dart';

// ignore_for_file: type=lint

/// The translations for Hindi (`hi`).
class AppLocalizationsHi extends AppLocalizations {
  AppLocalizationsHi([String locale = 'hi']) : super(locale);

  @override
  String get appName => 'निधारा';

  @override
  String get brandTagline => 'आपका व्यवसाय। हमारा साथ।';

  @override
  String get brandSubTagline => 'सपने देखें। योजना बनाएं। आगे बढ़ें।';

  @override
  String get brandVision =>
      'Made in India. Powered by Indian AI. Speaking the Languages of Bharat.';

  @override
  String get demoModeBadge => 'Demo Scenario • Sample Data';

  @override
  String get navHome => 'होम';

  @override
  String get navSchemes => 'योजनाएं';

  @override
  String get navDocuments => 'दस्तावेज़';

  @override
  String get navMore => 'अधिक';

  @override
  String get speakNow => 'अभी बोलें';

  @override
  String get tapToSpeak => 'अपनी भाषा में बोलने के लिए टैप करें';

  @override
  String get languageTitle => 'अपनी भाषा चुनें';

  @override
  String get languageSubtitle =>
      'जिस भाषा में आप सहज हों, उसी में निधारा से बात करें और पढ़ें।';

  @override
  String get languagePreview => 'आवाज़ सुनें';

  @override
  String get continueAction => 'आगे बढ़ें';

  @override
  String get backAction => 'पीछे';

  @override
  String get cancelAction => 'रद्द करें';

  @override
  String get confirmAction => 'पुष्टि करें';

  @override
  String get saveAction => 'सहेजें';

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
  String get greetingWelcome => 'नमस्ते';

  @override
  String get homePreparationStatus => 'तैयारी की स्थिति';

  @override
  String homePreparationSummary(int completed, int total) {
    return '$completed of $total preparation steps completed';
  }

  @override
  String get homeReadinessDisclaimer =>
      'Measures completed documents and checks — not a loan approval score.';

  @override
  String get homeDeclaredRevenue => 'स्वामी द्वारा बताई गई मासिक बिक्री';

  @override
  String get homeSupportedRevenue => 'दस्तावेज़ों से समर्थित आय';

  @override
  String get homeUploadDocAction => 'बिल / स्टेटमेंट जोड़ें';

  @override
  String get homeRecordSaleAction => 'बिक्री / खर्च दर्ज करें';

  @override
  String get homeNextStepsTitle => 'Recommended Next Steps';

  @override
  String get homeSchemeStatusTitle => 'Scheme Discovery';

  @override
  String get homeViewAll => 'View all';

  @override
  String get voiceTitle => 'निधारा सहायक';

  @override
  String get voiceTypeInstead => 'लिखकर बताएं';

  @override
  String get voiceEndConversation => 'समाप्त करें';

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
  String get schemesTitle => 'सरकारी योजनाएं';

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
  String get documentsTitle => 'व्यवसाय दस्तावेज़';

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
  String get journeyTitle => 'मेरी ऋण तैयारी यात्रा';

  @override
  String get journeySubtitle =>
      'Track each step toward a complete, lender-ready business report.';

  @override
  String get moreTitle => 'अधिक उपकरण';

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
  String get moreBusinessReport => 'आपकी व्यवसाय रिपोर्ट';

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
  String get settingsTitle => 'प्रोफ़ाइल और सेटिंग्स';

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
