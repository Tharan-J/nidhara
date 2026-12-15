import 'dart:async';
import 'dart:io';
import 'dart:typed_data';

import 'package:just_audio/just_audio.dart';
import 'package:path_provider/path_provider.dart';

import '../../../../core/logging/app_logger.dart';

/// Wraps `just_audio` for real WAV speech playback via temporary file source
/// and reliable `ProcessingState.completed` tracking.
class AudioPlaybackService {
  AudioPlaybackService({AudioPlayer? player})
    : _player = player ?? AudioPlayer();

  final AudioPlayer _player;
  StreamSubscription<PlayerState>? _stateSubscription;
  Timer? _simulatedTimer;
  File? _tempAudioFile;

  /// Plays real WAV audio bytes returned by the backend TTS engine.
  ///
  /// Does NOT fall back to simulated playback on error; logs details and
  /// invokes [onError] so the caller can surface a real failure state.
  Future<void> playBytes({
    required Uint8List audioBytes,
    required void Function() onComplete,
    required void Function(Object error) onError,
  }) async {
    await stop();
    if (audioBytes.isEmpty) {
      final err = StateError('TTS audio payload is empty.');
      AppLogger.error('TTS', err.toString());
      onError(err);
      return;
    }

    try {
      final dir = await getTemporaryDirectory();
      final file = File(
        '${dir.path}${Platform.pathSeparator}nidhara_tts_${DateTime.now().millisecondsSinceEpoch}.wav',
      );
      await file.writeAsBytes(audioBytes, flush: true);
      _tempAudioFile = file;

      var completed = false;
      await _stateSubscription?.cancel();
      _stateSubscription = _player.playerStateStream.listen(
        (playerState) {
          if (!completed &&
              playerState.processingState == ProcessingState.completed) {
            completed = true;
            AppLogger.info('TTS', 'Audio playback completed.');
            onComplete();
          }
        },
        onError: (Object error) {
          AppLogger.error('TTS', 'Audio playback stream error: $error');
          if (!completed) {
            completed = true;
            onError(error);
          }
        },
      );

      await _player.setFilePath(file.path);
      AppLogger.info(
        'TTS',
        'Starting WAV playback (${audioBytes.length} bytes).',
      );
      await _player.play();
    } catch (e) {
      AppLogger.error('TTS', 'Failed to play TTS audio bytes: $e');
      await _cleanupTempFile();
      onError(e);
    }
  }

  /// Demo-mode only timer to simulate speaking state when no live backend audio
  /// is available.
  Future<void> simulatePlayback({
    Duration duration = const Duration(milliseconds: 1600),
    required void Function() onComplete,
  }) async {
    await stop();
    _simulatedTimer = Timer(duration, onComplete);
  }

  Future<void> _cleanupTempFile() async {
    final file = _tempAudioFile;
    _tempAudioFile = null;
    if (file != null) {
      try {
        if (await file.exists()) {
          await file.delete();
        }
      } catch (e) {
        AppLogger.warn('TTS', 'Failed to delete temp TTS file: $e');
      }
    }
  }

  Future<void> stop() async {
    _simulatedTimer?.cancel();
    _simulatedTimer = null;
    await _stateSubscription?.cancel();
    _stateSubscription = null;
    try {
      await _player.stop();
    } catch (e) {
      AppLogger.warn('TTS', 'Audio player stop error: $e');
    }
    await _cleanupTempFile();
  }

  Future<void> dispose() async {
    await stop();
    try {
      await _player.dispose();
    } catch (e) {
      AppLogger.warn('TTS', 'Audio player dispose error: $e');
    }
  }
}
