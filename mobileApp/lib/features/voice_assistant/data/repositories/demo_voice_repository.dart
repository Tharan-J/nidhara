import 'dart:typed_data';

import 'package:uuid/uuid.dart';

import '../../../../app/router/app_routes.dart';
import '../../../../core/utils/currency_formatter.dart';
import '../../../business_ledger/domain/ledger_entry.dart';
import '../../domain/entities/voice_session_state.dart';
import '../../domain/repositories/voice_repository.dart';

/// Scripted demo implementation simulating Sarvam LLM, Saaras ASR, and Bulbul TTS.
///
/// Clearly labels all outputs as simulated when running without a live FastAPI backend.
class DemoVoiceRepository
    implements
        VoiceRepository,
        SpeechRecognitionService,
        SpeechSynthesisService {
  const DemoVoiceRepository();

  static const _uuid = Uuid();

  @override
  Future<String> transcribeAudio({
    required String? recordingPath,
    required String languageCode,
  }) async {
    await Future<void>.delayed(const Duration(milliseconds: 350));
    if (languageCode == 'ta') {
      return 'இன்னைக்கு 5000 ரூபாய் வியாபாரம் ஆச்சு';
    }
    return 'Today I had 5000 rupees in tailoring sales';
  }

  @override
  Future<Uint8List?> synthesizeSpeech({
    required String text,
    required String languageCode,
  }) async {
    // Returns null in demo mode so AudioPlaybackService runs simulated speaking timing
    // without fabricating live Sarvam Bulbul audio.
    return null;
  }

  @override
  Future<VoiceTurnResponse> processUtterance({
    required String utterance,
    required String languageCode,
    required double declaredRevenueInr,
    required double supportedRevenueInr,
  }) async {
    await Future<void>.delayed(const Duration(milliseconds: 350));
    final normalized = utterance.trim().toLowerCase();
    final extractedAmount = _extractAmount(normalized);
    final isTamil = languageCode == 'ta' || _containsTamilScript(utterance);

    // 1. Sales entry: e.g. "இன்னைக்கு 5000 ரூபாய் வியாபாரம் ஆச்சு"
    if (_matchesAny(normalized, <String>[
      'வியாபாரம்',
      'விற்பனை',
      'sale',
      'sales',
      'sold',
      'received from customer',
      'बिक्री',
    ])) {
      final amount = extractedAmount ?? 5000;
      final formatted = CurrencyFormatter.formatInr(amount);
      return VoiceTurnResponse(
        assistantReply: isTamil
            ? 'புரிந்தது. இன்றைய விற்பனையாக $formatted பதிவு செய்யத் தயாராக உள்ளேன். உறுதிப்படுத்தவும் — நீங்கள் உறுதி செய்த பிறகே கணக்கில் சேர்க்கப்படும்.'
            : 'Got it. I have prepared a $formatted sales entry for today. Please confirm below before I save it to your records.',
        proposal: VoiceActionProposal(
          type: VoiceActionType.createSaleDraft,
          titleEn: 'Confirm Sale Draft ($formatted)',
          titleTa: 'விற்பனை பதிவை உறுதிப்படுத்தவும் ($formatted)',
          requiresConfirmation: true,
          ledgerDraft: LedgerDraft(
            idempotencyKey: 'voice-sale-${_uuid.v4()}',
            type: LedgerEntryType.sale,
            category: LedgerCategory.cashSale,
            amountInr: amount,
            date: DateTime.now(),
            description: isTamil
                ? 'குரல் மூலம் பதிவு செய்யப்பட்ட தினசரி விற்பனை'
                : 'Daily tailoring sale recorded via voice',
          ),
          highlights: <String>[
            'Amount: $formatted',
            'Type: Self-declared cash sale (until bill/UPI linked)',
          ],
        ),
      );
    }

    // 2. Expense entry: e.g. "துணி வாங்க 2000 ரூபாய் செலவு ஆச்சு"
    if (_matchesAny(normalized, <String>[
      'செலவு',
      'துணி',
      'வாங்க',
      'expense',
      'spent',
      'purchase',
      'bought',
      'खर्च',
    ])) {
      final amount = extractedAmount ?? 2000;
      final formatted = CurrencyFormatter.formatInr(amount);
      return VoiceTurnResponse(
        assistantReply: isTamil
            ? 'சரி. துணி கொள்முதல் செலவாக $formatted பதிவு செய்யத் தயாராக உள்ளது. உறுதிப்படுத்தவும்.'
            : 'Understood. I prepared a $formatted fabric purchase expense draft. Please review and confirm below.',
        proposal: VoiceActionProposal(
          type: VoiceActionType.createExpenseDraft,
          titleEn: 'Confirm Expense Draft ($formatted)',
          titleTa: 'செலவு பதிவை உறுதிப்படுத்தவும் ($formatted)',
          requiresConfirmation: true,
          ledgerDraft: LedgerDraft(
            idempotencyKey: 'voice-exp-${_uuid.v4()}',
            type: LedgerEntryType.expense,
            category: LedgerCategory.purchases,
            amountInr: amount,
            date: DateTime.now(),
            description: isTamil
                ? 'துணி மற்றும் தையல் பொருள் கொள்முதல்'
                : 'Fabric & stitching material purchase',
          ),
          highlights: <String>[
            'Amount: $formatted',
            'Category: Fabric & stock purchase',
          ],
        ),
      );
    }

    // 3. Document capture: "இந்த பில்லை சேமிச்சுக்கோ"
    if (_matchesAny(normalized, <String>[
          'பில்',
          'ரசீது',
          'சேமி',
          'ஆவணம்',
          'bill',
          'receipt',
          'document',
          'scan',
          'upload',
          'upload bill',
        ]) &&
        !_matchesAny(normalized, <String>['என்னென்ன ஆவணங்கள்', 'missing'])) {
      return VoiceTurnResponse(
        assistantReply: isTamil
            ? 'நிச்சயமாக! கேமரா அல்லது PDF மூலம் உங்கள் பில்லைப் பதிவேற்ற ஆவணப் பக்கத்தைத் திறக்கிறேன்.'
            : 'Sure! Let us open the document scanner so you can capture or upload this bill.',
        proposal: const VoiceActionProposal(
          type: VoiceActionType.openDocumentScanner,
          titleEn: 'Open Document Capture',
          titleTa: 'ஆவணப் பதிவேற்றத்தைத் திற',
          requiresConfirmation: false,
          targetRoute: AppRoutes.documentCapture,
        ),
      );
    }

    // 4. Missing documents: "என்னென்ன ஆவணங்கள் வேணும்?"
    if (_matchesAny(normalized, <String>[
      'என்னென்ன ஆவணங்கள்',
      'ஆவணங்கள் வேணும்',
      'missing',
      'documents needed',
      'what documents',
    ])) {
      return VoiceTurnResponse(
        assistantReply: isTamil
            ? 'உங்கள் தொழில் அறிக்கைக்கு இன்னும் 2 ஆவணங்கள் உதவும்: (1) தையல் இயந்திர விலைப்பட்டியல், (2) பள்ளி சீருடை பில் #104 உறுதிப்படுத்தல். ஆவணப் பெட்டகத்தைப் பார்க்கலாம்.'
            : 'Two items will strengthen your report: (1) quotation for the 2 sewing machines, and (2) confirming customer details on School Uniform Bill #104.',
        proposal: const VoiceActionProposal(
          type: VoiceActionType.navigate,
          titleEn: 'View Document Vault',
          titleTa: 'ஆவணங்களைப் பார்க்கவும்',
          requiresConfirmation: false,
          targetRoute: AppRoutes.documents,
        ),
      );
    }

    // 5. Scheme matching: "என்ன திட்டம் எனக்கு கிடைக்கும்?"
    if (_matchesAny(normalized, <String>[
      'திட்டம்',
      'scheme',
      'mudra',
      'pmegp',
      'subsidy',
      'योजना',
    ])) {
      return VoiceTurnResponse(
        assistantReply: isTamil
            ? 'ஸ்ரீ லட்சுமி தையலகத்திற்கு PMMY MUDRA கிஷோர் ஆரம்பப் பொருத்தமாகத் தெரிகிறது. இது கடன் உறுதி அல்ல — திட்டப் பக்கத்தில் முழு தகுதிப் பட்டியலைப் பார்க்கலாம்.'
            : 'Based on your tailoring profile, PMMY MUDRA (Kishore) appears as a preliminary match. Let us review the satisfied and missing requirements on the Schemes screen.',
        proposal: const VoiceActionProposal(
          type: VoiceActionType.requestSchemeMatches,
          titleEn: 'View Matched Schemes',
          titleTa: 'பொருந்திய திட்டங்களைப் பார்',
          requiresConfirmation: false,
          targetRoute: AppRoutes.schemes,
        ),
      );
    }

    // 6. Journey / application status: "என் விண்ணப்பம் என்ன ஆச்சு?"
    if (_matchesAny(normalized, <String>[
      'விண்ணப்பம்',
      'நிலை',
      'status',
      'journey',
      'application',
      'progress',
    ])) {
      return VoiceTurnResponse(
        assistantReply: isTamil
            ? 'உங்கள் கடன் தயாரிப்புப் பயணத்தில் 5 படிகளில் 2 முடிந்துள்ளன. தற்போது பதிவுகளைச் சரிபார்த்தல் நிலையில் உள்ளது; ₹6,000 குடும்பப் பரிமாற்றக் குறிப்பு மட்டும் காத்திருக்கிறது.'
            : 'You have completed 2 of 5 preparation stages. We are currently reviewing records (1 note needed on a ₹6,000 transfer) before your Business Report is finalized.',
        proposal: const VoiceActionProposal(
          type: VoiceActionType.retrieveJourneyStatus,
          titleEn: 'Open My Credit Journey',
          titleTa: 'எனது கடன் பயணத்தைத் திற',
          requiresConfirmation: false,
          targetRoute: AppRoutes.creditJourney,
        ),
      );
    }

    // 7. Declared vs evidence-supported income: "என்னோட வருமானம் எவ்வளவு?"
    if (_matchesAny(normalized, <String>[
      'வருமானம்',
      'எவ்வளவு',
      'income',
      'revenue',
      'evidence',
      'proof',
      'earnings',
    ])) {
      final declared = CurrencyFormatter.formatInr(declaredRevenueInr);
      final supported = CurrencyFormatter.formatInr(supportedRevenueInr);
      return VoiceTurnResponse(
        assistantReply: isTamil
            ? 'நீங்கள் குறிப்பிட்ட மாத விற்பனை $declared. ஆனால் வங்கி மற்றும் பில் ஆதாரங்களால் தற்போது உறுதிப்படுத்தப்பட்ட வருமானம் $supported ஆகும். மீதமுள்ள தொகை ஆவணச் சரிபார்ப்பில் உள்ளது.'
            : 'Your owner-declared monthly sales are $declared, while the income currently supported by verified records is $supported. ₹18,000 is under review and ₹15,000 in non-business/duplicate transfers was excluded.',
        proposal: const VoiceActionProposal(
          type: VoiceActionType.explainFinancialEvidence,
          titleEn: 'Explore Financial Evidence',
          titleTa: 'நிதி ஆதாரங்களைப் பார்',
          requiresConfirmation: false,
          targetRoute: AppRoutes.evidenceExplorer,
        ),
      );
    }

    // 8. Loan / funding need: "எனக்கு கடன் வேணும்"
    if (_matchesAny(normalized, <String>[
      'கடன்',
      'loan',
      'credit',
      'funding',
      'money',
      'machine',
      'कर्ज',
    ])) {
      return VoiceTurnResponse(
        assistantReply: isTamil
            ? 'நிச்சயம் உதவுகிறேன். நிதாரா நேரடியாக கடன் வழங்காது; ஆனால் வங்கிக் கடனுக்குத் தேவையான உங்கள் தொழில் ஆதாரங்களைத் தயார் செய்யும். முதலில் உங்கள் ₹1,50,000 இயந்திரத் தேவையையும் விவரங்களையும் சரிபார்ப்போம்.'
            : 'I can help you prepare for a business loan. NIDHARA does not issue loans directly — we organize your sales, bills, and bank proof. Let us check your Sri Lakshmi Tailoring profile and funding goal.',
        proposal: const VoiceActionProposal(
          type: VoiceActionType.collectProfile,
          titleEn: 'Review Business Profile',
          titleTa: 'தொழில் விவரங்களைப் பார்',
          requiresConfirmation: false,
          targetRoute: AppRoutes.businessProfile,
        ),
      );
    }

    // 9. Report / dossier request
    if (_matchesAny(normalized, <String>[
      'அறிக்கை',
      'report',
      'dossier',
      'summary',
    ])) {
      return VoiceTurnResponse(
        assistantReply: isTamil
            ? 'உங்கள் தொழில் அறிக்கை சுருக்கத்தைத் திறக்கிறேன். உங்கள் அனுமதியின்றி இது யாருக்கும் அனுப்பப்படாது.'
            : 'Opening Your Business Report summary. Nothing is shared with any lender unless you explicitly approve.',
        proposal: const VoiceActionProposal(
          type: VoiceActionType.prepareReport,
          titleEn: 'Open Business Report',
          titleTa: 'தொழில் அறிக்கையைத் திற',
          requiresConfirmation: false,
          targetRoute: AppRoutes.businessReport,
        ),
      );
    }

    // Safe fallback clarification for unknown requests
    return VoiceTurnResponse(
      assistantReply: isTamil
          ? 'மன்னிக்கவும், உங்கள் கோரிக்கையை முழுமையாகப் புரிந்துகொள்ள முடியவில்லை. “இன்னைக்கு 5000 ரூபாய் வியாபாரம் ஆச்சு”, “என்ன திட்டம் எனக்கு கிடைக்கும்?”, அல்லது “என்னோட வருமானம் எவ்வளவு?” என்று கேட்டுப் பாருங்கள்.'
          : 'I could not match that to a safe action yet. Try saying: “Record ₹5,000 sales today”, “Which scheme fits me?”, or “How much income is supported by my records?”.',
      proposal: const VoiceActionProposal(
        type: VoiceActionType.clarifyOnly,
        titleEn: 'Need Clarification',
        titleTa: 'தெளிவுபடுத்தல் தேவை',
        requiresConfirmation: false,
      ),
    );
  }

  static bool _matchesAny(String input, List<String> keywords) {
    return keywords.any((k) => input.contains(k));
  }

  static bool _containsTamilScript(String text) {
    return RegExp(r'[\u0B80-\u0BFF]').hasMatch(text);
  }

  static double? _extractAmount(String input) {
    final cleaned = input.replaceAll(',', '');
    final match = RegExp(r'(\d+(?:\.\d{1,2})?)').firstMatch(cleaned);
    if (match == null) return null;
    return double.tryParse(match.group(1) ?? '');
  }
}
