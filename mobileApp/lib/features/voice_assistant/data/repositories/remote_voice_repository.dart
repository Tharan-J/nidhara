import 'dart:convert';
import 'dart:io';
import 'dart:typed_data';

import 'package:dio/dio.dart';

import '../../../../core/errors/app_failure.dart';
import '../../../../core/logging/app_logger.dart';
import '../../../../core/network/nidhara_backend_service.dart';
import '../../domain/entities/voice_session_state.dart';
import '../../domain/repositories/voice_repository.dart';

/// Live remote implementation for NIDHARA FastAPI `/ingest/text` & `/ingest/voice`.
///
/// All Sarvam LLM, Saaras ASR, and Gemini credentials remain strictly on
/// the FastAPI backend.
class RemoteVoiceRepository
    implements
        VoiceRepository,
        SpeechRecognitionService,
        SpeechSynthesisService {
  RemoteVoiceRepository({
    required NidharaBackendService backendService,
    required Future<String?> Function() ensureUserId,
    String? Function()? getSessionId,
    void Function(String sessionId)? onSessionId,
  }) : _backendService = backendService,
       _ensureUserId = ensureUserId,
       _getSessionId = getSessionId,
       _onSessionId = onSessionId;

  final NidharaBackendService _backendService;
  final Future<String?> Function() _ensureUserId;
  final String? Function()? _getSessionId;
  final void Function(String sessionId)? _onSessionId;

  String _toBcp47(String languageCode) {
    if (languageCode == 'unknown') return 'unknown';
    if (languageCode.contains('-')) return languageCode;
    return '$languageCode-IN';
  }

  /// Parses the backend `/ingest/voice` and `/ingest/text` LangGraph response:
  /// - `status == "low_confidence_stt"`: returns STT message & transcript
  /// - `status == "clarification_required"`: surfaces `clarification.question`
  /// - `status == "completed"`: summarizes `purpose_classification`, `prudence_decision`, `eligibility_result`
  VoiceTurnResponse parseTurnResponse(Map<String, dynamic> data) {
    final sid = data['session_id'];
    if (sid is String && sid.isNotEmpty) {
      _onSessionId?.call(sid);
    }

    final status = (data['status'] ?? '').toString();
    final rawTranscript = data['transcript'];
    final transcript = rawTranscript is String && rawTranscript.trim().isNotEmpty
        ? rawTranscript.trim()
        : null;

    if (status == 'low_confidence_stt') {
      final msg = (data['message'] ?? 'Could not hear clearly. Please try again.')
          .toString();
      return VoiceTurnResponse(
        assistantReply: msg,
        transcript: transcript,
        isSimulated: false,
        proposal: const VoiceActionProposal(
          type: VoiceActionType.clarifyOnly,
          titleEn: 'Low Confidence Audio',
          titleTa: 'குரல் தெளிவாக இல்லை',
          requiresConfirmation: false,
        ),
      );
    }

    if (status == 'clarification_required') {
      final clar = data['clarification'];
      String question = 'Could you please clarify this entry?';
      if (clar is Map && clar['question'] != null) {
        question = clar['question'].toString();
      }
      return VoiceTurnResponse(
        assistantReply: question,
        transcript: transcript,
        isSimulated: false,
        proposal: const VoiceActionProposal(
          type: VoiceActionType.clarifyOnly,
          titleEn: 'Clarification Required',
          titleTa: 'விளக்கம் தேவை',
          requiresConfirmation: true,
        ),
      );
    }

    // Legacy / optional TTS field if backend ever includes it
    Uint8List? audioBytes;
    final rawAudio = data['agent_reply_audio_base64'];
    if (rawAudio is String && rawAudio.trim().isNotEmpty) {
      try {
        audioBytes = base64Decode(rawAudio.trim());
      } on FormatException catch (e) {
        AppLogger.error('TTS', 'Failed to decode agent_reply_audio_base64: $e');
      }
    }

    final replyParts = <String>[];
    if (data['agent_reply_text'] is String &&
        (data['agent_reply_text'] as String).trim().isNotEmpty) {
      replyParts.add((data['agent_reply_text'] as String).trim());
    } else {
      final purpose = data['purpose_classification'];
      final prudence = data['prudence_decision'];
      final eligibility = data['eligibility_result'];
      if (purpose != null) replyParts.add('Purpose: $purpose');
      if (prudence != null) replyParts.add('Prudence: $prudence');
      if (eligibility is Map && eligibility['summary'] != null) {
        replyParts.add(eligibility['summary'].toString());
      }
      if (replyParts.isEmpty) {
        replyParts.add('Entry recorded and processed.');
      }
    }

    return VoiceTurnResponse(
      assistantReply: replyParts.join('\n'),
      audioBytes: audioBytes,
      transcript: transcript,
      isSimulated: false,
      proposal: const VoiceActionProposal(
        type: VoiceActionType.clarifyOnly,
        titleEn: 'Intake Processed',
        titleTa: 'உள்ளீடு பதிவு செய்யப்பட்டது',
        requiresConfirmation: false,
      ),
    );
  }

  @override
  Future<VoiceTurnResponse> processUtterance({
    required String utterance,
    required String languageCode,
    required double declaredRevenueInr,
    required double supportedRevenueInr,
    bool returnAudio = true,
    CancelToken? cancelToken,
  }) async {
    final userId = await _ensureUserId();
    if (userId == null || userId.isEmpty) {
      throw const NetworkFailure(
        'Unable to create or restore business profile on the backend. Please check your connection.',
        code: 'NO_USER_ID',
      );
    }

    final sessionId = _getSessionId?.call();
    final data = await _backendService.ingestText(
      userId: userId,
      text: utterance,
      sessionId: (sessionId != null && sessionId.isNotEmpty) ? sessionId : null,
      cancelToken: cancelToken,
    );

    return parseTurnResponse(data);
  }

  /// Sends recorded audio bytes directly to `POST /ingest/voice` (`multipart/form-data`).
  Future<VoiceTurnResponse> sendAudioTurn({
    required Uint8List audioBytes,
    required String languageCode,
    String audioMimeType = 'audio/wav',
    bool returnAudio = true,
    CancelToken? cancelToken,
  }) async {
    if (audioBytes.isEmpty) {
      throw const ValidationFailure(
        'Recorded audio is empty. Please try speaking again.',
        code: 'EMPTY_AUDIO',
      );
    }
    final userId = await _ensureUserId();
    if (userId == null || userId.isEmpty) {
      throw const NetworkFailure(
        'Unable to create or restore business profile on the backend. Please check your connection.',
        code: 'NO_USER_ID',
      );
    }
    final sessionId = _getSessionId?.call();
    final data = await _backendService.ingestVoice(
      userId: userId,
      bytes: audioBytes,
      filename: 'voice.wav',
      languageCode: _toBcp47(languageCode),
      sessionId: (sessionId != null && sessionId.isNotEmpty) ? sessionId : null,
      cancelToken: cancelToken,
    );
    return parseTurnResponse(data);
  }

  /// Reads a recorded audio file from disk, sends it to `/ingest/voice`, and always
  /// deletes the temporary WAV file afterwards (including on failure).
  Future<VoiceTurnResponse> sendAudioFileTurn({
    required String recordingPath,
    required String languageCode,
    String audioMimeType = 'audio/wav',
    bool returnAudio = true,
    CancelToken? cancelToken,
  }) async {
    final file = File(recordingPath);
    try {
      if (!await file.exists()) {
        AppLogger.error('STT', 'Recorded audio file not found at $recordingPath');
        throw const ValidationFailure(
          'Recorded audio file could not be read. Please try again.',
          code: 'AUDIO_FILE_MISSING',
        );
      }
      final bytes = await file.readAsBytes();
      if (bytes.isEmpty) {
        AppLogger.error('STT', 'Recorded audio file is empty at $recordingPath');
        throw const ValidationFailure(
          'Recorded audio is empty. Please try speaking again.',
          code: 'EMPTY_AUDIO',
        );
      }
      return await sendAudioTurn(
        audioBytes: bytes,
        languageCode: languageCode,
        audioMimeType: audioMimeType,
        returnAudio: returnAudio,
        cancelToken: cancelToken,
      );
    } finally {
      try {
        if (await file.exists()) {
          await file.delete();
        }
      } catch (e) {
        AppLogger.warn('STT', 'Failed to delete temp WAV file $recordingPath: $e');
      }
    }
  }

  @override
  Future<String> transcribeAudio({
    required String? recordingPath,
    required String languageCode,
  }) async {
    if (recordingPath == null || recordingPath.isEmpty) return '';
    final turn = await sendAudioFileTurn(
      recordingPath: recordingPath,
      languageCode: languageCode,
      returnAudio: false,
    );
    return turn.transcript ?? turn.assistantReply;
  }

  @override
  Future<Uint8List?> synthesizeSpeech({
    required String text,
    required String languageCode,
  }) async {
    // Backend /ingest/* endpoints do not currently return TTS audio bytes.
    return null;
  }
}
