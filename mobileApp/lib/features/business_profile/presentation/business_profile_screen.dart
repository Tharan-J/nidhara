import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../../app/router/app_routes.dart';
import '../../../app/theme/app_spacing.dart';
import '../../../app/theme/theme_extensions.dart';
import '../../../core/config/app_config.dart';
import '../../../core/errors/app_failure.dart';
import '../../../l10n/app_localizations.dart';
import '../../../shared/providers/core_providers.dart';
import '../../../shared/widgets/nidhara_common_widgets.dart';
import '../../../shared/widgets/nidhara_scaffold.dart';
import '../../../shared/widgets/status_badges.dart';
import '../../voice_assistant/domain/entities/voice_session_state.dart';
import '../../voice_assistant/presentation/controllers/voice_session_controller.dart';
import '../domain/business_profile.dart';

/// Screen 08 — Live Intake-Driven Business Profile & Fact Review Screen.
class BusinessProfileScreen extends ConsumerStatefulWidget {
  const BusinessProfileScreen({super.key});

  @override
  ConsumerState<BusinessProfileScreen> createState() =>
      _BusinessProfileScreenState();
}

class _BusinessProfileScreenState extends ConsumerState<BusinessProfileScreen> {
  final TextEditingController _textCtrl = TextEditingController();

  @override
  void initState() {
    super.initState();
    if (AppConfig.hasLiveBackend) {
      Future<void>.microtask(() {
        if (mounted) {
          ref.read(businessProfileProvider.notifier).syncFromBackend();
        }
      });
    }
  }

  @override
  void dispose() {
    _textCtrl.dispose();
    super.dispose();
  }

  Future<void> _sendTextToIntake() async {
    final text = _textCtrl.text.trim();
    if (text.isEmpty) return;
    _textCtrl.clear();
    await ref.read(voiceSessionControllerProvider.notifier).submitUtterance(text);
  }

  Future<void> _showCorrectFactDialog(ProfileFact fact) async {
    final ctrl = TextEditingController(text: fact.value.toString());
    final reasonCtrl = TextEditingController(text: 'Owner correction via mobile app');
    String? dialogError;
    bool saving = false;

    await showDialog<void>(
      context: context,
      builder: (dialogCtx) {
        return StatefulBuilder(
          builder: (ctx, setDialogState) {
            return AlertDialog(
              title: Text('Correct ${_formatFieldLabel(fact.fieldPath)}'),
              content: Column(
                mainAxisSize: MainAxisSize.min,
                crossAxisAlignment: CrossAxisAlignment.start,
                children: <Widget>[
                  TextField(
                    controller: ctrl,
                    decoration: const InputDecoration(
                      labelText: 'Corrected value',
                    ),
                  ),
                  const SizedBox(height: AppSpacing.sm),
                  TextField(
                    controller: reasonCtrl,
                    decoration: const InputDecoration(
                      labelText: 'Reason for correction',
                    ),
                  ),
                  if (dialogError != null) ...<Widget>[
                    const SizedBox(height: AppSpacing.xs),
                    Text(
                      dialogError!,
                      style: TextStyle(
                        color: context.nidharaColors.destructiveRed,
                        fontSize: 12,
                      ),
                    ),
                  ],
                ],
              ),
              actions: <Widget>[
                TextButton(
                  onPressed: saving ? null : () => Navigator.of(dialogCtx).pop(),
                  child: const Text('Cancel'),
                ),
                ElevatedButton(
                  onPressed: saving
                      ? null
                      : () async {
                          final nextVal = ctrl.text.trim();
                          if (nextVal.isEmpty) {
                            setDialogState(
                              () => dialogError = 'Value cannot be empty.',
                            );
                            return;
                          }
                          setDialogState(() {
                            saving = true;
                            dialogError = null;
                          });
                          try {
                            await ref
                                .read(businessProfileProvider.notifier)
                                .correctFact(
                                  factId: fact.factId,
                                  newValue: nextVal,
                                  reason: reasonCtrl.text.trim().isEmpty
                                      ? 'Owner correction via mobile app'
                                      : reasonCtrl.text.trim(),
                                );
                            if (dialogCtx.mounted) {
                              Navigator.of(dialogCtx).pop();
                            }
                            if (mounted) {
                              ScaffoldMessenger.of(context).showSnackBar(
                                const SnackBar(
                                  content: Text('Profile fact updated.'),
                                ),
                              );
                            }
                          } on AppFailure catch (e) {
                            setDialogState(() {
                              saving = false;
                              dialogError = e.message;
                            });
                          } catch (e) {
                            setDialogState(() {
                              saving = false;
                              dialogError = 'Failed to update fact: $e';
                            });
                          }
                        },
                  child: saving
                      ? const SizedBox(
                          width: 16,
                          height: 16,
                          child: CircularProgressIndicator(strokeWidth: 2),
                        )
                      : const Text('Save'),
                ),
              ],
            );
          },
        );
      },
    );

    ctrl.dispose();
    reasonCtrl.dispose();
  }

  String _formatFieldLabel(String fieldPath) {
    final cleaned = fieldPath.replaceAll('.', ' • ').replaceAll('_', ' ');
    return cleaned.isEmpty ? 'Profile Fact' : cleaned;
  }

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context);
    final profile = ref.watch(businessProfileProvider);
    final workflow = ref.watch(workflowSessionProvider);
    final voiceState = ref.watch(voiceSessionControllerProvider);
    final colors = context.nidharaColors;

    final latestAssistantReply = voiceState.messages
        .where((m) => m.role == VoiceSpeakerRole.assistant && !m.isSimulated)
        .lastOrNull;

    return NidharaScaffold(
      appBar: NidharaAppBar(
        title: l10n.moreBusinessProfile,
        actions: <Widget>[
          IconButton(
            tooltip: 'Refresh from Intake Agent',
            icon: const Icon(Icons.refresh_rounded),
            onPressed: profile.isLoading
                ? null
                : () => ref
                      .read(businessProfileProvider.notifier)
                      .syncFromBackend(),
          ),
          IconButton(
            tooltip: 'Use Voice Assistant',
            icon: const Icon(Icons.mic_rounded),
            onPressed: () => context.push(AppRoutes.voiceAssistant),
          ),
        ],
      ),
      body: ListView(
        padding: AppSpacing.screenInsets,
        children: <Widget>[
          if (profile.isLoading || workflow.isLoading || voiceState.isBusy)
            Padding(
              padding: const EdgeInsets.only(bottom: AppSpacing.sm),
              child: LinearProgressIndicator(
                color: colors.forestGreen,
                backgroundColor: colors.mintSurface,
              ),
            ),

          if (profile.errorMessage != null) ...<Widget>[
            NidharaCard(
              borderColor: colors.destructiveRed,
              child: Row(
                children: <Widget>[
                  Icon(Icons.error_outline_rounded, color: colors.destructiveRed),
                  const SizedBox(width: AppSpacing.xs),
                  Expanded(
                    child: Text(
                      profile.errorMessage!,
                      style: TextStyle(color: colors.destructiveRed),
                    ),
                  ),
                  TextButton(
                    onPressed: () => ref
                        .read(businessProfileProvider.notifier)
                        .syncFromBackend(),
                    child: Text(l10n.retryAction),
                  ),
                ],
              ),
            ),
            const SizedBox(height: AppSpacing.md),
          ],

          // 1. Session & Completeness Card
          NidharaCard(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: <Widget>[
                Row(
                  children: <Widget>[
                    Expanded(
                      child: Text(
                        profile.businessName.isNotEmpty
                            ? profile.businessName
                            : 'Business Profile',
                        style: Theme.of(context).textTheme.titleLarge,
                      ),
                    ),
                    StatusChip(
                      label: workflow.hasActiveSession
                          ? 'Session Active'
                          : 'Not Started',
                      tone: workflow.hasActiveSession
                          ? StatusTone.completed
                          : StatusTone.inProgress,
                    ),
                  ],
                ),
                if (workflow.sessionId.isNotEmpty) ...<Widget>[
                  const SizedBox(height: 4),
                  Text(
                    'Session: ${workflow.sessionId}',
                    style: Theme.of(context).textTheme.bodySmall,
                  ),
                ],
                const SizedBox(height: AppSpacing.sm),
                Row(
                  mainAxisAlignment: MainAxisAlignment.spaceBetween,
                  children: <Widget>[
                    Text(
                      'Profile Completeness',
                      style: Theme.of(context).textTheme.titleSmall,
                    ),
                    Text(
                      '${profile.completenessPct.toStringAsFixed(0)}%',
                      style: Theme.of(context).textTheme.titleSmall?.copyWith(
                        color: colors.forestGreen,
                        fontWeight: FontWeight.w700,
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: 6),
                LinearProgressIndicator(
                  value: (profile.completenessPct / 100).clamp(0.0, 1.0),
                  color: colors.forestGreen,
                  backgroundColor: colors.mintSurface,
                ),
                if (profile.missingDomains.isNotEmpty) ...<Widget>[
                  const SizedBox(height: AppSpacing.sm),
                  Text(
                    'Missing domains (${profile.missingDomains.length})',
                    style: Theme.of(context).textTheme.bodySmall,
                  ),
                  const SizedBox(height: 6),
                  Wrap(
                    spacing: 6,
                    runSpacing: 6,
                    children: profile.missingDomains
                        .map(
                          (d) => Chip(
                            label: Text(
                              d.replaceAll('_', ' '),
                              style: const TextStyle(fontSize: 11),
                            ),
                            visualDensity: VisualDensity.compact,
                          ),
                        )
                        .toList(),
                  ),
                ],
              ],
            ),
          ),

          const SizedBox(height: AppSpacing.md),

          // 2. Provide Business Information via Intake Agent (Voice, Text, Documents)
          NidharaCard(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: <Widget>[
                Text(
                  'Share Business Details with Intake Agent',
                  style: Theme.of(context).textTheme.titleMedium,
                ),
                const SizedBox(height: AppSpacing.xs),
                Row(
                  children: <Widget>[
                    Expanded(
                      child: NidharaPrimaryButton(
                        label: 'Speak (Voice)',
                        icon: Icons.mic_rounded,
                        onPressed: () =>
                            context.push(AppRoutes.voiceAssistant),
                      ),
                    ),
                    const SizedBox(width: AppSpacing.sm),
                    Expanded(
                      child: NidharaSecondaryButton(
                        label: 'Upload Doc',
                        icon: Icons.upload_file_rounded,
                        onPressed: () =>
                            context.push(AppRoutes.documentCapture),
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: AppSpacing.sm),
                Row(
                  children: <Widget>[
                    Expanded(
                      child: TextField(
                        controller: _textCtrl,
                        textInputAction: TextInputAction.send,
                        onSubmitted: (_) => _sendTextToIntake(),
                        decoration: const InputDecoration(
                          hintText: 'Or type business details here...',
                        ),
                      ),
                    ),
                    const SizedBox(width: AppSpacing.xs),
                    IconButton.filled(
                      tooltip: 'Send to Intake Agent',
                      onPressed: voiceState.isBusy ? null : _sendTextToIntake,
                      icon: const Icon(Icons.send_rounded),
                    ),
                  ],
                ),
                if (voiceState.errorMessage != null) ...<Widget>[
                  const SizedBox(height: AppSpacing.xs),
                  Text(
                    voiceState.errorMessage!,
                    style: TextStyle(
                      color: colors.destructiveRed,
                      fontSize: 12,
                    ),
                  ),
                ],
                if (latestAssistantReply != null) ...<Widget>[
                  const SizedBox(height: AppSpacing.sm),
                  Container(
                    width: double.infinity,
                    padding: const EdgeInsets.all(AppSpacing.sm),
                    decoration: BoxDecoration(
                      color: colors.mintSurface,
                      borderRadius: BorderRadius.circular(10),
                    ),
                    child: Text(
                      latestAssistantReply.text,
                      style: Theme.of(context).textTheme.bodyMedium,
                    ),
                  ),
                ],
              ],
            ),
          ),

          const SizedBox(height: AppSpacing.md),

          // 3. Collected Profile Facts from Backend
          Text(
            'Collected Profile Facts (${profile.facts.length})',
            style: Theme.of(context).textTheme.titleMedium,
          ),
          const SizedBox(height: AppSpacing.xs),
          if (profile.facts.isEmpty)
            NidharaCard(
              child: Text(
                'No profile facts collected yet. Use Voice, Text, or Document Upload above to start building your business profile.',
                style: Theme.of(context).textTheme.bodyMedium,
              ),
            )
          else
            ...profile.facts.map(
              (fact) => Padding(
                padding: const EdgeInsets.only(bottom: AppSpacing.xs),
                child: NidharaCard(
                  child: Row(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: <Widget>[
                      Expanded(
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: <Widget>[
                            Text(
                              _formatFieldLabel(fact.fieldPath),
                              style: Theme.of(context).textTheme.labelMedium
                                  ?.copyWith(color: colors.forestGreen),
                            ),
                            const SizedBox(height: 2),
                            Text(
                              fact.value.toString(),
                              style: Theme.of(context).textTheme.bodyLarge,
                            ),
                            const SizedBox(height: 4),
                            Text(
                              'Source: ${fact.sourceType}',
                              style: Theme.of(context).textTheme.bodySmall,
                            ),
                          ],
                        ),
                      ),
                      if (fact.factId.isNotEmpty)
                        IconButton(
                          tooltip: 'Correct fact',
                          icon: const Icon(Icons.edit_outlined),
                          onPressed: () => _showCorrectFactDialog(fact),
                        ),
                    ],
                  ),
                ),
              ),
            ),
        ],
      ),
    );
  }
}
