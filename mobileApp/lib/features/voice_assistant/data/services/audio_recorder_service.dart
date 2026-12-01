import 'dart:async';
import 'dart:io';

import 'package:path_provider/path_provider.dart';
import 'package:record/record.dart';

/// Wraps the `record` package for foreground-only microphone capture.
///
/// Never records continuously in the background and degrades gracefully on
/// emulators or test harnesses lacking audio hardware.
class AudioRecorderService {
  AudioRecorderService({AudioRecorder? recorder})
    : _recorder = recorder ?? AudioRecorder();

  final AudioRecorder _recorder;
  StreamSubscription<Amplitude>? _ampSubscription;
  bool _isRecording = false;

  bool get isRecording => _isRecording;

  Future<bool> startRecording({
    required void Function(double normalizedAmplitude) onAmplitude,
  }) async {
    try {
      final hasPerm = await _recorder.hasPermission();
      if (!hasPerm) return false;

      final dir = await getTemporaryDirectory();
      final path =
          '${dir.path}${Platform.pathSeparator}nidhara_voice_${DateTime.now().millisecondsSinceEpoch}.m4a';

      await _recorder.start(
        const RecordConfig(encoder: AudioEncoder.aacLc, bitRate: 64000),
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
    } catch (_) {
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
    } catch (_) {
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
      } catch (_) {
        // Ignore cleanup errors.
      }
    }
  }

  Future<void> dispose() async {
    await cancel();
    try {
      await _recorder.dispose();
    } catch (_) {
      // Ignore cleanup errors.
    }
  }
}
