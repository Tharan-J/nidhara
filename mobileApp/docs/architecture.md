# NIDHARA Application Architecture

## 1. Architectural Pattern

NIDHARA follows a **feature-first pragmatic Clean Architecture** with strict unidirectional dependencies:

```text
Presentation  --->  Domain  <---  Data
```

- **Presentation (`presentation/`)**: Flutter widgets, screen layouts, Riverpod `Notifier` / `AsyncNotifier` controllers, and state models. Widgets never make HTTP calls, read raw databases, or invoke AI APIs directly.
- **Domain (`domain/`)**: Immutable entities, typed enums/state machines, repository interfaces, and focused business logic (e.g., voice action routing, credit journey progress calculation, duplicate financial submission guards).
- **Data (`data/`)**: Repository implementations, DTOs, mappers, local storage wrappers, and clearly separated **Mock / Demo** vs. **Remote (FastAPI)** datasources wired via Riverpod dependency injection.

## 2. Top-Level Structure

- `lib/app/`: App shell, `NidharaApp`, GoRouter configuration (`app_router.dart`, `app_routes.dart`), Material 3 theme & design tokens (`app_colors.dart`, `app_typography.dart`, `app_spacing.dart`, `app_radius.dart`, `app_motion.dart`).
- `lib/core/`: Environment config (`AppConfig`), Dio HTTP client & interceptors, error mapping (`AppFailure`), permission manager, storage services (secure + non-sensitive), accessibility utilities, Indian currency formatters, and PII-redacted logging.
- `lib/shared/`: Reusable component library (`NidharaScaffold`, `VoiceActionButton`, `AudioWaveform`, `SchemeCard`, `EvidenceTierBadge`, etc.) and shared providers (active language, demo mode banner, session state, four-agent activity timeline).
- `lib/features/`: Feature modules spanning Splash, Language & Onboarding, Auth, Consent, Home, Voice Assistant, Business Profile, Business Ledger, Documents, Financial Evidence & Graph & Income Floor, Schemes, Credit Journey, Financial Dossier & Application Approval, Notifications, and Settings.

## 3. State Management & Navigation

- **Riverpod (`flutter_riverpod`)**: Manages immutable feature state and dependency injection. Switching `AppConfig.useMockBackend` swaps repository implementations cleanly at the provider boundary.
- **GoRouter**: Provides declarative routing and a state-preserving `StatefulShellRoute.indexedStack` across the 4 primary tabs (`Home`, `Schemes`, `Documents`, `More`), plus modal/full-screen routes (`Voice Assistant`, `Onboarding`, `Auth`, `Consent`, `Dossier`, `Approval`, etc.).

## 4. Voice-First Controlled Action Router

```text
User Speech -> AudioRecorderService -> SpeechRecognitionService -> Transcript
   -> Intent/Action Proposal (Backend or Scripted Demo Engine)
   -> VoiceActionRouter (Allowlisted Typed Actions + Validation)
   -> Explicit Confirmation Sheet (for financial writes or external sharing)
   -> Execute Domain Action / Navigate -> Spoken Feedback (AudioPlaybackService)
```

- **State Machine**: `VoiceSessionPhase` strictly encodes `idle`, `permissionRequired`, `connecting`, `listening`, `transcribing`, `understanding`, `waitingForUserInput`, `confirmationRequired`, `executing`, `speaking`, `completed`, `offline`, `error`, and `cancelled` as a single discriminated state object rather than conflicting booleans.
- **Security Guarantee**: AI outputs never execute arbitrary Dart code, raw URLs, or dynamic route strings. All actions map to an allowlisted `VoiceActionType` enum with strongly typed, validated payloads.

## 5. Four-Agent Transparency Architecture

Preserves the exact 4 LangGraph agents from the backend architecture:
1. **Intake Agent** — *"Understanding your business"*
2. **Evidence Agent** — *"Organizing your records"*
3. **Verification Agent** — *"Checking your information"*
4. **Case Agent** — *"Preparing your business report"*

The Flutter app never runs LangGraph locally; it displays backend-emitted agent events (or clearly labeled demo simulation events in offline/demo mode) in a collapsible timeline with plain-language entrepreneur summaries by default and technical details in an optional expandable view.
