import 'package:dio/dio.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:uuid/uuid.dart';

import '../../../../core/config/app_config.dart';
import '../../../../core/errors/app_failure.dart';
import '../../../../core/logging/app_logger.dart';
import '../../../../core/permissions/permission_service.dart';
import '../../../../shared/providers/core_providers.dart';
import '../../../business_ledger/domain/ledger_entry.dart';
import '../../../business_profile/domain/business_profile.dart';
import '../../../documents/domain/business_document.dart';
import '../../../financial_evidence/domain/financial_evidence_models.dart';
import '../../../../shared/providers/live_workflow_providers.dart';
import '../../data/repositories/demo_voice_repository.dart';
import '../../data/repositories/remote_voice_repository.dart';
import '../../data/services/audio_playback_service.dart';
import '../../data/services/audio_recorder_service.dart';
import '../../domain/entities/voice_session_state.dart';
import '../../domain/repositories/voice_repository.dart';
import '../../domain/usecases/voice_action_router.dart';

final remoteVoiceRepositoryProvider = Provider<RemoteVoiceRepository>((ref) {
  return RemoteVoiceRepository(
    backendService: ref.watch(nidharaBackendServiceProvider),
    ensureUserId: () =>
        ref.read(workflowSessionProvider.notifier).ensureSession(),
    getSessionId: () => ref.read(workflowSessionProvider).sessionId,
    onSessionId: (sid) =>
        ref.read(workflowSessionProvider.notifier).updateIds(sessionId: sid),
  );
});

final demoVoiceRepositoryProvider = Provider<DemoVoiceRepository>((ref) {
  return DemoVoiceRepository();
});

final voiceRepositoryProvider = Provider<VoiceRepository>((ref) {
  final mode = ref.watch(appModeProvider);
  if (mode.isMock) {
    return ref.watch(demoVoiceRepositoryProvider);
  }
  return ref.watch(remoteVoiceRepositoryProvider);
});

final speechRecognitionProvider = Provider<SpeechRecognitionService>((ref) {
  final mode = ref.watch(appModeProvider);
  if (mode.isMock) {
    return ref.watch(demoVoiceRepositoryProvider);
  }
  return ref.watch(remoteVoiceRepositoryProvider);
});

final speechSynthesisProvider = Provider<SpeechSynthesisService>((ref) {
  final mode = ref.watch(appModeProvider);
  if (mode.isMock) {
    return ref.watch(demoVoiceRepositoryProvider);
  }
  return ref.watch(remoteVoiceRepositoryProvider);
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

  int _requestGeneration = 0;
  CancelToken? _activeCancelToken;

  bool _isStale(int gen) => !ref.mounted || gen != _requestGeneration;

  CancelToken _beginRequest() {
    _activeCancelToken?.cancel('Superseded by new voice turn');
    _requestGeneration++;
    final token = CancelToken();
    _activeCancelToken = token;
    return token;
  }

  void _cancelActiveRequest() {
    _requestGeneration++;
    _activeCancelToken?.cancel('Cancelled by user');
    _activeCancelToken = null;
  }

  @override
  VoiceSessionState build() {
    final lang = ref.watch(languageProvider);
    final session = ref.watch(appSessionProvider);
    final ownerName = session.ownerName?.trim();
    final greetingPrefix = (ownerName != null && ownerName.isNotEmpty)
        ? '${lang.greeting}, $ownerName!'
        : '${lang.greeting}!';
    final welcomeText = switch (lang.code) {
      'ta' =>
        '$greetingPrefix நான் நிதாரா. உங்கள் விற்பனை, செலவுகள், பில்கள் அல்லது அரசுத் திட்டங்கள் பற்றி இயல்பாகப் பேசுங்கள்.',
      'en' =>
        '$greetingPrefix I am NIDHARA. Speak naturally about today’s sales, expenses, bills, or schemes you can prepare for.',
      _ => '$greetingPrefix ${lang.previewPhrase}',
    };

    return VoiceSessionState(
      phase: VoiceSessionPhase.idle,
      amplitudes: const <double>[0.2, 0.3, 0.25, 0.35, 0.25, 0.3, 0.2, 0.25],
      messages: <VoiceMessage>[
        VoiceMessage(
          id: 'welcome-msg',
          role: VoiceSpeakerRole.assistant,
          text: welcomeText,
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
    final isLive = ref.read(appModeProvider).isLive;
    if (isLive && AppConfig.hasLiveBackend) {
      if (path == null || path.isEmpty) {
        state = state.copyWith(
          phase: VoiceSessionPhase.error,
          errorMessage:
              'Could not capture recorded audio. Please try speaking again or type.',
        );
        return;
      }

      final cancelToken = _beginRequest();
      final gen = _requestGeneration;

      state = state.copyWith(
        phase: VoiceSessionPhase.understanding,
        clearPendingProposal: true,
        clearError: true,
      );

      try {
        final autoPlay = ref.read(appSessionProvider).autoPlayVoiceResponses;
        final response = await ref
            .read(remoteVoiceRepositoryProvider)
            .sendAudioFileTurn(
              recordingPath: path,
              languageCode: lang.code,
              audioMimeType: AudioRecorderService.mimeType,
              returnAudio: autoPlay,
              cancelToken: cancelToken,
            );
        if (_isStale(gen)) return;

        final transcriptText = response.transcript ?? '[Voice message]';
        final userMessage = VoiceMessage(
          id: _uuid.v4(),
          role: VoiceSpeakerRole.user,
          text: transcriptText,
          timestamp: DateTime.now(),
          isSimulated: false,
        );

        state = state.copyWith(
          messages: <VoiceMessage>[...state.messages, userMessage],
        );

        await _handleTurnResponse(
          response,
          autoPlay: autoPlay,
          generation: gen,
        );
      } on AppFailure catch (failure) {
        if (_isStale(gen)) return;
        state = state.copyWith(
          phase: VoiceSessionPhase.error,
          errorMessage: failure.message,
        );
      } catch (e) {
        if (_isStale(gen)) return;
        state = state.copyWith(
          phase: VoiceSessionPhase.error,
          errorMessage: 'Voice turn failed: $e',
        );
      }
      return;
    }

    final transcript = await ref
        .read(speechRecognitionProvider)
        .transcribeAudio(recordingPath: path, languageCode: lang.code);

    if (!ref.mounted) return;
    await submitUtterance(transcript);
  }

  Future<void> _handleTurnResponse(
    VoiceTurnResponse response, {
    required bool autoPlay,
    required int generation,
  }) async {
    final validatedProposal = _router.validate(response.proposal);

    if (!response.isSimulated) {
      await ref.read(businessProfileProvider.notifier).syncFromBackend();
      if (_isStale(generation)) return;
    }

    final assistantMsg = VoiceMessage(
      id: _uuid.v4(),
      role: VoiceSpeakerRole.assistant,
      text: response.assistantReply,
      timestamp: DateTime.now(),
      proposal: validatedProposal,
      audioBytes: response.audioBytes,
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

    if (nextPhase == VoiceSessionPhase.speaking && autoPlay) {
      await _playReply(assistantMsg);
    } else if (nextPhase == VoiceSessionPhase.speaking) {
      state = state.copyWith(
        phase: VoiceSessionPhase.completed,
        clearReplayId: true,
      );
    }
  }

  Future<void> submitUtterance(String utterance) async {
    final trimmed = utterance.trim();
    if (trimmed.isEmpty) {
      state = state.copyWith(phase: VoiceSessionPhase.waitingForUserInput);
      return;
    }

    final gen = _requestGeneration;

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
      final autoPlay = ref.read(appSessionProvider).autoPlayVoiceResponses;

      final VoiceTurnResponse response = await ref
          .read(voiceRepositoryProvider)
          .processUtterance(
            utterance: trimmed,
            languageCode: lang.code,
            declaredRevenueInr: profile.declaredMonthlyRevenueInr,
            supportedRevenueInr: evidence.supportedRevenueFloorInr,
          );
      if (_isStale(gen)) return;

      await _handleTurnResponse(
        response,
        autoPlay: autoPlay,
        generation: gen,
      );
    } on AppFailure catch (failure) {
      if (_isStale(gen)) return;
      state = state.copyWith(
        phase: VoiceSessionPhase.error,
        errorMessage: failure.message,
      );
    } catch (e, st) {
      AppLogger.error('VOICE', 'submitUtterance failed: $e $st');
      if (_isStale(gen)) return;
      state = state.copyWith(
        phase: VoiceSessionPhase.error,
        errorMessage: 'Could not process voice request: $e',
      );
    }
  }

  Future<void> _playReply(VoiceMessage message) async {
    final playback = ref.read(audioPlaybackServiceProvider);

    if (!message.isSimulated) {
      final bytes = message.audioBytes;
      if (bytes == null || bytes.isEmpty) {
        // Text replies or environments where TTS audio is unavailable still succeed cleanly.
        state = state.copyWith(
          phase: VoiceSessionPhase.completed,
          clearReplayId: true,
        );
        return;
      }

      await playback.playBytes(
        audioBytes: bytes,
        onComplete: () {
          if (!ref.mounted) return;
          if (state.phase == VoiceSessionPhase.speaking) {
            state = state.copyWith(
              phase: VoiceSessionPhase.completed,
              clearReplayId: true,
            );
          }
        },
        onError: (error) {
          if (!ref.mounted) return;
          if (state.phase == VoiceSessionPhase.speaking) {
            state = state.copyWith(
              phase: VoiceSessionPhase.error,
              clearReplayId: true,
              errorMessage: 'Could not play TTS audio: $error',
            );
          }
        },
      );
      return;
    }

    await playback.simulatePlayback(
      onComplete: () {
        if (!ref.mounted) return;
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
    _cancelActiveRequest();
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

  void addAttachments(List<PendingAttachmentItem> items) {
    state = state.copyWith(
      attachments: <PendingAttachmentItem>[...state.attachments, ...items],
    );
  }

  void removeAttachment(String id) {
    state = state.copyWith(
      attachments: state.attachments.where((a) => a.id != id).toList(),
    );
  }

  Future<void> uploadAttachments() async {
    final pending = state.attachments.where((a) => a.status == AttachmentStatus.pending || a.status == AttachmentStatus.error).toList();
    if (pending.isEmpty) return;

    if (ref.read(appModeProvider).isMock) return;
    final userId = await ref.read(workflowSessionProvider.notifier).ensureSession();
    if (userId == null || userId.isEmpty) return;

    for (final item in pending) {
      state = state.copyWith(
        attachments: state.attachments.map((a) {
          return a.id == item.id ? a.copyWith(status: AttachmentStatus.uploading, progress: 0.1) : a;
        }).toList(),
      );

      final ext = item.extension.toLowerCase();
      if (!AppConfig.allowedDocumentExtensions.contains(ext)) {
        state = state.copyWith(
          attachments: state.attachments.map((a) {
            return a.id == item.id
                ? a.copyWith(
                    status: AttachmentStatus.error,
                    errorMessage: 'Unsupported format .$ext. Use PDF, JPG, or PNG.',
                  )
                : a;
          }).toList(),
        );
        continue;
      }
      if (item.sizeBytes > AppConfig.maxDocumentSizeBytes) {
        state = state.copyWith(
          attachments: state.attachments.map((a) {
            return a.id == item.id
                ? a.copyWith(
                    status: AttachmentStatus.error,
                    errorMessage: 'File exceeds 10 MB limit.',
                  )
                : a;
          }).toList(),
        );
        continue;
      }

      try {
        final res = await ref
            .read(collectionSessionProvider.notifier)
            .uploadDocument(
              bytes: item.bytes,
              filename: item.filename,
              onSendProgress: (sent, total) {
                if (total <= 0) return;
                final prog = (sent / total).clamp(0.0, 1.0);
                state = state.copyWith(
                  attachments: state.attachments.map((a) {
                    return a.id == item.id ? a.copyWith(progress: prog) : a;
                  }).toList(),
                );
              },
            );
        final doc = res['document'] is Map<String, dynamic>
            ? res['document'] as Map<String, dynamic>
            : const <String, dynamic>{};
        final procStatus = (doc['processing_status'] ?? 'extracted').toString();
        if (procStatus == 'failed') {
          state = state.copyWith(
            attachments: state.attachments.map((a) {
              return a.id == item.id
                  ? a.copyWith(
                      status: AttachmentStatus.error,
                      errorMessage: (doc['error_message'] ?? 'Extraction failed').toString(),
                    )
                  : a;
            }).toList(),
          );
        } else {
          state = state.copyWith(
            attachments: state.attachments.map((a) {
              return a.id == item.id ? a.copyWith(status: AttachmentStatus.uploaded, progress: 1.0) : a;
            }).toList(),
          );
        }
      } on AppFailure catch (e) {
        state = state.copyWith(
          attachments: state.attachments.map((a) {
            return a.id == item.id ? a.copyWith(status: AttachmentStatus.error, errorMessage: e.message) : a;
          }).toList(),
        );
      } catch (e) {
        state = state.copyWith(
          attachments: state.attachments.map((a) {
            return a.id == item.id ? a.copyWith(status: AttachmentStatus.error, errorMessage: 'Upload failed: $e') : a;
          }).toList(),
        );
      }
    }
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
