# NIDHARA — Voice-First AI Financial Readiness Ecosystem

> **Made in India. Powered by Indian AI. Speaking the Languages of Bharat.**
>
> **Your Business. Our Support.** | Team Secants — Tech4Bharat 2026

## Product Overview

**NIDHARA** is an Android-first, multilingual, voice-first Flutter application built for Indian micro-entrepreneurs (tailoring units, dairy farmers, street vendors, fabricators, SHGs). It transforms fragmented daily sales, handwritten registers, bills, and bank statements into structured, explainable, and verifiable financial evidence so viable small businesses can prepare for formal credit and government schemes.

NIDHARA does **not** issue or approve loans; it prepares entrepreneurs with transparent financial evidence and explicit consent controls.

## Core Innovations

1. **Voice-First Controlled Action Router:** 14-state `VoiceSessionPhase` state machine paired with an allowlisted `VoiceActionRouter` that prevents unconfirmed financial writes and arbitrary route execution.
2. **Independence-Aware Corroboration (`T1`–`T4`):** Separates owner-declared sales (`₹80,000`) from evidence-supported revenue (`₹25,000`), claims under review (`₹18,000`, including related-party transfers), unsupported claims (`₹22,000`), and excluded circular/duplicate entries (`₹15,000`).
3. **Cost-Side Cash Reconstruction:** Computes a plausible cash-activity estimate (`₹32,000 – ₹45,000`) from supported input costs while keeping it strictly separate from proven business revenue.
4. **Business Transaction Evidence Graph:** Links customers, orders, multiple UPI instalment payments, bank credits, and supplier expenses so 2 instalments for 1 order are never double-counted as 2 sales.
5. **Replayable Financial Proof & 4-Agent Transparency:** Displays deterministic engine calculation metadata (`nidhara-floor-engine v2.4.0-det`) and a collapsible 4-agent timeline (`Intake Agent`, `Evidence Agent`, `Verification Agent`, `Case Agent`).

## Technology Stack

- **Flutter & Dart:** Flutter `3.50.1`, Dart `3.14.0`, Material 3 custom NIDHARA theme
- **State & Navigation:** `flutter_riverpod` (`Notifier` / `Provider`), `go_router` (`StatefulShellRoute.indexedStack`)
- **Localization:** `flutter_localizations`, `intl`, `gen_l10n` (`en`, `ta` complete; `hi`, `te`, `kn`, `ml`, `mr` core strings)
- **Networking & Storage:** `dio`, `flutter_secure_storage`, `shared_preferences`
- **Voice, Media & Charts:** `record`, `just_audio`, `permission_handler`, `image_picker`, `file_picker`, `fl_chart`, `url_launcher`

## Folder Structure

```text
lib/
├── main.dart
├── bootstrap.dart
├── app/
│   ├── nidhara_app.dart
│   ├── router/
│   └── theme/
├── core/
│   ├── config/
│   ├── errors/
│   ├── localization/
│   ├── logging/
│   ├── network/
│   ├── permissions/
│   ├── storage/
│   └── utils/
├── l10n/
├── shared/
│   ├── models/
│   ├── providers/
│   └── widgets/
└── features/
    ├── splash/
    ├── onboarding/
    ├── authentication/
    ├── consent/
    ├── home/
    ├── voice_assistant/
    ├── business_profile/
    ├── business_ledger/
    ├── documents/
    ├── financial_evidence/
    ├── schemes/
    ├── credit_journey/
    ├── financial_dossier/
    ├── notifications/
    └── settings/
```

## Prerequisites & Setup

- Flutter SDK `>= 3.50.0` and Dart SDK `>= 3.14.0`
- Android SDK & Android Studio / platform tools for Android builds

```bash
flutter pub get
flutter gen-l10n
```

## Running the App (Demo Mode — Default)

Demo mode runs out-of-the-box with the **Sri Lakshmi Tailoring** scenario:

```bash
flutter run
```

1. On the Language screen, tap **Try Instant Hackathon Demo (தமிழ்)** to jump directly into Tamil demo mode, or walk through Language -> Onboarding -> Demo OTP (`123456`) -> Consent -> Home.
2. Tap **Speak Now** (`இப்போது பேசுங்கள்`) and try Tamil or English prompts such as:
   - `"இன்னைக்கு 5000 ரூபாய் வியாபாரம் ஆச்சு"`
   - `"துணி வாங்க 2000 ரூபாய் செலவு ஆச்சு"`
   - `"என்னோட வருமானம் எவ்வளவு?"`
   - `"என்ன திட்டம் எனக்கு கிடைக்கும்?"`

## Backend Integration Configuration

Pass build-time environment defines when connecting to FastAPI + LangGraph + Sarvam AI:

```bash
flutter run \
  --dart-define=NIDHARA_API_BASE_URL=https://api.your-nidhara-backend.in \
  --dart-define=NIDHARA_DEMO_MODE=false
```

See [docs/api_contracts.md](docs/api_contracts.md) and [docs/architecture.md](docs/architecture.md) for API schemas and repository boundaries.

## Testing & Build Commands

```bash
flutter analyze
flutter test
flutter build apk --debug
```

## Known Limitations

- Reference mockups (`design_reference/`) and pitch PDF were absent in the initial empty workspace; UI follows the written engineering specification.
- Hindi, Telugu, Kannada, Malayalam, and Marathi ARB files currently contain core navigation/greeting strings and fall back to English for secondary screens.
- Voice AI (`Sarvam LLM/Saaras/Bulbul`), OCR (`PaddleOCR-VL`), and PDF report export run in clearly labeled demo simulation mode until connected to the FastAPI backend.
