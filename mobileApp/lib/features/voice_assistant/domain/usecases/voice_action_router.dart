import '../../../../app/router/app_routes.dart';
import '../../../../core/errors/app_failure.dart';
import '../entities/voice_session_state.dart';

/// Controlled Voice Action Router.
///
/// Enforces an allowlist of action types, validates typed payloads,
/// and blocks arbitrary routes, URLs, or unconfirmed financial writes.
class VoiceActionRouter {
  const VoiceActionRouter();

  /// Validates that [proposal] conforms to strict safety and route rules.
  VoiceActionProposal validate(VoiceActionProposal proposal) {
    if (proposal.targetRoute != null &&
        !AppRoutes.voiceNavigableRoutes.contains(proposal.targetRoute)) {
      throw const ValidationFailure(
        'Proposed navigation route is outside the safe allowlist.',
        code: 'DISALLOWED_ROUTE',
      );
    }

    if ((proposal.type == VoiceActionType.createSaleDraft ||
            proposal.type == VoiceActionType.createExpenseDraft) &&
        !proposal.requiresConfirmation) {
      throw const ValidationFailure(
        'Financial entries always require explicit entrepreneur confirmation.',
        code: 'CONFIRMATION_REQUIRED',
      );
    }

    if (proposal.ledgerDraft != null) {
      proposal.ledgerDraft!.validate();
    }

    if (proposal.type == VoiceActionType.requestApplicationApproval &&
        !proposal.requiresConfirmation) {
      throw const ValidationFailure(
        'External sharing approval always requires explicit confirmation.',
        code: 'APPROVAL_REQUIRED',
      );
    }

    return proposal;
  }
}
