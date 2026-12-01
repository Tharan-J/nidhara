import 'dart:typed_data';

import 'package:dio/dio.dart';

import '../../../../core/network/api_client.dart';
import '../../domain/entities/voice_session_state.dart';
import '../../domain/repositories/voice_repository.dart';

/// Integration-ready remote implementation for FastAPI + Sarvam AI backend.
///
/// All Sarvam LLM, Saaras ASR, and Bulbul TTS credentials remain strictly on
/// the FastAPI backend.
class RemoteVoiceRepository
    implements
        VoiceRepository,
        SpeechRecognitionService,
        SpeechSynthesisService {
  RemoteVoiceRepository({required ApiClient apiClient})
    : _apiClient = apiClient;

  final ApiClient _apiClient;

  @override
  Future<String> transcribeAudio({
    required String? recordingPath,
    required String languageCode,
    CancelToken? cancelToken,
  }) async {
    final response = await _apiClient.post<Map<String, dynamic>>(
      '/api/v1/voice/transcribe',
      data: <String, dynamic>{
        'language_code': languageCode,
        'recording_ref': recordingPath,
      },
      cancelToken: cancelToken,
    );
    return (response.data?['transcript'] as String?) ?? '';
  }

  @override
  Future<Uint8List?> synthesizeSpeech({
    required String text,
    required String languageCode,
  }) async {
    final response = await _apiClient.post<List<int>>(
      '/api/v1/voice/synthesize',
      data: <String, dynamic>{'text': text, 'language_code': languageCode},
    );
    final bytes = response.data;
    return bytes == null ? null : Uint8List.fromList(bytes);
  }

  @override
  Future<VoiceTurnResponse> processUtterance({
    required String utterance,
    required String languageCode,
    required double declaredRevenueInr,
    required double supportedRevenueInr,
  }) async {
    final response = await _apiClient.post<Map<String, dynamic>>(
      '/api/v1/voice/turn',
      data: <String, dynamic>{
        'utterance': utterance,
        'language_code': languageCode,
      },
    );
    final data = response.data ?? const <String, dynamic>{};
    final reply =
        (data['assistant_reply'] as String?) ??
        'Please review the proposed step.';
    final rawAction = (data['action_type'] as String?) ?? 'clarifyOnly';
    final mappedType = VoiceActionType.values.firstWhere(
      (e) => e.name == rawAction,
      orElse: () => VoiceActionType.clarifyOnly,
    );

    return VoiceTurnResponse(
      assistantReply: reply,
      isSimulated: false,
      proposal: VoiceActionProposal(
        type: mappedType,
        titleEn: (data['action_title'] as String?) ?? 'Proposed Step',
        titleTa:
            (data['action_title_ta'] as String?) ?? 'பரிந்துரைக்கப்பட்ட படி',
        requiresConfirmation: (data['requires_confirmation'] as bool?) ?? false,
        targetRoute: data['target_route'] as String?,
      ),
    );
  }
}
