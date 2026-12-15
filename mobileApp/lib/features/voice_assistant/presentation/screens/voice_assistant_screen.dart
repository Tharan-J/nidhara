import 'package:file_picker/file_picker.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../../../app/router/app_routes.dart';
import '../../../../app/theme/app_motion.dart';
import '../../../../app/theme/app_radius.dart';
import '../../../../app/theme/app_spacing.dart';
import '../../../../app/theme/theme_extensions.dart';
import '../../../../core/utils/currency_formatter.dart';
import '../../../../l10n/app_localizations.dart';
import '../../../../shared/providers/core_providers.dart';
import '../../../../shared/widgets/financial_widgets.dart';
import '../../../../shared/widgets/motion_widgets.dart';
import '../../../../shared/widgets/nidhara_common_widgets.dart';
import '../../../../shared/widgets/nidhara_logo_mark.dart';
import '../../../../shared/widgets/nidhara_scaffold.dart';
import '../../../../shared/widgets/voice_widgets.dart';
import '../../domain/entities/voice_session_state.dart';
import '../controllers/voice_session_controller.dart';

/// Screen 07 — Primary Voice Assistant Experience.
class VoiceAssistantScreen extends ConsumerStatefulWidget {
  const VoiceAssistantScreen({super.key});

  @override
  ConsumerState<VoiceAssistantScreen> createState() =>
      _VoiceAssistantScreenState();
}

class _VoiceAssistantScreenState extends ConsumerState<VoiceAssistantScreen> {
  final TextEditingController _textController = TextEditingController();
  final ScrollController _scrollController = ScrollController();

  Future<void> _pickMultiFileAttachments() async {
    try {
      final files = await FilePicker.pickFiles(
        type: FileType.custom,
        allowedExtensions: const <String>['pdf', 'jpg', 'jpeg', 'png'],
      );
      if (files.isNotEmpty) {
        final items = <PendingAttachmentItem>[];
        for (final file in files) {
          final bytes = await file.readAsBytes();
          items.add(
            PendingAttachmentItem(
              id: 'att-${DateTime.now().microsecondsSinceEpoch}-${file.name}',
              filename: file.name,
              bytes: bytes,
              sizeBytes: bytes.length,
              extension: file.name.contains('.')
                  ? file.name.split('.').last
                  : 'file',
              localPath: file.path,
            ),
          );
        }
        if (items.isNotEmpty) {
          final ctrl = ref.read(voiceSessionControllerProvider.notifier);
          ctrl.addAttachments(items);
          await ctrl.uploadAttachments();
        }
      }
    } catch (e) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text('Could not select files: $e')),
      );
    }
  }

  @override
  void dispose() {
    _textController.dispose();
    _scrollController.dispose();
    super.dispose();
  }

  void _scrollToBottom() {
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (_scrollController.hasClients) {
        _scrollController.animateTo(
          _scrollController.position.maxScrollExtent,
          duration: const Duration(milliseconds: 240),
          curve: Curves.easeOut,
        );
      }
    });
  }

  String _phaseStatusText(VoiceSessionPhase phase, AppLocalizations l10n) {
    return switch (phase) {
      VoiceSessionPhase.idle => l10n.voiceIdle,
      VoiceSessionPhase.permissionRequired => l10n.voicePermissionNeeded,
      VoiceSessionPhase.connecting => 'Connecting...',
      VoiceSessionPhase.listening => l10n.voiceListening,
      VoiceSessionPhase.transcribing => 'Transcribing speech...',
      VoiceSessionPhase.understanding => l10n.voiceThinking,
      VoiceSessionPhase.waitingForUserInput => l10n.voiceIdle,
      VoiceSessionPhase.confirmationRequired => l10n.voiceConfirmTitle,
      VoiceSessionPhase.executing => 'Saving...',
      VoiceSessionPhase.speaking => l10n.voiceSpeaking,
      VoiceSessionPhase.completed => 'Ready for your next question',
      VoiceSessionPhase.offline => l10n.voiceOffline,
      VoiceSessionPhase.error => 'Something went wrong — please retry or type',
      VoiceSessionPhase.cancelled => 'Conversation paused',
    };
  }

  Future<void> _showConfirmationModal(VoiceActionProposal proposal) async {
    final l10n = AppLocalizations.of(context);
    final controller = ref.read(voiceSessionControllerProvider.notifier);
    final draft = proposal.ledgerDraft;

    await showModalBottomSheet<void>(
      context: context,
      isScrollControlled: true,
      isDismissible: false,
      shape: const RoundedRectangleBorder(
        borderRadius: BorderRadius.vertical(top: Radius.circular(24)),
      ),
      builder: (sheetContext) {
        return ConfirmationSheet(
          title: l10n.voiceConfirmTitle,
          description: 'NIDHARA never writes financial records without your confirmation.',
          details: <String, String>{
            if (draft != null) ...<String, String>{
              'Type': draft.type.name.toUpperCase(),
              'Amount': CurrencyFormatter.formatInr(draft.amountInr),
              'Category': draft.category.labelForLanguage(
                ref.read(languageProvider).code,
              ),
              'Note': draft.description,
              'Status': 'Self-declared until bill/UPI linked',
            } else
              'Action': proposal.titleForLanguage(
                ref.read(languageProvider).code,
              ),
          },
          confirmLabel: l10n.confirmAction,
          cancelLabel: l10n.cancelAction,
          onConfirm: () {
            Navigator.of(sheetContext).pop();
            controller.confirmPendingProposal();
          },
          onCancel: () {
            Navigator.of(sheetContext).pop();
            controller.cancelPendingOrActive();
          },
        );
      },
    );
  }

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context);
    final colors = context.nidharaColors;
    final lang = ref.watch(languageProvider);
    final sessionState = ref.watch(voiceSessionControllerProvider);
    final controller = ref.read(voiceSessionControllerProvider.notifier);

    ref.listen<VoiceSessionState>(voiceSessionControllerProvider, (prev, next) {
      if (prev?.messages.length != next.messages.length) {
        _scrollToBottom();
      }
      if (prev?.phase != VoiceSessionPhase.confirmationRequired &&
          next.phase == VoiceSessionPhase.confirmationRequired &&
          next.pendingProposal != null) {
        _showConfirmationModal(next.pendingProposal!);
      }
    });

    final quickPrompts = lang.code == 'ta'
        ? const <String>[
            'இன்னைக்கு 5000 ரூபாய் வியாபாரம் ஆச்சு',
            'துணி வாங்க 2000 ரூபாய் செலவு ஆச்சு',
            'என்ன திட்டம் எனக்கு கிடைக்கும்?',
            'என்னோட வருமானம் எவ்வளவு?',
            'எனக்கு கடன் வேணும்',
            'இந்த பில்லை சேமிச்சுக்கோ',
          ]
        : const <String>[
            'Today I had 5000 rupees sales',
            'Spent 2000 rupees to buy fabric',
            'Which scheme fits my business?',
            'How much is my income?',
            'I need a business loan',
            'Upload a bill',
          ];

    final isListening = sessionState.phase == VoiceSessionPhase.listening;

    return NidharaScaffold(
      appBar: NidharaAppBar(
        title: l10n.voiceTitle,
        leading: AccessibleIconButton(
          icon: Icons.close_rounded,
          tooltip: l10n.voiceEndConversation,
          onPressed: () {
            controller.cancelPendingOrActive();
            context.pop();
          },
        ),
        actions: <Widget>[
          TextButton(
            onPressed: () {
              controller.cancelPendingOrActive();
              context.pop();
            },
            child: Text(l10n.voiceEndConversation),
          ),
        ],
      ),
      body: Column(
        children: <Widget>[
          // Friendly Assistant Header + Demo Notice
          Padding(
            padding: const EdgeInsets.fromLTRB(16, 4, 16, 8),
            child: NidharaCard(
              backgroundColor: colors.mintSurface,
              padding: const EdgeInsets.all(12),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: <Widget>[
                  Row(
                    children: <Widget>[
                      const NidharaLogoMark(size: 38),
                      const SizedBox(width: AppSpacing.sm),
                      Expanded(
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: <Widget>[
                            Text(
                              '${l10n.appName} • ${lang.nativeName}',
                              style: Theme.of(context).textTheme.titleMedium,
                            ),
                            Text(
                              _phaseStatusText(sessionState.phase, l10n),
                              style: Theme.of(context).textTheme.bodySmall
                                  ?.copyWith(color: colors.forestGreen),
                            ),
                          ],
                        ),
                      ),
                      if (sessionState.isBusy)
                        TextButton(
                          onPressed: controller.cancelPendingOrActive,
                          child: Text(l10n.cancelAction),
                        ),
                    ],
                  ),
                ],
              ),
            ),
          ),

          if (sessionState.phase == VoiceSessionPhase.permissionRequired)
            Padding(
              padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 4),
              child: NidharaCard(
                backgroundColor: colors.inProgressBackground,
                padding: const EdgeInsets.all(12),
                child: Row(
                  children: <Widget>[
                    Icon(Icons.mic_off_rounded, color: colors.inProgressText),
                    const SizedBox(width: 8),
                    Expanded(
                      child: Text(
                        l10n.voicePermissionNeeded,
                        style: Theme.of(context).textTheme.bodySmall
                            ?.copyWith(color: colors.inProgressText),
                      ),
                    ),
                    TextButton(
                      onPressed: () => ref
                          .read(permissionServiceProvider)
                          .openDeviceSettings(),
                      child: const Text('Settings'),
                    ),
                  ],
                ),
              ),
            ),

          if (sessionState.phase == VoiceSessionPhase.error &&
              sessionState.errorMessage != null)
            Padding(
              padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 4),
              child: ErrorState(
                message: sessionState.errorMessage!,
                retryLabel: l10n.retryAction,
                onRetry: controller.resetToIdle,
              ),
            ),

          // Conversation Timeline
          Expanded(
            child: ListView.separated(
              controller: _scrollController,
              padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 10),
              itemCount: sessionState.messages.length,
              separatorBuilder: (_, _) => const SizedBox(height: AppSpacing.sm),
              itemBuilder: (context, index) {
                final msg = sessionState.messages[index];
                if (msg.role == VoiceSpeakerRole.user) {
                  return UserMessageBubble(text: msg.text);
                }

                final proposal = msg.proposal;
                final hasActionCard =
                    proposal != null &&
                    proposal.targetRoute != null &&
                    AppRoutes.voiceNavigableRoutes.contains(
                      proposal.targetRoute,
                    );

                return AssistantMessageBubble(
                  text: msg.text,
                  replayLabel: l10n.voiceReplay,
                  isSpeaking: sessionState.activeReplayMessageId == msg.id,
                  onReplay: () => controller.replayMessage(msg),
                  footer: hasActionCard
                      ? OutlinedButton.icon(
                          onPressed: () => context.push(proposal.targetRoute!),
                          icon: const Icon(
                            Icons.arrow_forward_rounded,
                            size: 18,
                          ),
                          label: Text(proposal.titleForLanguage(lang.code)),
                        )
                      : proposal != null &&
                            proposal.requiresConfirmation &&
                            sessionState.pendingProposal != null
                      ? ElevatedButton(
                          onPressed: () => _showConfirmationModal(proposal),
                          child: Text(proposal.titleForLanguage(lang.code)),
                        )
                      : null,
                );
              },
            ),
          ),

          // Attachment Tray (Multi-file Previews & Upload Progress)
          if (sessionState.attachments.isNotEmpty)
            Container(
              height: 58,
              margin: const EdgeInsets.fromLTRB(16, 0, 16, 8),
              child: ListView.separated(
                scrollDirection: Axis.horizontal,
                itemCount: sessionState.attachments.length,
                separatorBuilder: (_, _) => const SizedBox(width: 8),
                itemBuilder: (context, index) {
                  final item = sessionState.attachments[index];
                  final isPdf = item.extension.toLowerCase() == 'pdf';
                  final sizeKb = (item.sizeBytes / 1024).round();
                  return Container(
                    padding: const EdgeInsets.symmetric(
                      horizontal: 10,
                      vertical: 6,
                    ),
                    decoration: BoxDecoration(
                      color: colors.whiteCard,
                      borderRadius: BorderRadius.circular(12),
                      border: Border.all(color: colors.cardBorder),
                    ),
                    child: Row(
                      mainAxisSize: MainAxisSize.min,
                      children: <Widget>[
                        Icon(
                          isPdf
                              ? Icons.picture_as_pdf_rounded
                              : Icons.image_rounded,
                          color: colors.forestGreen,
                          size: 20,
                        ),
                        const SizedBox(width: 6),
                        Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          mainAxisAlignment: MainAxisAlignment.center,
                          children: <Widget>[
                            SizedBox(
                              width: 110,
                              child: Text(
                                item.filename,
                                maxLines: 1,
                                overflow: TextOverflow.ellipsis,
                                style: Theme.of(context).textTheme.labelMedium,
                              ),
                            ),
                            Row(
                              children: <Widget>[
                                Text(
                                  '${sizeKb}KB',
                                  style: Theme.of(context).textTheme.bodySmall,
                                ),
                                const SizedBox(width: 4),
                                if (item.status == AttachmentStatus.uploading)
                                  SizedBox(
                                    width: 32,
                                    child: LinearProgressIndicator(
                                      value: item.progress,
                                      minHeight: 3,
                                      color: colors.forestGreen,
                                    ),
                                  )
                                else if (item.status ==
                                    AttachmentStatus.uploaded)
                                  Icon(
                                    Icons.check_circle_rounded,
                                    size: 14,
                                    color: colors.forestGreen,
                                  )
                                else if (item.status == AttachmentStatus.error)
                                  Icon(
                                    Icons.error_outline_rounded,
                                    size: 14,
                                    color: colors.inProgressText,
                                  ),
                              ],
                            ),
                          ],
                        ),
                        IconButton(
                          icon: const Icon(Icons.close_rounded, size: 16),
                          padding: EdgeInsets.zero,
                          constraints: const BoxConstraints(),
                          onPressed: () => controller.removeAttachment(item.id),
                        ),
                      ],
                    ),
                  );
                },
              ),
            ),

          // Quick Prompts + Attachment CTA
          SizedBox(
            height: 44,
            child: ListView(
              scrollDirection: Axis.horizontal,
              padding: const EdgeInsets.symmetric(horizontal: 16),
              children: <Widget>[
                ActionChip(
                  avatar: const Icon(Icons.add_a_photo_outlined, size: 16),
                  backgroundColor: colors.subtleMintSurface,
                  side: BorderSide(color: colors.forestGreen.withValues(alpha: 0.3)),
                  label: const Text('+ Attach Documents (PDF/Images)'),
                  onPressed: _pickMultiFileAttachments,
                ),
                const SizedBox(width: 8),
                ...quickPrompts.map(
                  (prompt) => Padding(
                    padding: const EdgeInsets.only(right: 8),
                    child: ActionChip(
                      backgroundColor: colors.whiteCard,
                      side: BorderSide(color: colors.cardBorder),
                      label: Text(prompt),
                      onPressed: () => controller.submitUtterance(prompt),
                    ),
                  ),
                ),
              ],
            ),
          ),
          const SizedBox(height: 8),

          // Type Instead Input Row (Accessible Alternative)
          if (sessionState.isTextInputVisible)
            Padding(
              padding: const EdgeInsets.fromLTRB(16, 0, 16, 8),
              child: Row(
                children: <Widget>[
                  IconButton(
                    icon: const Icon(Icons.add_circle_outline_rounded),
                    tooltip: 'Attach documents',
                    color: colors.forestGreen,
                    onPressed: _pickMultiFileAttachments,
                  ),
                  const SizedBox(width: 4),
                  Expanded(
                    child: TextField(
                      controller: _textController,
                      textInputAction: TextInputAction.send,
                      onSubmitted: (val) {
                        _textController.clear();
                        controller.submitUtterance(val);
                      },
                      decoration: InputDecoration(
                        hintText: l10n.voiceInputHint,
                      ),
                    ),
                  ),
                  const SizedBox(width: 8),
                  AccessibleIconButton(
                    icon: Icons.send_rounded,
                    tooltip: 'Send message',
                    color: Colors.white,
                    backgroundColor: colors.forestGreen,
                    onPressed: () {
                      final text = _textController.text;
                      _textController.clear();
                      controller.submitUtterance(text);
                    },
                  ),
                ],
              ),
            ),

          // Bottom Voice Dock: Waveform + Concentric Ripple Mic + Type Instead
          Container(
            padding: const EdgeInsets.fromLTRB(16, 10, 16, 14),
            decoration: BoxDecoration(
              color: colors.whiteCard,
              border: Border(top: BorderSide(color: colors.cardBorder)),
              borderRadius: const BorderRadius.vertical(
                top: Radius.circular(AppRadius.xl),
              ),
            ),
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: <Widget>[
                AudioWaveform(
                  amplitudes: sessionState.amplitudes,
                  isActive: isListening,
                  color: isListening
                      ? colors.sunriseOrange
                      : colors.forestGreen,
                ),
                const SizedBox(height: 6),
                Row(
                  mainAxisAlignment: MainAxisAlignment.spaceBetween,
                  children: <Widget>[
                    TextButton.icon(
                      onPressed: () => controller.toggleTextInput(
                        !sessionState.isTextInputVisible,
                      ),
                      icon: const Icon(Icons.keyboard_alt_outlined),
                      label: Text(l10n.voiceTypeInstead),
                    ),
                    VoiceRipple(
                      isActive: isListening,
                      size: 112,
                      micDiameter: 56,
                      color: isListening
                          ? colors.sunriseOrange
                          : colors.forestGreen,
                      child: TactilePressScale(
                        child: Semantics(
                          button: true,
                          label: isListening ? 'Stop listening' : l10n.speakNow,
                          child: Material(
                            color: isListening
                                ? colors.sunriseOrange
                                : colors.forestGreen,
                            shape: const CircleBorder(),
                            child: InkWell(
                              customBorder: const CircleBorder(),
                              onTap: () {
                                if (isListening) {
                                  controller.stopListeningAndProcess();
                                } else {
                                  controller.startListening();
                                }
                              },
                              child: SizedBox(
                                width: 68,
                                height: 68,
                                child: Icon(
                                  isListening
                                      ? Icons.stop_rounded
                                      : Icons.mic_rounded,
                                  color: isListening
                                      ? colors.primaryText
                                      : Colors.white,
                                  size: 32,
                                ),
                              ),
                            ),
                          ),
                        ),
                      ),
                    ),
                    TextButton.icon(
                      onPressed: () => context.push(AppRoutes.dailyLedger),
                      icon: const Icon(Icons.edit_note_rounded),
                      label: const Text('Manual'),
                    ),
                  ],
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }
}
