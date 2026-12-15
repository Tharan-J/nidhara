import 'dart:convert';
import 'dart:io';
import 'dart:typed_data';

import 'package:dio/dio.dart';

import '../../../../core/errors/app_failure.dart';
import '../../../../core/logging/app_logger.dart';
import '../../../../core/network/nidhara_backend_service.dart';
import '../../domain/entities/voice_session_state.dart';
import '../../domain/repositories/voice_repository.dart';

/// Live remote implementation for NIDHARA FastAPI Intake Agent + Sarvam AI.
///
/// All Sarvam LLM, Saaras ASR, and Bulbul TTS credentials remain strictly on
/// the FastAPI backend.
class RemoteVoiceRepository
    implements
        VoiceRepository,
        SpeechRecognitionService,
        SpeechSynthesisService {
  RemoteVoiceRepository({
    required NidharaBackendService backendService,
    required Future<String?> Function() ensureSession,
  }) : _backendService = backendService,
       _ensureSession = ensureSession;

  final NidharaBackendService _backendService;
  final Future<String?> Function() _ensureSession;

  String _toBcp47(String languageCode) {
    if (languageCode.contains('-')) return languageCode;
    return '$languageCode-IN';
  }

  /// Parses the backend `/api/v1/intake/sessions/{id}/turns` contract:
  /// `agent_reply_text`, `agent_reply_audio_base64`, and optional `transcript`.
  VoiceTurnResponse parseTurnResponse(Map<String, dynamic> data) {
    final rawReply = data['agent_reply_text'];
    final reply = rawReply is String ? rawReply.trim() : '';
    if (reply.isEmpty) {
      AppLogger.error(
        'VOICE',
        'Missing agent_reply_text in /turns response keys=${data.keys.toList()}',
      );
      throw const ServerFailure(
        'Backend response did not include agent_reply_text.',
        code: 'INVALID_TURN_RESPONSE',
      );
    }

    Uint8List? audioBytes;
    final rawAudio = data['agent_reply_audio_base64'];
    if (rawAudio is String && rawAudio.trim().isNotEmpty) {
      try {
        audioBytes = base64Decode(rawAudio.trim());
      } on FormatException catch (e) {
        AppLogger.error('TTS', 'Failed to decode agent_reply_audio_base64: $e');
        throw const ServerFailure(
          'Backend returned malformed TTS audio data.',
          code: 'INVALID_TTS_AUDIO',
        );
      }
    }

    final rawTranscript = data['transcript'];
    final transcript = rawTranscript is String && rawTranscript.trim().isNotEmpty
        ? rawTranscript.trim()
        : null;

    return VoiceTurnResponse(
      assistantReply: reply,
      audioBytes: audioBytes,
      transcript: transcript,
      isSimulated: false,
      proposal: const VoiceActionProposal(
        type: VoiceActionType.clarifyOnly,
        titleEn: 'Intake Turn Recorded',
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
    final sessionId = await _ensureSession();
    if (sessionId == null || sessionId.isEmpty) {
      throw const NetworkFailure(
        'Unable to start an intake session with the backend. Please check your connection.',
        code: 'NO_SESSION',
      );
    }

    final data = await _backendService.sendIntakeTurn(
      sessionId: sessionId,
      text: utterance,
      languageHint: _toBcp47(languageCode),
      returnAudio: returnAudio,
      cancelToken: cancelToken,
    );

    return parseTurnResponse(data);
  }

  /// Sends recorded audio bytes (base64-encoded) directly to the Intake Agent
  /// `/turns` endpoint for Sarvam STT + LLM + optional TTS.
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
    final sessionId = await _ensureSession();
    if (sessionId == null || sessionId.isEmpty) {
      throw const NetworkFailure(
        'Unable to start an intake session with the backend. Please check your connection.',
        code: 'NO_SESSION',
      );
    }
    final data = await _backendService.sendIntakeTurn(
      sessionId: sessionId,
      audioBase64: base64Encode(audioBytes),
      audioMimeType: audioMimeType,
      languageHint: _toBcp47(languageCode),
      returnAudio: returnAudio,
      cancelToken: cancelToken,
    );
    return parseTurnResponse(data);
  }

  /// Reads a recorded audio file from disk, sends it to `/turns`, and always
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
    final turn = await processUtterance(
      utterance: text,
      languageCode: languageCode,
      declaredRevenueInr: 0,
      supportedRevenueInr: 0,
      returnAudio: true,
    );
    return turn.audioBytes;
  }
}
