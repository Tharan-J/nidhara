import 'package:file_picker/file_picker.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../../../app/router/app_routes.dart';
import '../../../../app/theme/app_motion.dart';
import '../../../../app/theme/app_radius.dart';
import '../../../../app/theme/app_spacing.dart';
import '../../../../app/theme/theme_extensions.dart';
import '../../../../core/localization/supported_language.dart';
import '../../../../core/utils/currency_formatter.dart';
import '../../../../l10n/app_localizations.dart';
import '../../../../shared/providers/core_providers.dart';
import '../../../../shared/widgets/financial_widgets.dart';
import '../../../../shared/widgets/nidhara_scaffold.dart';
import '../../../../shared/widgets/voice_widgets.dart';
import '../../domain/entities/voice_session_state.dart';
import '../controllers/voice_session_controller.dart';

/// Screen 07 — Authoritative Voice Assistant Experience matching design/voice assistant/code.html.
class VoiceAssistantScreen extends ConsumerStatefulWidget {
  const VoiceAssistantScreen({super.key});

  @override
  ConsumerState<VoiceAssistantScreen> createState() =>
      _VoiceAssistantScreenState();
}

class _VoiceAssistantScreenState extends ConsumerState<VoiceAssistantScreen> {
  final TextEditingController _textController = TextEditingController();
  final ScrollController _scrollController = ScrollController();
  String? _selectedPrompt;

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
          description:
              'NIDHARA never writes financial records without your confirmation.',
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

  void _showTextInputSheet() {
    showModalBottomSheet<void>(
      context: context,
      isScrollControlled: true,
      shape: const RoundedRectangleBorder(
        borderRadius: BorderRadius.vertical(top: Radius.circular(24)),
      ),
      builder: (sheetContext) {
        return Padding(
          padding: EdgeInsets.only(
            bottom: MediaQuery.of(sheetContext).viewInsets.bottom + 16,
            top: 20,
            left: 16,
            right: 16,
          ),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: <Widget>[
              Row(
                children: <Widget>[
                  Expanded(
                    child: TextField(
                      controller: _textController,
                      autofocus: true,
                      textInputAction: TextInputAction.send,
                      onSubmitted: (val) {
                        Navigator.of(sheetContext).pop();
                        if (val.trim().isNotEmpty) {
                          _textController.clear();
                          ref
                              .read(voiceSessionControllerProvider.notifier)
                              .submitUtterance(val);
                        }
                      },
                      decoration: const InputDecoration(
                        hintText: 'Type your question or sale entry...',
                        prefixIcon: Icon(Icons.keyboard_outlined),
                      ),
                    ),
                  ),
                  const SizedBox(width: 8),
                  IconButton(
                    icon: const Icon(Icons.send_rounded),
                    color: Theme.of(context).primaryColor,
                    onPressed: () {
                      final text = _textController.text;
                      Navigator.of(sheetContext).pop();
                      if (text.trim().isNotEmpty) {
                        _textController.clear();
                        ref
                            .read(voiceSessionControllerProvider.notifier)
                            .submitUtterance(text);
                      }
                    },
                  ),
                ],
              ),
            ],
          ),
        );
      },
    );
  }

  void _showLanguageSelectorMenu() {
    showModalBottomSheet<void>(
      context: context,
      isScrollControlled: true,
      shape: const RoundedRectangleBorder(
        borderRadius: BorderRadius.vertical(top: Radius.circular(24)),
      ),
      builder: (sheetContext) {
        final currentLang = ref.watch(languageProvider);
        return SafeArea(
          child: ConstrainedBox(
            constraints: BoxConstraints(
              maxHeight: MediaQuery.of(sheetContext).size.height * 0.55,
            ),
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: <Widget>[
                const Padding(
                  padding: EdgeInsets.symmetric(vertical: 16, horizontal: 20),
                  child: Text(
                    'Select Assistant Language',
                    style: TextStyle(fontWeight: FontWeight.bold, fontSize: 16),
                  ),
                ),
                const Divider(height: 1),
                Expanded(
                  child: ListView.builder(
                    itemCount: SupportedLanguage.values.length,
                    itemBuilder: (context, index) {
                      final lang = SupportedLanguage.values[index];
                      final isSelected = currentLang == lang;
                      return ListTile(
                        title: Text(lang.nativeName),
                        subtitle: Text(lang.englishName),
                        trailing: isSelected
                            ? const Icon(
                                Icons.check_circle_rounded,
                                color: Color(0xFF0B5D3B),
                              )
                            : null,
                        onTap: () {
                          ref
                              .read(languageProvider.notifier)
                              .selectLanguage(lang);
                          Navigator.of(sheetContext).pop();
                        },
                      );
                    },
                  ),
                ),
              ],
            ),
          ),
        );
      },
    );
  }

  void _navigateToHome() {
    ref.read(voiceSessionControllerProvider.notifier).cancelPendingOrActive();
    if (context.canPop()) {
      context.pop();
    } else {
      context.go(AppRoutes.home);
    }
  }

  @override
  Widget build(BuildContext context) {
    final colors = context.nidharaColors;
    final currentLang = ref.watch(languageProvider);
    final sessionState = ref.watch(voiceSessionControllerProvider);
    final controller = ref.read(voiceSessionControllerProvider.notifier);

    ref.listen<VoiceSessionState>(voiceSessionControllerProvider, (prev, next) {
      if (prev?.phase != VoiceSessionPhase.confirmationRequired &&
          next.phase == VoiceSessionPhase.confirmationRequired &&
          next.pendingProposal != null) {
        _showConfirmationModal(next.pendingProposal!);
      }
      if ((prev?.messages.length ?? 0) != next.messages.length) {
        WidgetsBinding.instance.addPostFrameCallback((_) {
          if (_scrollController.hasClients) {
            _scrollController.animateTo(
              _scrollController.position.maxScrollExtent,
              duration: const Duration(milliseconds: 250),
              curve: Curves.easeOut,
            );
          }
        });
      }
    });

    final isListening = sessionState.phase == VoiceSessionPhase.listening;
    final isUnderstanding = sessionState.phase == VoiceSessionPhase.understanding;
    final showChatView =
        sessionState.messages.length > 1 ||
        isListening ||
        isUnderstanding ||
        sessionState.errorMessage != null;

    final promptChips = currentLang.code == 'ta'
        ? const <String>['தையல் கடன்', 'பில் பதிவேற்றம்', 'நிலை சரிபார்']
        : const <String>['Tailoring Loan', 'Upload Bills', 'Check Status'];

    return NidharaScaffold(
      body: Stack(
        children: <Widget>[
          // Subtle Ambient Background Glows
          Positioned(
            top: -60,
            left: MediaQuery.of(context).size.width / 2 - 144,
            child: Container(
              width: 288,
              height: 288,
              decoration: BoxDecoration(
                shape: BoxShape.circle,
                color: colors.mintSurface.withValues(alpha: 0.8),
              ),
            ),
          ),
          Positioned(
            top: MediaQuery.of(context).size.height * 0.33,
            right: -48,
            child: Container(
              width: 192,
              height: 192,
              decoration: const BoxDecoration(
                shape: BoxShape.circle,
                color: Color(0x80FFF1C9),
              ),
            ),
          ),

          // Main Screen Layout
          Column(
            children: <Widget>[
              const SizedBox(height: 12),
              // Top Navigation Bar (Back button -> Home, Title, Language selector)
              SafeArea(
                bottom: false,
                child: Padding(
                  padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 8),
                  child: Row(
                    mainAxisAlignment: MainAxisAlignment.spaceBetween,
                    children: <Widget>[
                      // Circular Back Button (Proceeds to Home page)
                      Material(
                        color: Colors.white.withValues(alpha: 0.75),
                        shape: const CircleBorder(),
                        child: InkWell(
                          customBorder: const CircleBorder(),
                          onTap: _navigateToHome,
                          child: Container(
                            width: 48,
                            height: 48,
                            decoration: BoxDecoration(
                              shape: BoxShape.circle,
                              border: Border.all(color: colors.cardBorder),
                            ),
                            child: Icon(
                              Icons.arrow_back_rounded,
                              color: colors.primaryText,
                              size: 22,
                            ),
                          ),
                        ),
                      ),
                      // Screen Title
                      Text(
                        'Voice Assistant',
                        style: Theme.of(context).textTheme.titleMedium?.copyWith(
                              color: colors.primaryText,
                              fontWeight: FontWeight.w700,
                            ),
                      ),
                      // Language Selector Dropdown Pill
                      Material(
                        color: Colors.white.withValues(alpha: 0.75),
                        borderRadius: AppRadius.pillRadius,
                        child: InkWell(
                          borderRadius: AppRadius.pillRadius,
                          onTap: _showLanguageSelectorMenu,
                          child: Container(
                            height: 48,
                            padding: const EdgeInsets.symmetric(horizontal: 14),
                            decoration: BoxDecoration(
                              borderRadius: AppRadius.pillRadius,
                              border: Border.all(color: colors.cardBorder),
                            ),
                            child: Row(
                              children: <Widget>[
                                Text(
                                  currentLang.nativeName,
                                  style: Theme.of(context)
                                      .textTheme
                                      .labelLarge
                                      ?.copyWith(
                                        color: colors.forestGreen,
                                        fontWeight: FontWeight.w700,
                                      ),
                                ),
                                const SizedBox(width: 4),
                                Icon(
                                  Icons.keyboard_arrow_down_rounded,
                                  size: 18,
                                  color: colors.forestGreen,
                                ),
                              ],
                            ),
                          ),
                        ),
                      ),
                    ],
                  ),
                ),
              ),

              // Centerpiece: Chat Conversation View (after first turn) or Voice-First Hero
              Expanded(
                child: showChatView
                    ? Column(
                        children: <Widget>[
                          if (isListening || isUnderstanding)
                            Padding(
                              padding: const EdgeInsets.symmetric(
                                horizontal: 20,
                                vertical: 6,
                              ),
                              child: Container(
                                padding: const EdgeInsets.symmetric(
                                  horizontal: 14,
                                  vertical: 8,
                                ),
                                decoration: BoxDecoration(
                                  color: Colors.white.withValues(alpha: 0.9),
                                  borderRadius: AppRadius.pillRadius,
                                  border: Border.all(color: colors.cardBorder),
                                ),
                                child: Row(
                                  mainAxisSize: MainAxisSize.min,
                                  children: <Widget>[
                                    SizedBox(
                                      width: 14,
                                      height: 14,
                                      child: CircularProgressIndicator(
                                        strokeWidth: 2,
                                        color: colors.forestGreen,
                                      ),
                                    ),
                                    const SizedBox(width: 8),
                                    Text(
                                      isListening
                                          ? 'Listening… speak naturally'
                                          : 'Transcribing & thinking…',
                                      style: Theme.of(context)
                                          .textTheme
                                          .labelMedium
                                          ?.copyWith(
                                            color: colors.forestGreen,
                                            fontWeight: FontWeight.w600,
                                          ),
                                    ),
                                  ],
                                ),
                              ),
                            ),
                          if (sessionState.errorMessage != null)
                            Padding(
                              padding: const EdgeInsets.symmetric(
                                horizontal: 16,
                                vertical: 4,
                              ),
                              child: Container(
                                width: double.infinity,
                                padding: const EdgeInsets.symmetric(
                                  horizontal: 12,
                                  vertical: 8,
                                ),
                                decoration: BoxDecoration(
                                  color: const Color(0xFFFEF2F2),
                                  borderRadius: BorderRadius.circular(12),
                                  border: Border.all(
                                    color: const Color(0xFFFECACA),
                                  ),
                                ),
                                child: Text(
                                  sessionState.errorMessage!,
                                  style: Theme.of(context)
                                      .textTheme
                                      .bodySmall
                                      ?.copyWith(
                                        color: const Color(0xFFB91C1C),
                                      ),
                                ),
                              ),
                            ),
                          Expanded(
                            child: ListView.builder(
                              controller: _scrollController,
                              padding: const EdgeInsets.symmetric(
                                horizontal: 16,
                                vertical: 10,
                              ),
                              itemCount: sessionState.messages.length,
                              itemBuilder: (context, index) {
                                final msg = sessionState.messages[index];
                                final isUser =
                                    msg.role == VoiceSpeakerRole.user;
                                return Align(
                                  alignment: isUser
                                      ? Alignment.centerRight
                                      : Alignment.centerLeft,
                                  child: Container(
                                    constraints: BoxConstraints(
                                      maxWidth:
                                          MediaQuery.of(context).size.width *
                                              0.78,
                                    ),
                                    margin: const EdgeInsets.only(bottom: 10),
                                    padding: const EdgeInsets.symmetric(
                                      horizontal: 14,
                                      vertical: 10,
                                    ),
                                    decoration: BoxDecoration(
                                      color: isUser
                                          ? colors.forestGreen
                                          : Colors.white.withValues(alpha: 0.94),
                                      borderRadius: BorderRadius.only(
                                        topLeft: const Radius.circular(18),
                                        topRight: const Radius.circular(18),
                                        bottomLeft: Radius.circular(
                                          isUser ? 18 : 4,
                                        ),
                                        bottomRight: Radius.circular(
                                          isUser ? 4 : 18,
                                        ),
                                      ),
                                      border: isUser
                                          ? null
                                          : Border.all(
                                              color: colors.cardBorder,
                                            ),
                                    ),
                                    child: Column(
                                      crossAxisAlignment:
                                          CrossAxisAlignment.start,
                                      children: <Widget>[
                                        Text(
                                          isUser ? 'You' : 'Nidhara',
                                          style: Theme.of(context)
                                              .textTheme
                                              .labelSmall
                                              ?.copyWith(
                                                color: isUser
                                                    ? Colors.white70
                                                    : colors.forestGreen,
                                                fontWeight: FontWeight.w700,
                                              ),
                                        ),
                                        const SizedBox(height: 3),
                                        Text(
                                          msg.text,
                                          style: Theme.of(context)
                                              .textTheme
                                              .bodyMedium
                                              ?.copyWith(
                                                color: isUser
                                                    ? Colors.white
                                                    : colors.primaryText,
                                                height: 1.35,
                                              ),
                                        ),
                                      ],
                                    ),
                                  ),
                                );
                              },
                            ),
                          ),
                        ],
                      )
                    : Center(
                        child: SingleChildScrollView(
                          child: Column(
                      mainAxisAlignment: MainAxisAlignment.center,
                      children: <Widget>[
                        // Glowing Fluid Orb & 7-Bar Waveform
                        SizedBox(
                          width: 256,
                          height: 176,
                          child: Stack(
                            alignment: Alignment.center,
                            children: <Widget>[
                              Container(
                                width: 208,
                                height: 144,
                                decoration: BoxDecoration(
                                  borderRadius: BorderRadius.circular(9999),
                                  gradient: const RadialGradient(
                                    colors: <Color>[
                                      Color(0xFFE3F2EA),
                                      Color(0x66A8F3C6),
                                      Color(0x99FFF1C9),
                                    ],
                                  ),
                                ),
                              ),
                              FrostedWaveformPill(isListening: isListening),
                            ],
                          ),
                        ),
                        const SizedBox(height: AppSpacing.md),

                        // Frosted Glass Identity Badge ("Yours Nidhara")
                        Container(
                          padding: const EdgeInsets.symmetric(
                            horizontal: 16,
                            vertical: 6,
                          ),
                          decoration: BoxDecoration(
                            color: Colors.white.withValues(alpha: 0.75),
                            borderRadius: AppRadius.pillRadius,
                            border: Border.all(color: colors.cardBorder),
                          ),
                          child: Row(
                            mainAxisSize: MainAxisSize.min,
                            children: <Widget>[
                              Container(
                                width: 8,
                                height: 8,
                                decoration: BoxDecoration(
                                  shape: BoxShape.circle,
                                  color: colors.leafGreen,
                                ),
                              ),
                              const SizedBox(width: 6),
                              Text(
                                'Yours Nidhara',
                                style: Theme.of(context)
                                    .textTheme
                                    .labelMedium
                                    ?.copyWith(
                                      color: colors.secondaryText,
                                      fontWeight: FontWeight.w600,
                                    ),
                              ),
                            ],
                          ),
                        ),
                        const SizedBox(height: AppSpacing.md),

                        // Hero Headline
                        Text(
                          'Speak your business',
                          textAlign: TextAlign.center,
                          style: Theme.of(context)
                              .textTheme
                              .headlineMedium
                              ?.copyWith(
                                color: colors.primaryText,
                                fontWeight: FontWeight.w800,
                              ),
                        ),
                        const SizedBox(height: AppSpacing.xs),

                        // Dynamic Subtext
                        Padding(
                          padding: const EdgeInsets.symmetric(horizontal: 32),
                          child: Text(
                            _selectedPrompt != null
                                ? 'Helping you with "$_selectedPrompt"…'
                                : (isListening
                                    ? 'Listening… speak naturally in your language.'
                                    : 'Tell me about your work, loan needs, or documents.'),
                            textAlign: TextAlign.center,
                            style: Theme.of(context)
                                .textTheme
                                .bodyMedium
                                ?.copyWith(
                                  color: colors.secondaryText,
                                ),
                          ),
                        ),
                        const SizedBox(height: AppSpacing.lg),

                        // 3 Frosted Glass Rounded Quick-Prompt Chips
                        Wrap(
                          alignment: WrapAlignment.center,
                          spacing: 10,
                          runSpacing: 10,
                          children: promptChips.map((prompt) {
                            final isSelected = _selectedPrompt == prompt;
                            return ChoiceChip(
                              shape: RoundedRectangleBorder(
                                borderRadius: BorderRadius.circular(9999),
                              ),
                              label: Padding(
                                padding: const EdgeInsets.symmetric(
                                  horizontal: 4,
                                  vertical: 4,
                                ),
                                child: Text(prompt),
                              ),
                              selected: isSelected,
                              selectedColor: colors.mintSurface,
                              backgroundColor:
                                  Colors.white.withValues(alpha: 0.75),
                              labelStyle: TextStyle(
                                color: isSelected
                                    ? colors.forestGreen
                                    : colors.primaryText,
                                fontWeight: isSelected
                                    ? FontWeight.w700
                                    : FontWeight.w600,
                              ),
                              side: BorderSide(
                                color: isSelected
                                    ? colors.forestGreen
                                    : colors.cardBorder,
                              ),
                              onSelected: (_) {
                                setState(() => _selectedPrompt = prompt);
                                controller.submitUtterance(prompt);
                              },
                            );
                          }).toList(),
                        ),
                      ],
                    ),
                  ),
                ),
              ),

              // Bottom Curved Frosted Glassmorphic Dock
              Container(
                width: double.infinity,
                padding: const EdgeInsets.fromLTRB(24, 32, 24, 28),
                decoration: BoxDecoration(
                  color: Colors.white.withValues(alpha: 0.88),
                  borderRadius: const BorderRadius.vertical(
                    top: Radius.elliptical(200, 48),
                  ),
                  border: Border(
                    top: BorderSide(
                      color: colors.cardBorder.withValues(alpha: 0.9),
                    ),
                  ),
                  boxShadow: const <BoxShadow>[
                    BoxShadow(
                      color: Color(0x0F000000),
                      blurRadius: 24,
                      offset: Offset(0, -8),
                    ),
                  ],
                ),
                child: Row(
                  mainAxisAlignment: MainAxisAlignment.spaceEvenly,
                  children: <Widget>[
                    // Left: Document Upload '+' Button
                    Material(
                      color: Colors.white.withValues(alpha: 0.9),
                      shape: const CircleBorder(),
                      child: InkWell(
                        customBorder: const CircleBorder(),
                        onTap: _pickMultiFileAttachments,
                        child: Container(
                          width: 48,
                          height: 48,
                          decoration: BoxDecoration(
                            shape: BoxShape.circle,
                            border: Border.all(color: colors.cardBorder),
                          ),
                          child: Icon(
                            Icons.add_rounded,
                            size: 24,
                            color: colors.primaryText,
                          ),
                        ),
                      ),
                    ),

                    // Center: Large Glowing Deep-Green Microphone Hub
                    VoiceRipple(
                      isActive: isListening,
                      size: 112,
                      micDiameter: 80,
                      color: colors.forestGreen,
                      child: Material(
                        color: colors.forestGreen,
                        shape: const CircleBorder(),
                        elevation: 4,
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
                            width: 80,
                            height: 80,
                            child: Icon(
                              isListening
                                  ? Icons.stop_rounded
                                  : Icons.mic_rounded,
                              color: Colors.white,
                              size: 32,
                            ),
                          ),
                        ),
                      ),
                    ),

                    // Right: Keyboard Input Button
                    Material(
                      color: Colors.white.withValues(alpha: 0.9),
                      shape: const CircleBorder(),
                      child: InkWell(
                        customBorder: const CircleBorder(),
                        onTap: _showTextInputSheet,
                        child: Container(
                          width: 48,
                          height: 48,
                          decoration: BoxDecoration(
                            shape: BoxShape.circle,
                            border: Border.all(color: colors.cardBorder),
                          ),
                          child: Icon(
                            Icons.keyboard_rounded,
                            size: 22,
                            color: colors.primaryText,
                          ),
                        ),
                      ),
                    ),
                  ],
                ),
              ),
            ],
          ),
        ],
      ),
    );
  }
}
