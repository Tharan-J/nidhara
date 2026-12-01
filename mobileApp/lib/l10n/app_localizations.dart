import 'dart:async';

import 'package:flutter/foundation.dart';
import 'package:flutter/widgets.dart';
import 'package:flutter_localizations/flutter_localizations.dart';
import 'package:intl/intl.dart' as intl;

import 'app_localizations_en.dart';
import 'app_localizations_hi.dart';
import 'app_localizations_kn.dart';
import 'app_localizations_ml.dart';
import 'app_localizations_mr.dart';
import 'app_localizations_ta.dart';
import 'app_localizations_te.dart';

// ignore_for_file: type=lint

/// Callers can lookup localized strings with an instance of AppLocalizations
/// returned by `AppLocalizations.of(context)`.
///
/// Applications need to include `AppLocalizations.delegate()` in their app's
/// `localizationDelegates` list, and the locales they support in the app's
/// `supportedLocales` list. For example:
///
/// ```dart
/// import 'l10n/app_localizations.dart';
///
/// return MaterialApp(
///   localizationsDelegates: AppLocalizations.localizationsDelegates,
///   supportedLocales: AppLocalizations.supportedLocales,
///   home: MyApplicationHome(),
/// );
/// ```
///
/// ## Update pubspec.yaml
///
/// Please make sure to update your pubspec.yaml to include the following
/// packages:
///
/// ```yaml
/// dependencies:
///   # Internationalization support.
///   flutter_localizations:
///     sdk: flutter
///   intl: any # Use the pinned version from flutter_localizations
///
///   # Rest of dependencies
/// ```
///
/// ## iOS Applications
///
/// iOS applications define key application metadata, including supported
/// locales, in an Info.plist file that is built into the application bundle.
/// To configure the locales supported by your app, you’ll need to edit this
/// file.
///
/// First, open your project’s ios/Runner.xcworkspace Xcode workspace file.
/// Then, in the Project Navigator, open the Info.plist file under the Runner
/// project’s Runner folder.
///
/// Next, select the Information Property List item, select Add Item from the
/// Editor menu, then select Localizations from the pop-up menu.
///
/// Select and expand the newly-created Localizations item then, for each
/// locale your application supports, add a new item and select the locale
/// you wish to add from the pop-up menu in the Value field. This list should
/// be consistent with the languages listed in the AppLocalizations.supportedLocales
/// property.
abstract class AppLocalizations {
  AppLocalizations(String locale)
    : localeName = intl.Intl.canonicalizedLocale(locale.toString());

  final String localeName;

  static AppLocalizations of(BuildContext context) {
    return Localizations.of<AppLocalizations>(context, AppLocalizations)!;
  }

  static const LocalizationsDelegate<AppLocalizations> delegate =
      _AppLocalizationsDelegate();

  /// A list of this localizations delegate along with the default localizations
  /// delegates.
  ///
  /// Returns a list of localizations delegates containing this delegate along with
  /// GlobalMaterialLocalizations.delegate, GlobalCupertinoLocalizations.delegate,
  /// and GlobalWidgetsLocalizations.delegate.
  ///
  /// Additional delegates can be added by appending to this list in
  /// MaterialApp. This list does not have to be used at all if a custom list
  /// of delegates is preferred or required.
  static const List<LocalizationsDelegate<dynamic>> localizationsDelegates =
      <LocalizationsDelegate<dynamic>>[
        delegate,
        GlobalMaterialLocalizations.delegate,
        GlobalCupertinoLocalizations.delegate,
        GlobalWidgetsLocalizations.delegate,
      ];

  /// A list of this localizations delegate's supported locales.
  static const List<Locale> supportedLocales = <Locale>[
    Locale('en'),
    Locale('hi'),
    Locale('kn'),
    Locale('ml'),
    Locale('mr'),
    Locale('ta'),
    Locale('te'),
  ];

  /// No description provided for @appName.
  ///
  /// In en, this message translates to:
  /// **'NIDHARA'**
  String get appName;

  /// No description provided for @brandTagline.
  ///
  /// In en, this message translates to:
  /// **'Your Business. Our Support.'**
  String get brandTagline;

  /// No description provided for @brandSubTagline.
  ///
  /// In en, this message translates to:
  /// **'Dream. Plan. Grow.'**
  String get brandSubTagline;

  /// No description provided for @brandVision.
  ///
  /// In en, this message translates to:
  /// **'Made in India. Powered by Indian AI. Speaking the Languages of Bharat.'**
  String get brandVision;

  /// No description provided for @demoModeBadge.
  ///
  /// In en, this message translates to:
  /// **'Demo Scenario • Sample Data'**
  String get demoModeBadge;

  /// No description provided for @navHome.
  ///
  /// In en, this message translates to:
  /// **'Home'**
  String get navHome;

  /// No description provided for @navSchemes.
  ///
  /// In en, this message translates to:
  /// **'Schemes'**
  String get navSchemes;

  /// No description provided for @navDocuments.
  ///
  /// In en, this message translates to:
  /// **'Documents'**
  String get navDocuments;

  /// No description provided for @navMore.
  ///
  /// In en, this message translates to:
  /// **'More'**
  String get navMore;

  /// No description provided for @speakNow.
  ///
  /// In en, this message translates to:
  /// **'Speak Now'**
  String get speakNow;

  /// No description provided for @tapToSpeak.
  ///
  /// In en, this message translates to:
  /// **'Tap to speak in your language'**
  String get tapToSpeak;

  /// No description provided for @languageTitle.
  ///
  /// In en, this message translates to:
  /// **'Choose Your Language'**
  String get languageTitle;

  /// No description provided for @languageSubtitle.
  ///
  /// In en, this message translates to:
  /// **'Speak and read NIDHARA in the language you are most comfortable with.'**
  String get languageSubtitle;

  /// No description provided for @languagePreview.
  ///
  /// In en, this message translates to:
  /// **'Hear preview'**
  String get languagePreview;

  /// No description provided for @continueAction.
  ///
  /// In en, this message translates to:
  /// **'Continue'**
  String get continueAction;

  /// No description provided for @backAction.
  ///
  /// In en, this message translates to:
  /// **'Back'**
  String get backAction;

  /// No description provided for @cancelAction.
  ///
  /// In en, this message translates to:
  /// **'Cancel'**
  String get cancelAction;

  /// No description provided for @confirmAction.
  ///
  /// In en, this message translates to:
  /// **'Confirm'**
  String get confirmAction;

  /// No description provided for @saveAction.
  ///
  /// In en, this message translates to:
  /// **'Save'**
  String get saveAction;

  /// No description provided for @retryAction.
  ///
  /// In en, this message translates to:
  /// **'Retry'**
  String get retryAction;

  /// No description provided for @skipForNow.
  ///
  /// In en, this message translates to:
  /// **'Skip for now'**
  String get skipForNow;

  /// No description provided for @onboardingTitle1.
  ///
  /// In en, this message translates to:
  /// **'Organize your business records'**
  String get onboardingTitle1;

  /// No description provided for @onboardingBody1.
  ///
  /// In en, this message translates to:
  /// **'NIDHARA turns daily sales, bills, and bank statements into clear financial proof.'**
  String get onboardingBody1;

  /// No description provided for @onboardingTitle2.
  ///
  /// In en, this message translates to:
  /// **'Speak naturally, no typing needed'**
  String get onboardingTitle2;

  /// No description provided for @onboardingBody2.
  ///
  /// In en, this message translates to:
  /// **'Tell NIDHARA about your sales, expenses, or loan needs in Tamil, Hindi, or your native language.'**
  String get onboardingBody2;

  /// No description provided for @onboardingTitle3.
  ///
  /// In en, this message translates to:
  /// **'Your data stays under your control'**
  String get onboardingTitle3;

  /// No description provided for @onboardingBody3.
  ///
  /// In en, this message translates to:
  /// **'Nothing is shared without your explicit consent. NIDHARA prepares you for credit — it does not approve loans.'**
  String get onboardingBody3;

  /// No description provided for @onboardingStart.
  ///
  /// In en, this message translates to:
  /// **'Get Started'**
  String get onboardingStart;

  /// No description provided for @authTitle.
  ///
  /// In en, this message translates to:
  /// **'Sign in to NIDHARA'**
  String get authTitle;

  /// No description provided for @authSubtitle.
  ///
  /// In en, this message translates to:
  /// **'Enter your mobile number to continue securely.'**
  String get authSubtitle;

  /// No description provided for @authDemoNotice.
  ///
  /// In en, this message translates to:
  /// **'Demo Session: Backend authentication is offline. Enter any 10-digit number and OTP 123456 to test the workflow.'**
  String get authDemoNotice;

  /// No description provided for @mobileNumberLabel.
  ///
  /// In en, this message translates to:
  /// **'Mobile number'**
  String get mobileNumberLabel;

  /// No description provided for @mobileNumberHint.
  ///
  /// In en, this message translates to:
  /// **'10-digit mobile number'**
  String get mobileNumberHint;

  /// No description provided for @sendOtp.
  ///
  /// In en, this message translates to:
  /// **'Send OTP'**
  String get sendOtp;

  /// No description provided for @enterOtp.
  ///
  /// In en, this message translates to:
  /// **'Enter 6-digit OTP'**
  String get enterOtp;

  /// No description provided for @verifyOtp.
  ///
  /// In en, this message translates to:
  /// **'Verify & Continue'**
  String get verifyOtp;

  /// No description provided for @resendOtp.
  ///
  /// In en, this message translates to:
  /// **'Resend OTP'**
  String get resendOtp;

  /// No description provided for @invalidMobileError.
  ///
  /// In en, this message translates to:
  /// **'Please enter a valid 10-digit mobile number.'**
  String get invalidMobileError;

  /// No description provided for @invalidOtpError.
  ///
  /// In en, this message translates to:
  /// **'Please enter the 6-digit OTP (use 123456 in demo mode).'**
  String get invalidOtpError;

  /// No description provided for @consentTitle.
  ///
  /// In en, this message translates to:
  /// **'Your Permission Matters'**
  String get consentTitle;

  /// No description provided for @consentSubtitle.
  ///
  /// In en, this message translates to:
  /// **'Choose what NIDHARA can access. You can change or withdraw any permission later.'**
  String get consentSubtitle;

  /// No description provided for @consentRequiredNote.
  ///
  /// In en, this message translates to:
  /// **'No permission is pre-selected. NIDHARA only uses what you allow.'**
  String get consentRequiredNote;

  /// No description provided for @consentFinancialTitle.
  ///
  /// In en, this message translates to:
  /// **'Business & financial records'**
  String get consentFinancialTitle;

  /// No description provided for @consentFinancialDesc.
  ///
  /// In en, this message translates to:
  /// **'To organize your sales, expenses, and bank entries into structured business proof.'**
  String get consentFinancialDesc;

  /// No description provided for @consentDocsTitle.
  ///
  /// In en, this message translates to:
  /// **'Bill & document reading'**
  String get consentDocsTitle;

  /// No description provided for @consentDocsDesc.
  ///
  /// In en, this message translates to:
  /// **'To read uploaded invoices, receipts, and bank statements so you do not have to type them.'**
  String get consentDocsDesc;

  /// No description provided for @consentMicTitle.
  ///
  /// In en, this message translates to:
  /// **'Microphone for voice assistant'**
  String get consentMicTitle;

  /// No description provided for @consentMicDesc.
  ///
  /// In en, this message translates to:
  /// **'Only active when you tap the microphone to speak with NIDHARA.'**
  String get consentMicDesc;

  /// No description provided for @consentVerifyTitle.
  ///
  /// In en, this message translates to:
  /// **'Record consistency checks'**
  String get consentVerifyTitle;

  /// No description provided for @consentVerifyDesc.
  ///
  /// In en, this message translates to:
  /// **'To highlight missing details, duplicate bills, or transfers needing explanation.'**
  String get consentVerifyDesc;

  /// No description provided for @consentShareTitle.
  ///
  /// In en, this message translates to:
  /// **'External report sharing'**
  String get consentShareTitle;

  /// No description provided for @consentShareDesc.
  ///
  /// In en, this message translates to:
  /// **'Required separately every time you choose to share your report with a lender or scheme portal.'**
  String get consentShareDesc;

  /// No description provided for @consentAcceptContinue.
  ///
  /// In en, this message translates to:
  /// **'Save Permissions & Continue'**
  String get consentAcceptContinue;

  /// No description provided for @greetingWelcome.
  ///
  /// In en, this message translates to:
  /// **'Vanakkam'**
  String get greetingWelcome;

  /// No description provided for @homePreparationStatus.
  ///
  /// In en, this message translates to:
  /// **'Preparation Readiness'**
  String get homePreparationStatus;

  /// No description provided for @homePreparationSummary.
  ///
  /// In en, this message translates to:
  /// **'{completed} of {total} preparation steps completed'**
  String homePreparationSummary(int completed, int total);

  /// No description provided for @homeReadinessDisclaimer.
  ///
  /// In en, this message translates to:
  /// **'Measures completed documents and checks — not a loan approval score.'**
  String get homeReadinessDisclaimer;

  /// No description provided for @homeDeclaredRevenue.
  ///
  /// In en, this message translates to:
  /// **'Owner-declared monthly sales'**
  String get homeDeclaredRevenue;

  /// No description provided for @homeSupportedRevenue.
  ///
  /// In en, this message translates to:
  /// **'Income supported by your records'**
  String get homeSupportedRevenue;

  /// No description provided for @homeUploadDocAction.
  ///
  /// In en, this message translates to:
  /// **'Add Bill / Statement'**
  String get homeUploadDocAction;

  /// No description provided for @homeRecordSaleAction.
  ///
  /// In en, this message translates to:
  /// **'Record Sale / Expense'**
  String get homeRecordSaleAction;

  /// No description provided for @homeNextStepsTitle.
  ///
  /// In en, this message translates to:
  /// **'Recommended Next Steps'**
  String get homeNextStepsTitle;

  /// No description provided for @homeSchemeStatusTitle.
  ///
  /// In en, this message translates to:
  /// **'Scheme Discovery'**
  String get homeSchemeStatusTitle;

  /// No description provided for @homeViewAll.
  ///
  /// In en, this message translates to:
  /// **'View all'**
  String get homeViewAll;

  /// No description provided for @voiceTitle.
  ///
  /// In en, this message translates to:
  /// **'NIDHARA Assistant'**
  String get voiceTitle;

  /// No description provided for @voiceTypeInstead.
  ///
  /// In en, this message translates to:
  /// **'Type instead'**
  String get voiceTypeInstead;

  /// No description provided for @voiceEndConversation.
  ///
  /// In en, this message translates to:
  /// **'End'**
  String get voiceEndConversation;

  /// No description provided for @voiceListening.
  ///
  /// In en, this message translates to:
  /// **'Listening... speak naturally'**
  String get voiceListening;

  /// No description provided for @voiceThinking.
  ///
  /// In en, this message translates to:
  /// **'Understanding your request...'**
  String get voiceThinking;

  /// No description provided for @voiceSpeaking.
  ///
  /// In en, this message translates to:
  /// **'Speaking...'**
  String get voiceSpeaking;

  /// No description provided for @voiceIdle.
  ///
  /// In en, this message translates to:
  /// **'Tap the mic or choose a quick prompt below'**
  String get voiceIdle;

  /// No description provided for @voicePermissionNeeded.
  ///
  /// In en, this message translates to:
  /// **'Microphone permission is needed to listen. You can still type below.'**
  String get voicePermissionNeeded;

  /// No description provided for @voiceOffline.
  ///
  /// In en, this message translates to:
  /// **'You appear offline. Showing local demo assistant.'**
  String get voiceOffline;

  /// No description provided for @voiceInputHint.
  ///
  /// In en, this message translates to:
  /// **'Type a message in your language...'**
  String get voiceInputHint;

  /// No description provided for @voiceReplay.
  ///
  /// In en, this message translates to:
  /// **'Replay audio'**
  String get voiceReplay;

  /// No description provided for @voiceConfirmTitle.
  ///
  /// In en, this message translates to:
  /// **'Please Confirm This Entry'**
  String get voiceConfirmTitle;

  /// No description provided for @voiceDemoBanner.
  ///
  /// In en, this message translates to:
  /// **'Scripted Demo AI • Responses simulate Sarvam LLM, Saaras ASR & Bulbul TTS'**
  String get voiceDemoBanner;

  /// No description provided for @schemesTitle.
  ///
  /// In en, this message translates to:
  /// **'Government Schemes'**
  String get schemesTitle;

  /// No description provided for @schemesSubtitle.
  ///
  /// In en, this message translates to:
  /// **'Preliminary matches based on your business profile and records. Not a guaranteed approval.'**
  String get schemesSubtitle;

  /// No description provided for @schemesSatisfied.
  ///
  /// In en, this message translates to:
  /// **'Requirements satisfied'**
  String get schemesSatisfied;

  /// No description provided for @schemesMissing.
  ///
  /// In en, this message translates to:
  /// **'Requirements missing'**
  String get schemesMissing;

  /// No description provided for @schemesUnverified.
  ///
  /// In en, this message translates to:
  /// **'Needs verification'**
  String get schemesUnverified;

  /// No description provided for @schemesOfficialSource.
  ///
  /// In en, this message translates to:
  /// **'Official source'**
  String get schemesOfficialSource;

  /// No description provided for @schemesNextAction.
  ///
  /// In en, this message translates to:
  /// **'Recommended next step'**
  String get schemesNextAction;

  /// No description provided for @schemesDisclaimer.
  ///
  /// In en, this message translates to:
  /// **'Loan terms, interest rates, and eligibility are governed by official scheme guidelines and participating lenders.'**
  String get schemesDisclaimer;

  /// No description provided for @documentsTitle.
  ///
  /// In en, this message translates to:
  /// **'Business Documents'**
  String get documentsTitle;

  /// No description provided for @documentsUploadCta.
  ///
  /// In en, this message translates to:
  /// **'Capture or Upload Document'**
  String get documentsUploadCta;

  /// No description provided for @documentsEmpty.
  ///
  /// In en, this message translates to:
  /// **'No documents added yet. Add a bill, receipt, or bank statement to build proof.'**
  String get documentsEmpty;

  /// No description provided for @documentsOcrReviewTitle.
  ///
  /// In en, this message translates to:
  /// **'Check Extracted Details'**
  String get documentsOcrReviewTitle;

  /// No description provided for @documentsOcrNotice.
  ///
  /// In en, this message translates to:
  /// **'Reading text from a bill does not verify it automatically. Please confirm details below.'**
  String get documentsOcrNotice;

  /// No description provided for @journeyTitle.
  ///
  /// In en, this message translates to:
  /// **'My Credit Journey'**
  String get journeyTitle;

  /// No description provided for @journeySubtitle.
  ///
  /// In en, this message translates to:
  /// **'Track each step toward a complete, lender-ready business report.'**
  String get journeySubtitle;

  /// No description provided for @moreTitle.
  ///
  /// In en, this message translates to:
  /// **'More & Tools'**
  String get moreTitle;

  /// No description provided for @moreBusinessProfile.
  ///
  /// In en, this message translates to:
  /// **'My business'**
  String get moreBusinessProfile;

  /// No description provided for @moreSalesExpenses.
  ///
  /// In en, this message translates to:
  /// **'Sales and expenses'**
  String get moreSalesExpenses;

  /// No description provided for @moreFinancialEvidence.
  ///
  /// In en, this message translates to:
  /// **'Checking your records'**
  String get moreFinancialEvidence;

  /// No description provided for @moreEvidenceGraph.
  ///
  /// In en, this message translates to:
  /// **'Understanding your payments'**
  String get moreEvidenceGraph;

  /// No description provided for @moreIncomeFloor.
  ///
  /// In en, this message translates to:
  /// **'Income supported by your records'**
  String get moreIncomeFloor;

  /// No description provided for @moreCreditJourney.
  ///
  /// In en, this message translates to:
  /// **'My credit journey'**
  String get moreCreditJourney;

  /// No description provided for @moreBusinessReport.
  ///
  /// In en, this message translates to:
  /// **'Your Business Report'**
  String get moreBusinessReport;

  /// No description provided for @moreConsentPrivacy.
  ///
  /// In en, this message translates to:
  /// **'Consent and privacy'**
  String get moreConsentPrivacy;

  /// No description provided for @moreLanguageSettings.
  ///
  /// In en, this message translates to:
  /// **'Language settings'**
  String get moreLanguageSettings;

  /// No description provided for @moreNotifications.
  ///
  /// In en, this message translates to:
  /// **'Notifications'**
  String get moreNotifications;

  /// No description provided for @moreHelpSupport.
  ///
  /// In en, this message translates to:
  /// **'Help and support'**
  String get moreHelpSupport;

  /// No description provided for @evidenceExplorerTitle.
  ///
  /// In en, this message translates to:
  /// **'Checking Your Records'**
  String get evidenceExplorerTitle;

  /// No description provided for @evidenceSummaryNote.
  ///
  /// In en, this message translates to:
  /// **'Estimated activity is never mixed with income proven by verified records.'**
  String get evidenceSummaryNote;

  /// No description provided for @evidenceDeclaredLabel.
  ///
  /// In en, this message translates to:
  /// **'Owner-declared sales'**
  String get evidenceDeclaredLabel;

  /// No description provided for @evidenceSupportedLabel.
  ///
  /// In en, this message translates to:
  /// **'Income supported by records'**
  String get evidenceSupportedLabel;

  /// No description provided for @evidenceUnderReviewLabel.
  ///
  /// In en, this message translates to:
  /// **'Claims under review'**
  String get evidenceUnderReviewLabel;

  /// No description provided for @evidenceUnsupportedLabel.
  ///
  /// In en, this message translates to:
  /// **'Unsupported claims'**
  String get evidenceUnsupportedLabel;

  /// No description provided for @evidenceExcludedLabel.
  ///
  /// In en, this message translates to:
  /// **'Excluded non-business transfers'**
  String get evidenceExcludedLabel;

  /// No description provided for @evidenceEstimatedRangeLabel.
  ///
  /// In en, this message translates to:
  /// **'Estimated cash activity range'**
  String get evidenceEstimatedRangeLabel;

  /// No description provided for @evidenceTechnicalView.
  ///
  /// In en, this message translates to:
  /// **'Detailed view'**
  String get evidenceTechnicalView;

  /// No description provided for @evidenceSimpleView.
  ///
  /// In en, this message translates to:
  /// **'Simple view'**
  String get evidenceSimpleView;

  /// No description provided for @reportTitle.
  ///
  /// In en, this message translates to:
  /// **'Your Business Report'**
  String get reportTitle;

  /// No description provided for @reportSubtitle.
  ///
  /// In en, this message translates to:
  /// **'Summary prepared for formal credit readiness.'**
  String get reportSubtitle;

  /// No description provided for @reportShareReview.
  ///
  /// In en, this message translates to:
  /// **'Review & Approve Sharing'**
  String get reportShareReview;

  /// No description provided for @approvalTitle.
  ///
  /// In en, this message translates to:
  /// **'Review Before Sharing'**
  String get approvalTitle;

  /// No description provided for @approvalWarning.
  ///
  /// In en, this message translates to:
  /// **'Nothing is submitted until you confirm. NIDHARA does not issue or approve loans.'**
  String get approvalWarning;

  /// No description provided for @approvalConfirmButton.
  ///
  /// In en, this message translates to:
  /// **'Approve Report Preparation'**
  String get approvalConfirmButton;

  /// No description provided for @notificationsTitle.
  ///
  /// In en, this message translates to:
  /// **'Notifications'**
  String get notificationsTitle;

  /// No description provided for @settingsTitle.
  ///
  /// In en, this message translates to:
  /// **'Profile & Settings'**
  String get settingsTitle;

  /// No description provided for @signOutAction.
  ///
  /// In en, this message translates to:
  /// **'Sign out'**
  String get signOutAction;

  /// No description provided for @offlineBannerText.
  ///
  /// In en, this message translates to:
  /// **'Offline mode: Changes stay on this device until connected.'**
  String get offlineBannerText;

  /// No description provided for @agentTimelineTitle.
  ///
  /// In en, this message translates to:
  /// **'How NIDHARA is helping'**
  String get agentTimelineTitle;

  /// No description provided for @agentTimelineDemoTag.
  ///
  /// In en, this message translates to:
  /// **'Simulated activity'**
  String get agentTimelineDemoTag;
}

class _AppLocalizationsDelegate
    extends LocalizationsDelegate<AppLocalizations> {
  const _AppLocalizationsDelegate();

  @override
  Future<AppLocalizations> load(Locale locale) {
    return SynchronousFuture<AppLocalizations>(lookupAppLocalizations(locale));
  }

  @override
  bool isSupported(Locale locale) => <String>[
    'en',
    'hi',
    'kn',
    'ml',
    'mr',
    'ta',
    'te',
  ].contains(locale.languageCode);

  @override
  bool shouldReload(_AppLocalizationsDelegate old) => false;
}

AppLocalizations lookupAppLocalizations(Locale locale) {
  // Lookup logic when only language code is specified.
  switch (locale.languageCode) {
    case 'en':
      return AppLocalizationsEn();
    case 'hi':
      return AppLocalizationsHi();
    case 'kn':
      return AppLocalizationsKn();
    case 'ml':
      return AppLocalizationsMl();
    case 'mr':
      return AppLocalizationsMr();
    case 'ta':
      return AppLocalizationsTa();
    case 'te':
      return AppLocalizationsTe();
  }

  throw FlutterError(
    'AppLocalizations.delegate failed to load unsupported locale "$locale". This is likely '
    'an issue with the localizations generation tool. Please file an issue '
    'on GitHub with a reproducible sample app and the gen-l10n configuration '
    'that was used.',
  );
}
