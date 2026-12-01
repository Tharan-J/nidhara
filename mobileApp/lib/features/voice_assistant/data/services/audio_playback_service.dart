import 'dart:async';
import 'dart:typed_data';

import 'package:just_audio/just_audio.dart';

/// Wraps `just_audio` for speech playback and manages simulated playback timing
/// when backend Sarvam Bulbul audio bytes are not yet connected.
class AudioPlaybackService {
  AudioPlaybackService({AudioPlayer? player})
    : _player = player ?? AudioPlayer();

  final AudioPlayer _player;
  Timer? _simulatedTimer;

  Future<void> playBytesOrSimulate({
    Uint8List? audioBytes,
    Duration simulatedDuration = const Duration(milliseconds: 1600),
    required void Function() onComplete,
  }) async {
    await stop();
    if (audioBytes != null && audioBytes.isNotEmpty) {
      try {
        await _player.setAudioSource(_MemoryAudioSource(audioBytes));
        await _player.play();
        onComplete();
        return;
      } catch (_) {
        // Fall through to simulated playback timer when platform codec is absent.
      }
    }

    _simulatedTimer = Timer(simulatedDuration, onComplete);
  }

  Future<void> stop() async {
    _simulatedTimer?.cancel();
    _simulatedTimer = null;
    try {
      await _player.stop();
    } catch (_) {
      // Ignore in test environments without native player channel.
    }
  }

  Future<void> dispose() async {
    await stop();
    try {
      await _player.dispose();
    } catch (_) {
      // Ignore cleanup errors.
    }
  }
}

class _MemoryAudioSource extends StreamAudioSource {
  _MemoryAudioSource(this._bytes);
  final Uint8List _bytes;

  @override
  Future<StreamAudioResponse> request([int? start, int? end]) async {
    final s = start ?? 0;
    final e = end ?? _bytes.length;
    return StreamAudioResponse(
      sourceLength: _bytes.length,
      contentLength: e - s,
      offset: s,
      stream: Stream.value(_bytes.sublist(s, e)),
      contentType: 'audio/wav',
    );
  }
}
