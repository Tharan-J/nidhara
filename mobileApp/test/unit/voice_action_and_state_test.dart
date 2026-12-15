import 'dart:convert';
import 'dart:typed_data';

import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:nidhara/app/router/app_routes.dart';
import 'package:nidhara/core/errors/app_failure.dart';
import 'package:nidhara/core/network/api_client.dart';
import 'package:nidhara/core/network/nidhara_backend_service.dart';
import 'package:nidhara/core/storage/secure_token_storage.dart';
import 'package:nidhara/features/business_ledger/domain/ledger_entry.dart';
import 'package:nidhara/features/voice_assistant/data/repositories/demo_voice_repository.dart';
import 'package:nidhara/features/voice_assistant/data/repositories/remote_voice_repository.dart';
import 'package:nidhara/features/voice_assistant/data/services/audio_recorder_service.dart';
import 'package:nidhara/features/voice_assistant/domain/entities/voice_session_state.dart';
import 'package:nidhara/features/voice_assistant/domain/usecases/voice_action_router.dart';
import 'package:nidhara/features/voice_assistant/presentation/controllers/voice_session_controller.dart';
import 'package:nidhara/shared/providers/core_providers.dart';

void main() {
  group('VoiceActionRouter', () {
    const router = VoiceActionRouter();

    test('accepts allowlisted route navigation proposal', () {
      const proposal = VoiceActionProposal(
        type: VoiceActionType.navigate,
        titleEn: 'Open Schemes',
        titleTa: 'திட்டங்களைப் பார்',
        requiresConfirmation: false,
        targetRoute: AppRoutes.schemes,
      );

      expect(router.validate(proposal), equals(proposal));
    });

    test('rejects disallowed external URL or arbitrary route', () {
      const badProposal = VoiceActionProposal(
        type: VoiceActionType.navigate,
        titleEn: 'Bad Route',
        titleTa: 'Bad Route',
        requiresConfirmation: false,
        targetRoute: 'https://evil.example/steal',
      );

      expect(
        () => router.validate(badProposal),
        throwsA(isA<ValidationFailure>()),
      );
    });

    test('rejects unconfirmed financial sale draft', () {
      final unconfirmedSale = VoiceActionProposal(
        type: VoiceActionType.createSaleDraft,
        titleEn: 'Unconfirmed Sale',
        titleTa: 'Unconfirmed Sale',
        requiresConfirmation: false,
        ledgerDraft: LedgerDraft(
          idempotencyKey: 'k-1',
          type: LedgerEntryType.sale,
          category: LedgerCategory.cashSale,
          amountInr: 5000,
          date: DateTime(2026, 12, 1),
          description: 'Tailoring sale',
        ),
      );

      expect(
        () => router.validate(unconfirmedSale),
        throwsA(isA<ValidationFailure>()),
      );
    });
  });

  group('DemoVoiceRepository Tamil & English intents', () {
    const repo = DemoVoiceRepository();

    test('parses Tamil 5000 sale utterance into confirmation draft', () async {
      final res = await repo.processUtterance(
        utterance: 'இன்னைக்கு 5000 ரூபாய் வியாபாரம் ஆச்சு',
        languageCode: 'ta',
        declaredRevenueInr: 80000,
        supportedRevenueInr: 25000,
      );

      expect(res.proposal.type, VoiceActionType.createSaleDraft);
      expect(res.proposal.requiresConfirmation, isTrue);
      expect(res.proposal.ledgerDraft?.amountInr, 5000);
    });

    test('parses Tamil fabric expense utterance into expense draft', () async {
      final res = await repo.processUtterance(
        utterance: 'துணி வாங்க 2000 ரூபாய் செலவு ஆச்சு',
        languageCode: 'ta',
        declaredRevenueInr: 80000,
        supportedRevenueInr: 25000,
      );

      expect(res.proposal.type, VoiceActionType.createExpenseDraft);
      expect(res.proposal.requiresConfirmation, isTrue);
      expect(res.proposal.ledgerDraft?.amountInr, 2000);
    });

    test('separates declared and supported income in reply', () async {
      final res = await repo.processUtterance(
        utterance: 'என்னோட வருமானம் எவ்வளவு?',
        languageCode: 'ta',
        declaredRevenueInr: 80000,
        supportedRevenueInr: 25000,
      );

      expect(res.proposal.type, VoiceActionType.explainFinancialEvidence);
      expect(res.assistantReply, contains('₹80,000'));
      expect(res.assistantReply, contains('₹25,000'));
    });
  });

  group('VoiceSessionController state machine', () {
    test(
      'transitions through confirmationRequired -> completed on sale confirm',
      () async {
        final container = ProviderContainer(
          overrides: [
            voiceRepositoryProvider.overrideWithValue(
              const DemoVoiceRepository(),
            ),
          ],
        );
        addTearDown(container.dispose);

        final ctrl = container.read(voiceSessionControllerProvider.notifier);
        expect(
          container.read(voiceSessionControllerProvider).phase,
          VoiceSessionPhase.idle,
        );

        await ctrl.submitUtterance('Today I had 5000 rupees sales');
        expect(
          container.read(voiceSessionControllerProvider).phase,
          VoiceSessionPhase.confirmationRequired,
        );
        expect(
          container.read(voiceSessionControllerProvider).pendingProposal,
          isNotNull,
        );

        final beforeCount = container
            .read(businessLedgerProvider)
            .entries
            .length;
        await ctrl.confirmPendingProposal();
        expect(
          container.read(voiceSessionControllerProvider).phase,
          VoiceSessionPhase.completed,
        );
        expect(
          container.read(businessLedgerProvider).entries.length,
          beforeCount + 1,
        );
      },
    );

    test('enters offline phase when offline mode is active', () async {
      final container = ProviderContainer();
      addTearDown(container.dispose);

      container.read(isOfflineProvider.notifier).setOffline(true);
      await container
          .read(voiceSessionControllerProvider.notifier)
          .startListening();

      expect(
        container.read(voiceSessionControllerProvider).phase,
        VoiceSessionPhase.offline,
      );
    });
  });

  group('RemoteVoiceRepository backend /turns contract', () {
    RemoteVoiceRepository buildRepo() {
      final backend = NidharaBackendService(
        apiClient: ApiClient(tokenStorage: SecureTokenStorage()),
      );
      return RemoteVoiceRepository(
        backendService: backend,
        ensureSession: () async => 'isess_test',
      );
    }

    test('parses agent_reply_text, agent_reply_audio_base64, and transcript', () {
      final repo = buildRepo();
      final sampleWav = Uint8List.fromList(<int>[82, 73, 70, 70, 1, 2, 3, 4]);
      final res = repo.parseTurnResponse(<String, dynamic>{
        'turn_id': 'turn_123',
        'transcript': 'My sales today are 5000',
        'agent_reply_text': 'Recorded your sales figure.',
        'agent_reply_audio_base64': base64Encode(sampleWav),
      });

      expect(res.isSimulated, isFalse);
      expect(res.transcript, 'My sales today are 5000');
      expect(res.assistantReply, 'Recorded your sales figure.');
      expect(res.audioBytes, sampleWav);
    });

    test('throws ServerFailure when agent_reply_text is missing', () {
      final repo = buildRepo();
      expect(
        () => repo.parseTurnResponse(<String, dynamic>{'turn_id': 'turn_123'}),
        throwsA(isA<ServerFailure>()),
      );
    });

    test('throws ServerFailure when agent_reply_audio_base64 is malformed', () {
      final repo = buildRepo();
      expect(
        () => repo.parseTurnResponse(<String, dynamic>{
          'agent_reply_text': 'Hello',
          'agent_reply_audio_base64': '!!!not-valid-base64!!!',
        }),
        throwsA(isA<ServerFailure>()),
      );
    });

    test('recorder MIME type matches backend WAV STT contract', () {
      expect(AudioRecorderService.mimeType, 'audio/wav');
    });
  });
}
