import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:uuid/uuid.dart';

import '../../../../core/config/app_config.dart';
import '../../../../core/errors/app_failure.dart';
import '../../../../core/permissions/permission_service.dart';
import '../../../../shared/providers/core_providers.dart';
import '../../../business_ledger/domain/ledger_entry.dart';
import '../../../business_profile/domain/business_profile.dart';
import '../../../financial_evidence/domain/financial_evidence_models.dart';
import '../../data/repositories/demo_voice_repository.dart';
import '../../data/repositories/remote_voice_repository.dart';
import '../../data/services/audio_playback_service.dart';
import '../../data/services/audio_recorder_service.dart';
import '../../domain/entities/voice_session_state.dart';
import '../../domain/repositories/voice_repository.dart';
import '../../domain/usecases/voice_action_router.dart';

final voiceRepositoryProvider = Provider<VoiceRepository>((ref) {
  if (AppConfig.hasLiveBackend) {
    return RemoteVoiceRepository(apiClient: ref.watch(apiClientProvider));
  }
  return const DemoVoiceRepository();
});

final speechRecognitionProvider = Provider<SpeechRecognitionService>((ref) {
  if (AppConfig.hasLiveBackend) {
    return RemoteVoiceRepository(apiClient: ref.watch(apiClientProvider));
  }
  return const DemoVoiceRepository();
});

final speechSynthesisProvider = Provider<SpeechSynthesisService>((ref) {
  if (AppConfig.hasLiveBackend) {
    return RemoteVoiceRepository(apiClient: ref.watch(apiClientProvider));
  }
  return const DemoVoiceRepository();
});

final audioRecorderServiceProvider = Provider<AudioRecorderService>((ref) {
  final service = AudioRecorderService();
  ref.onDispose(service.dispose);
  return service;
});

final audioPlaybackServiceProvider = Provider<AudioPlaybackService>((ref) {
  final service = AudioPlaybackService();
  ref.onDispose(service.dispose);
  return service;
});

final voiceSessionControllerProvider =
    NotifierProvider<VoiceSessionController, VoiceSessionState>(
      VoiceSessionController.new,
    );

/// Controls the 14-state Voice Assistant session and controlled action routing.
class VoiceSessionController extends Notifier<VoiceSessionState> {
  static const _router = VoiceActionRouter();
  static const _uuid = Uuid();

  @override
  VoiceSessionState build() {
    final lang = ref.watch(languageProvider);
    final isTamil = lang.code == 'ta';
    return VoiceSessionState(
      phase: VoiceSessionPhase.idle,
      amplitudes: const <double>[0.2, 0.3, 0.25, 0.35, 0.25, 0.3, 0.2, 0.25],
      messages: <VoiceMessage>[
        VoiceMessage(
          id: 'welcome-msg',
          role: VoiceSpeakerRole.assistant,
          text: isTamil
              ? 'வணக்கம்! நான் நிதாரா. உங்கள் விற்பனை, செலவுகள், பில்கள் அல்லது அரசுத் திட்டங்கள் பற்றி இயல்பாகப் பேசுங்கள்.'
              : 'Vanakkam! I am NIDHARA. Speak naturally about today’s sales, expenses, bills, or schemes you can prepare for.',
          timestamp: DateTime(2026, 12, 1, 18, 0),
          isSimulated: true,
        ),
      ],
    );
  }

  Future<void> startListening() async {
    if (ref.read(isOfflineProvider)) {
      state = state.copyWith(
        phase: VoiceSessionPhase.offline,
        isTextInputVisible: true,
      );
      return;
    }

    state = state.copyWith(
      phase: VoiceSessionPhase.connecting,
      clearError: true,
    );

    final permission = await ref
        .read(permissionServiceProvider)
        .requestMicrophone();
    if (permission != AppPermissionResult.granted) {
      state = state.copyWith(
        phase: VoiceSessionPhase.permissionRequired,
        isTextInputVisible: true,
      );
      return;
    }

    final recorder = ref.read(audioRecorderServiceProvider);
    final started = await recorder.startRecording(
      onAmplitude: (amp) {
        final next = List<double>.from(state.amplitudes);
        if (next.isNotEmpty) {
          next.removeAt(0);
        }
        next.add(amp);
        state = state.copyWith(amplitudes: next);
      },
    );

    if (!started) {
      // Emulator or desktop test environment without audio hardware:
      // still move smoothly into listening state or prompt for quick speech/text.
      state = state.copyWith(
        phase: VoiceSessionPhase.listening,
        amplitudes: const <double>[0.4, 0.7, 0.5, 0.85, 0.6, 0.75, 0.45, 0.55],
      );
      return;
    }

    state = state.copyWith(phase: VoiceSessionPhase.listening);
  }

  Future<void> stopListeningAndProcess() async {
    if (state.phase != VoiceSessionPhase.listening) return;

    state = state.copyWith(phase: VoiceSessionPhase.transcribing);
    final recorder = ref.read(audioRecorderServiceProvider);
    final path = await recorder.stopRecording();

    final lang = ref.read(languageProvider);
    final transcript = await ref
        .read(speechRecognitionProvider)
        .transcribeAudio(recordingPath: path, languageCode: lang.code);

    await submitUtterance(transcript);
  }

  Future<void> submitUtterance(String utterance) async {
    final trimmed = utterance.trim();
    if (trimmed.isEmpty) {
      state = state.copyWith(phase: VoiceSessionPhase.waitingForUserInput);
      return;
    }

    final userMessage = VoiceMessage(
      id: _uuid.v4(),
      role: VoiceSpeakerRole.user,
      text: trimmed,
      timestamp: DateTime.now(),
      isSimulated: false,
    );

    state = state.copyWith(
      phase: VoiceSessionPhase.understanding,
      messages: <VoiceMessage>[...state.messages, userMessage],
      clearPendingProposal: true,
      clearError: true,
    );

    try {
      final lang = ref.read(languageProvider);
      final profile = ref.read(businessProfileProvider);
      final evidence = ref.read(financialEvidenceProvider);

      final response = await ref
          .read(voiceRepositoryProvider)
          .processUtterance(
            utterance: trimmed,
            languageCode: lang.code,
            declaredRevenueInr: profile.declaredMonthlyRevenueInr,
            supportedRevenueInr: evidence.supportedRevenueFloorInr,
          );

      final validatedProposal = _router.validate(response.proposal);

      final assistantMsg = VoiceMessage(
        id: _uuid.v4(),
        role: VoiceSpeakerRole.assistant,
        text: response.assistantReply,
        timestamp: DateTime.now(),
        proposal: validatedProposal,
        isSimulated: response.isSimulated,
      );

      final nextPhase = validatedProposal.requiresConfirmation
          ? VoiceSessionPhase.confirmationRequired
          : VoiceSessionPhase.speaking;

      state = state.copyWith(
        phase: nextPhase,
        messages: <VoiceMessage>[...state.messages, assistantMsg],
        pendingProposal: validatedProposal.requiresConfirmation
            ? validatedProposal
            : null,
        activeReplayMessageId: nextPhase == VoiceSessionPhase.speaking
            ? assistantMsg.id
            : null,
      );

      if (nextPhase == VoiceSessionPhase.speaking &&
          ref.read(appSessionProvider).autoPlayVoiceResponses) {
        await _playReply(assistantMsg);
      } else if (nextPhase == VoiceSessionPhase.speaking) {
        state = state.copyWith(
          phase: VoiceSessionPhase.completed,
          clearReplayId: true,
        );
      }
    } on AppFailure catch (failure) {
      state = state.copyWith(
        phase: VoiceSessionPhase.error,
        errorMessage: failure.message,
      );
    } catch (_) {
      state = state.copyWith(
        phase: VoiceSessionPhase.error,
        errorMessage:
            'Could not process voice request. Please try again or type.',
      );
    }
  }

  Future<void> _playReply(VoiceMessage message) async {
    final lang = ref.read(languageProvider);
    final bytes = await ref
        .read(speechSynthesisProvider)
        .synthesizeSpeech(text: message.text, languageCode: lang.code);
    await ref
        .read(audioPlaybackServiceProvider)
        .playBytesOrSimulate(
          audioBytes: bytes,
          onComplete: () {
            if (state.phase == VoiceSessionPhase.speaking) {
              state = state.copyWith(
                phase: VoiceSessionPhase.completed,
                clearReplayId: true,
              );
            }
          },
        );
  }

  Future<void> replayMessage(VoiceMessage message) async {
    state = state.copyWith(
      phase: VoiceSessionPhase.speaking,
      activeReplayMessageId: message.id,
    );
    await _playReply(message);
  }

  Future<void> confirmPendingProposal() async {
    final proposal = state.pendingProposal;
    if (proposal == null) return;

    state = state.copyWith(phase: VoiceSessionPhase.executing);

    if (proposal.ledgerDraft != null) {
      final added = ref
          .read(businessLedgerProvider.notifier)
          .addConfirmedDraft(proposal.ledgerDraft!);

      final lang = ref.read(languageProvider);
      final confirmText = added
          ? (lang.code == 'ta'
                ? 'பதிவு சேமிக்கப்பட்டது! (நிரூபிக்கப்பட்ட ஆதாரமாக மாற்ற பில் அல்லது வங்கிப் பதிவைச் சேர்க்கலாம்.)'
                : 'Saved to your daily records! Add a matching bill or UPI receipt later to corroborate it.')
          : (lang.code == 'ta'
                ? 'இந்தப் பதிவு ஏற்கனவே சேமிக்கப்பட்டுள்ளது.'
                : 'This entry was already saved.');

      final msg = VoiceMessage(
        id: _uuid.v4(),
        role: VoiceSpeakerRole.assistant,
        text: confirmText,
        timestamp: DateTime.now(),
        isSimulated: true,
      );

      state = state.copyWith(
        phase: VoiceSessionPhase.completed,
        clearPendingProposal: true,
        messages: <VoiceMessage>[...state.messages, msg],
      );
      return;
    }

    state = state.copyWith(
      phase: VoiceSessionPhase.completed,
      clearPendingProposal: true,
    );
  }

  void cancelPendingOrActive() {
    ref.read(audioRecorderServiceProvider).cancel();
    ref.read(audioPlaybackServiceProvider).stop();
    state = state.copyWith(
      phase: VoiceSessionPhase.cancelled,
      clearPendingProposal: true,
      clearReplayId: true,
    );
  }

  void toggleTextInput(bool visible) {
    state = state.copyWith(isTextInputVisible: visible);
  }

  void resetToIdle() {
    state = state.copyWith(
      phase: VoiceSessionPhase.idle,
      clearError: true,
      clearPendingProposal: true,
      clearReplayId: true,
    );
  }
}
