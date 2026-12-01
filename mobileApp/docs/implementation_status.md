# NIDHARA Implementation Status

## 1. Reference Audit & Environment Notes

- **Workspace Audit (Phase 2 Updated):** Inspected all 5 `design_reference/` folders (`loading`, `home`, `voice`, `scheme matching`, `document journey'`) and `docs/Tech4Bharat - Team Secants.pdf`. Refined `NidharaLogoMark` (custom-painted Brand Navy `N` + Sunrise Orange sun + Leaf Green leaf), `SplashScreen` (Brand Navy wordmark, mint micro-enterprise strip, progress bar), and `NidharaBottomNav` (top `#0B5D3B` active indicator bar) to match the visual baseline.
- **Gradle Wrapper:** Updated `android/gradle/wrapper/gradle-wrapper.properties` to `gradle-9.5.0-bin.zip` with `networkTimeout=60000`.
- **SDK Verified:** Flutter `3.50.1` (stable), Dart `3.14.0`, Android SDK `36.0.0`.

## 2. Completed Features (Client Application)

- **Foundation & Design System:** Centralized tokens (`app_colors.dart`, `app_typography.dart`, `app_spacing.dart`, `app_radius.dart`, `app_motion.dart`, `theme_extensions.dart`, `app_theme.dart`), Riverpod 3.x DI, GoRouter 4-tab `StatefulShellRoute`, PII-redacted `AppLogger`, `ApiClient` with Dio interceptors & idempotency keys, `SecureTokenStorage`, `PreferencesStorage`.
- **Localization:** Full `app_en.arb` and `app_ta.arb` (`gen_l10n`), plus core native-script strings for `hi`, `te`, `kn`, `ml`, `mr` (remaining secondary strings fall back to English via `gen_l10n`).
- **All 20 Screens Implemented:**
  - 01 Splash (`SplashScreen`)
  - 02 Language Selection (`LanguageSelectionScreen`)
  - 03 Accessible Onboarding (`OnboardingScreen`)
  - 04 Demo Authentication (`AuthScreen`)
  - 05 Granular Consent (`ConsentScreen`)
  - 06 Home Dashboard (`HomeDashboardScreen`)
  - 07 Voice Assistant (`VoiceAssistantScreen` with 14-state `VoiceSessionPhase` & allowlisted `VoiceActionRouter`)
  - 08 Business Profile (`BusinessProfileScreen`)
  - 09 Daily Sales & Expenses (`DailyLedgerScreen`)
  - 10 Document Capture & OCR Review (`DocumentCaptureScreen`)
  - 11 Document Vault (`DocumentVaultScreen`)
  - 12 Financial Evidence Explorer (`FinancialEvidenceExplorerScreen`)
  - 13 Business Transaction Evidence Graph (`EvidenceGraphScreen`)
  - 14 Income Floor & Replayable Proof (`IncomeFloorProofScreen`)
  - 15 Scheme Matching (`SchemesScreen` — MUDRA, PMEGP, Stand-Up India, CGTMSE)
  - 16 Credit Journey (`CreditJourneyScreen`)
  - 17 Financial Dossier / Your Business Report (`BusinessReportScreen`)
  - 18 Application Approval (`ApplicationApprovalScreen`)
  - 19 Notifications (`NotificationsScreen`)
  - 20 Profile & Settings (`SettingsScreen`) + `MoreScreen`
- **Synthetic Demo Scenario:** `Sri Lakshmi Tailoring` (Madurai, ₹80,000 owner-declared monthly revenue, ₹25,000 evidence-supported revenue floor, ₹18,000 under review, ₹22,000 unsupported, ₹15,000 excluded circular/duplicate transfers, ₹32,000–₹45,000 separate cost-side range, 4-agent simulated activity timeline).

## 3. Mocked / Pending Backend Integration

- **Voice AI (`DemoVoiceRepository`):** Simulates Sarvam LLM, Saaras ASR, and Bulbul TTS locally using scripted Tamil & English intent recognition. Real `record` audio capture and `just_audio` playback services are wired; remote `RemoteVoiceRepository` awaits FastAPI endpoints.
- **OCR & Document Verification:** `DocumentCaptureScreen` performs real device camera/gallery/PDF picking (`image_picker`, `file_picker`) with 10 MB & extension validation; OCR extraction and verification checks are simulated until connected to PaddleOCR-VL on FastAPI.
- **Deterministic Income Floor, Agent Events & PDF Export:** `Remote` backend endpoints documented in `docs/api_contracts.md` remain pending FastAPI + LangGraph + PostgreSQL deployment.
- **Account Aggregator / DigiLocker / Lender Portals:** Intentionally not simulated as live external submissions.
