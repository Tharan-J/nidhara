import 'package:flutter/material.dart';

/// Languages supported by NIDHARA in native script and voice workflows.
enum SupportedLanguage {
  english(
    code: 'en',
    nativeName: 'English',
    englishName: 'English',
    greeting: 'Welcome',
    previewPhrase:
        'Hello! I am NIDHARA, your business and credit readiness assistant.',
    localizationStatus: LanguageCoverageStatus.complete,
  ),
  tamil(
    code: 'ta',
    nativeName: 'தமிழ்',
    englishName: 'Tamil',
    greeting: 'வணக்கம்',
    previewPhrase: 'வணக்கம்! நான் நிதாரா. உங்கள் தொழில் கணக்குகளையும் கடன் தயாரிப்பையும் எளிதாக்குவேன்.',
    localizationStatus: LanguageCoverageStatus.complete,
  ),
  hindi(
    code: 'hi',
    nativeName: 'हिन्दी',
    englishName: 'Hindi',
    greeting: 'नमस्ते',
    previewPhrase:
        'नमस्ते! मैं निधारा हूँ, आपकी व्यवसाय तैयारी में मदद के लिए।',
    localizationStatus: LanguageCoverageStatus.coreStrings,
  ),
  telugu(
    code: 'te',
    nativeName: 'తెలుగు',
    englishName: 'Telugu',
    greeting: 'నమస్కారం',
    previewPhrase: 'నమస్కారం! నేను నిధార, మీ వ్యాపార సహాయకురాలిని.',
    localizationStatus: LanguageCoverageStatus.coreStrings,
  ),
  kannada(
    code: 'kn',
    nativeName: 'ಕನ್ನಡ',
    englishName: 'Kannada',
    greeting: 'ನಮಸ್ಕಾರ',
    previewPhrase: 'ನಮಸ್ಕಾರ! ನಾನು ನಿಧಾರಾ, ನಿಮ್ಮ ವ್ಯಾಪಾರ ಸಹಾಯಕ.',
    localizationStatus: LanguageCoverageStatus.coreStrings,
  ),
  malayalam(
    code: 'ml',
    nativeName: 'മലയാളം',
    englishName: 'Malayalam',
    greeting: 'നമസ്കാരം',
    previewPhrase: 'നമസ്കാരം! ഞാൻ നിധാര, നിങ്ങളുടെ ബിസിനസ്സ് സഹായി.',
    localizationStatus: LanguageCoverageStatus.coreStrings,
  ),
  marathi(
    code: 'mr',
    nativeName: 'मराठी',
    englishName: 'Marathi',
    greeting: 'नमस्कार',
    previewPhrase: 'नमस्कार! मी निधारा, तुमची व्यवसाय सहाय्यक.',
    localizationStatus: LanguageCoverageStatus.coreStrings,
  );

  const SupportedLanguage({
    required this.code,
    required this.nativeName,
    required this.englishName,
    required this.greeting,
    required this.previewPhrase,
    required this.localizationStatus,
  });

  final String code;
  final String nativeName;
  final String englishName;
  final String greeting;
  final String previewPhrase;
  final LanguageCoverageStatus localizationStatus;

  Locale get locale => Locale(code);

  /// BCP-47 language tag used by the NIDHARA FastAPI & Sarvam AI backend.
  String get bcp47Code => '$code-IN';

  static SupportedLanguage fromCode(String? code) {
    return SupportedLanguage.values.firstWhere(
      (lang) => lang.code == code,
      orElse: () => SupportedLanguage.english,
    );
  }
}

enum LanguageCoverageStatus { complete, coreStrings }
