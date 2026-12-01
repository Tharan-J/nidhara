import 'dart:typed_data';

import '../entities/voice_session_state.dart';

/// Abstraction for Sarvam Saaras speech recognition (or demo transcript fallback).
abstract interface class SpeechRecognitionService {
  Future<String> transcribeAudio({
    required String? recordingPath,
    required String languageCode,
  });
}

/// Abstraction for Sarvam Bulbul speech synthesis (or local audio playback).
abstract interface class SpeechSynthesisService {
  Future<Uint8List?> synthesizeSpeech({
    required String text,
    required String languageCode,
  });
}

/// Abstraction for conversational intent understanding and typed action proposal.
abstract interface class VoiceRepository {
  Future<VoiceTurnResponse> processUtterance({
    required String utterance,
    required String languageCode,
    required double declaredRevenueInr,
    required double supportedRevenueInr,
  });
}
