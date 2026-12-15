import 'dart:async';
import 'dart:io';

import 'package:path_provider/path_provider.dart';
import 'package:record/record.dart';

import '../../../../core/logging/app_logger.dart';

/// Wraps the `record` package for foreground-only microphone capture.
///
/// Records 16 kHz mono PCM WAV (`audio/wav`) to match the backend
/// `SarvamVoiceAdapter` STT contract (including header-based duration detection).
class AudioRecorderService {
  AudioRecorderService({AudioRecorder? recorder})
    : _recorder = recorder ?? AudioRecorder();

  final AudioRecorder _recorder;
  StreamSubscription<Amplitude>? _ampSubscription;
  bool _isRecording = false;

  /// MIME type matching the recorded file format.
  static const String mimeType = 'audio/wav';

  bool get isRecording => _isRecording;

  Future<bool> startRecording({
    required void Function(double normalizedAmplitude) onAmplitude,
  }) async {
    try {
      final hasPerm = await _recorder.hasPermission();
      if (!hasPerm) {
        AppLogger.warn('STT', 'Microphone permission not granted.');
        return false;
      }

      final dir = await getTemporaryDirectory();
      final path =
          '${dir.path}${Platform.pathSeparator}nidhara_voice_${DateTime.now().millisecondsSinceEpoch}.wav';

      await _recorder.start(
        const RecordConfig(
          encoder: AudioEncoder.wav,
          sampleRate: 16000,
          numChannels: 1,
        ),
        path: path,
      );
      _isRecording = true;

      _ampSubscription?.cancel();
      _ampSubscription = _recorder
          .onAmplitudeChanged(const Duration(milliseconds: 120))
          .listen((amp) {
            // Map dBFS (-60..0) to 0.15..1.0 for smooth waveform painting.
            final normalized = ((amp.current + 55) / 55).clamp(0.15, 1.0);
            onAmplitude(normalized);
          });
      return true;
    } catch (e) {
      AppLogger.error('STT', 'Failed to start WAV recording: $e');
      _isRecording = false;
      return false;
    }
  }

  Future<String?> stopRecording() async {
    await _ampSubscription?.cancel();
    _ampSubscription = null;
    if (!_isRecording) return null;
    _isRecording = false;
    try {
      return await _recorder.stop();
    } catch (e) {
      AppLogger.error('STT', 'Failed to stop recording: $e');
      return null;
    }
  }

  Future<void> cancel() async {
    await _ampSubscription?.cancel();
    _ampSubscription = null;
    if (_isRecording) {
      _isRecording = false;
      try {
        await _recorder.cancel();
      } catch (e) {
        AppLogger.warn('STT', 'Error cancelling recording: $e');
      }
    }
  }

  Future<void> dispose() async {
    await cancel();
    try {
      await _recorder.dispose();
    } catch (e) {
      AppLogger.warn('STT', 'Error disposing recorder: $e');
    }
  }
}
