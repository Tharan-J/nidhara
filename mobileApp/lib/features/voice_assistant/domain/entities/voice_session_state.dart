import 'package:flutter/foundation.dart';

import '../../../business_ledger/domain/ledger_entry.dart';

/// Strict 14-state machine for the NIDHARA Voice Assistant.
/// Prevents impossible/conflicting boolean combinations.
enum VoiceSessionPhase {
  idle,
  permissionRequired,
  connecting,
  listening,
  transcribing,
  understanding,
  waitingForUserInput,
  confirmationRequired,
  executing,
  speaking,
  completed,
  offline,
  error,
  cancelled,
}

/// Allowlisted actions that AI intent recognition may propose.
enum VoiceActionType {
  navigate,
  collectProfile,
  createSaleDraft,
  createExpenseDraft,
  openDocumentScanner,
  requestSchemeMatches,
  explainEligibility,
  explainFinancialEvidence,
  retrieveJourneyStatus,
  prepareReport,
  requestConsent,
  requestApplicationApproval,
  clarifyOnly,
}

@immutable
class VoiceActionProposal {
  const VoiceActionProposal({
    required this.type,
    required this.titleEn,
    required this.titleTa,
    required this.requiresConfirmation,
    this.targetRoute,
    this.ledgerDraft,
    this.highlights = const <String>[],
  });

  final VoiceActionType type;
  final String titleEn;
  final String titleTa;
  final bool requiresConfirmation;
  final String? targetRoute;
  final LedgerDraft? ledgerDraft;
  final List<String> highlights;

  String titleForLanguage(String lang) => lang == 'ta' ? titleTa : titleEn;
}

enum VoiceSpeakerRole { assistant, user }

@immutable
class VoiceMessage {
  const VoiceMessage({
    required this.id,
    required this.role,
    required this.text,
    required this.timestamp,
    this.proposal,
    this.audioBytes,
    this.isSimulated = true,
  });

  final String id;
  final VoiceSpeakerRole role;
  final String text;
  final DateTime timestamp;
  final VoiceActionProposal? proposal;
  final Uint8List? audioBytes;
  final bool isSimulated;
}

@immutable
class VoiceTurnResponse {
  const VoiceTurnResponse({
    required this.assistantReply,
    required this.proposal,
    this.audioBytes,
    this.transcript,
    this.isSimulated = true,
  });

  final String assistantReply;
  final VoiceActionProposal proposal;
  final Uint8List? audioBytes;
  final String? transcript;
  final bool isSimulated;
}

enum AttachmentStatus { pending, uploading, uploaded, error }

@immutable
class PendingAttachmentItem {
  const PendingAttachmentItem({
    required this.id,
    required this.filename,
    required this.bytes,
    required this.sizeBytes,
    required this.extension,
    this.localPath,
    this.status = AttachmentStatus.pending,
    this.progress = 0.0,
    this.errorMessage,
  });

  final String id;
  final String filename;
  final List<int> bytes;
  final int sizeBytes;
  final String extension;
  final String? localPath;
  final AttachmentStatus status;
  final double progress;
  final String? errorMessage;

  PendingAttachmentItem copyWith({
    AttachmentStatus? status,
    double? progress,
    String? errorMessage,
  }) {
    return PendingAttachmentItem(
      id: id,
      filename: filename,
      bytes: bytes,
      sizeBytes: sizeBytes,
      extension: extension,
      localPath: localPath,
      status: status ?? this.status,
      progress: progress ?? this.progress,
      errorMessage: errorMessage ?? this.errorMessage,
    );
  }
}

@immutable
class VoiceSessionState {
  const VoiceSessionState({
    required this.phase,
    required this.messages,
    required this.amplitudes,
    this.pendingProposal,
    this.activeReplayMessageId,
    this.errorMessage,
    this.isTextInputVisible = false,
    this.attachments = const <PendingAttachmentItem>[],
  });

  final VoiceSessionPhase phase;
  final List<VoiceMessage> messages;
  final List<double> amplitudes;
  final VoiceActionProposal? pendingProposal;
  final String? activeReplayMessageId;
  final String? errorMessage;
  final bool isTextInputVisible;
  final List<PendingAttachmentItem> attachments;

  bool get isBusy =>
      phase == VoiceSessionPhase.connecting ||
      phase == VoiceSessionPhase.listening ||
      phase == VoiceSessionPhase.transcribing ||
      phase == VoiceSessionPhase.understanding ||
      phase == VoiceSessionPhase.executing;

  VoiceSessionState copyWith({
    VoiceSessionPhase? phase,
    List<VoiceMessage>? messages,
    List<double>? amplitudes,
    VoiceActionProposal? pendingProposal,
    bool clearPendingProposal = false,
    String? activeReplayMessageId,
    bool clearReplayId = false,
    String? errorMessage,
    bool clearError = false,
    bool? isTextInputVisible,
    List<PendingAttachmentItem>? attachments,
  }) {
    return VoiceSessionState(
      phase: phase ?? this.phase,
      messages: messages ?? this.messages,
      amplitudes: amplitudes ?? this.amplitudes,
      pendingProposal: clearPendingProposal
          ? null
          : (pendingProposal ?? this.pendingProposal),
      activeReplayMessageId: clearReplayId
          ? null
          : (activeReplayMessageId ?? this.activeReplayMessageId),
      errorMessage: clearError ? null : (errorMessage ?? this.errorMessage),
      isTextInputVisible: isTextInputVisible ?? this.isTextInputVisible,
      attachments: attachments ?? this.attachments,
    );
  }
}
