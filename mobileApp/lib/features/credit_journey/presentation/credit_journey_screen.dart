import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../../app/router/app_routes.dart';
import '../../../app/theme/app_spacing.dart';
import '../../../app/theme/theme_extensions.dart';
import '../../../l10n/app_localizations.dart';
import '../../../shared/providers/core_providers.dart';
import '../../../shared/widgets/financial_widgets.dart';
import '../../../shared/widgets/nidhara_common_widgets.dart';
import '../../../shared/widgets/nidhara_scaffold.dart';
import '../../../shared/widgets/status_badges.dart';
import '../../financial_dossier/domain/dossier_models.dart';
import '../domain/credit_journey_models.dart';

/// Screen 16 — Vertical 5-Stage Credit Preparation Journey.
class CreditJourneyScreen extends ConsumerWidget {
  const CreditJourneyScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l10n = AppLocalizations.of(context);
    final lang = ref.watch(languageProvider);
    final journey = ref.watch(creditJourneyProvider);
    final dossierState = ref.watch(dossierLifecycleProvider);
    final colors = context.nidharaColors;

    final latestDossier = dossierState.latestDossier;

    return NidharaScaffold(
      appBar: NidharaAppBar(title: l10n.journeyTitle),
      body: ListView(
        padding: AppSpacing.screenInsets,
        children: <Widget>[
          NidharaCard(
            backgroundColor: colors.mintSurface,
            child: Row(
              children: <Widget>[
                ProgressRing(
                  progress: journey.completionRatio,
                  centerText: '${journey.completedCount}/${journey.totalCount}',
                ),
                const SizedBox(width: AppSpacing.md),
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: <Widget>[
                      Text(
                        l10n.homePreparationSummary(
                          journey.completedCount,
                          journey.totalCount,
                        ),
                        style: Theme.of(context).textTheme.titleMedium,
                      ),
                      const SizedBox(height: 4),
                      Text(
                        l10n.journeySubtitle,
                        style: Theme.of(context).textTheme.bodySmall,
                      ),
                    ],
                  ),
                ),
              ],
            ),
          ),
          const SizedBox(height: AppSpacing.md),

          // Latest Business Readiness Dossier Section
          NidharaCard(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: <Widget>[
                Row(
                  children: <Widget>[
                    Icon(
                      Icons.description_rounded,
                      color: colors.forestGreen,
                      size: 22,
                    ),
                    const SizedBox(width: AppSpacing.xs),
                    Expanded(
                      child: Text(
                        'Latest Business Readiness Dossier',
                        style: Theme.of(context).textTheme.titleMedium,
                      ),
                    ),
                    const StatusChip(
                      label: 'Latest Version',
                      tone: StatusTone.completed,
                    ),
                  ],
                ),
                const SizedBox(height: AppSpacing.xs),
                if (latestDossier != null) ...<Widget>[
                  Text(
                    latestDossier.versionLabel,
                    style: Theme.of(context).textTheme.bodyMedium?.copyWith(
                      fontWeight: FontWeight.w700,
                    ),
                  ),
                  const SizedBox(height: 2),
                  Text(
                    'Stage: ${latestDossier.stage} • ${latestDossier.matchedSchemeName}',
                    style: Theme.of(context).textTheme.bodySmall,
                  ),
                  const SizedBox(height: AppSpacing.sm),
                  Row(
                    children: <Widget>[
                      Expanded(
                        child: OutlinedButton.icon(
                          onPressed: () =>
                              context.push(AppRoutes.businessReport),
                          icon: const Icon(
                            Icons.visibility_outlined,
                            size: 16,
                          ),
                          label: const Text('Preview Summary'),
                        ),
                      ),
                    ],
                  ),
                ] else ...<Widget>[
                  Text(
                    'No formal dossier generated yet.',
                    style: Theme.of(context).textTheme.bodySmall?.copyWith(
                      color: colors.secondaryText,
                    ),
                  ),
                  const SizedBox(height: AppSpacing.xs),
                  OutlinedButton.icon(
                    onPressed: () => context.push(AppRoutes.businessReport),
                    icon: const Icon(Icons.note_add_outlined, size: 16),
                    label: const Text('Generate Report Summary'),
                  ),
                ],
                if (dossierState.versionHistory.length > 1) ...<Widget>[
                  const SizedBox(height: AppSpacing.xs),
                  Text(
                    'Version History (${dossierState.versionHistory.length} versions)',
                    style: Theme.of(context).textTheme.labelMedium?.copyWith(
                      color: colors.secondaryText,
                    ),
                  ),
                ],
              ],
            ),
          ),
          const SizedBox(height: AppSpacing.lg),
          ...journey.stages.map((stage) {
            final (
              String label,
              StatusTone tone,
              IconData icon,
            ) = switch (stage.status) {
              JourneyStageStatus.completed => (
                'Completed',
                StatusTone.completed,
                Icons.check_circle_rounded,
              ),
              JourneyStageStatus.active => (
                'In Progress',
                StatusTone.info,
                Icons.play_circle_fill_rounded,
              ),
              JourneyStageStatus.pending => (
                'Pending',
                StatusTone.neutral,
                Icons.radio_button_unchecked_rounded,
              ),
              JourneyStageStatus.blocked => (
                'Blocked',
                StatusTone.inProgress,
                Icons.pause_circle_outline_rounded,
              ),
              JourneyStageStatus.failed => (
                'Needs Attention',
                StatusTone.attention,
                Icons.error_outline_rounded,
              ),
            };

            final nextStep = stage.nextStepForLanguage(lang.code);

            return IntrinsicHeight(
              child: Row(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: <Widget>[
                  SizedBox(
                    width: 36,
                    child: Column(
                      children: <Widget>[
                        Container(
                          width: 32,
                          height: 32,
                          decoration: BoxDecoration(
                            color: stage.status == JourneyStageStatus.completed
                                ? colors.forestGreen
                                : stage.status == JourneyStageStatus.active
                                ? colors.sunriseOrange
                                : colors.cardBorder,
                            shape: BoxShape.circle,
                          ),
                          alignment: Alignment.center,
                          child: Text(
                            '${stage.stepNumber}',
                            style: TextStyle(
                              fontWeight: FontWeight.w800,
                              color:
                                  stage.status == JourneyStageStatus.completed
                                  ? Colors.white
                                  : colors.primaryText,
                            ),
                          ),
                        ),
                        if (stage.stepNumber < journey.stages.length)
                          Expanded(
                            child: Container(
                              width: 2,
                              color:
                                  stage.status == JourneyStageStatus.completed
                                  ? colors.forestGreen
                                  : colors.cardBorder,
                            ),
                          ),
                      ],
                    ),
                  ),
                  const SizedBox(width: AppSpacing.sm),
                  Expanded(
                    child: Padding(
                      padding: const EdgeInsets.only(bottom: AppSpacing.md),
                      child: NidharaCard(
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: <Widget>[
                            Row(
                              children: <Widget>[
                                Expanded(
                                  child: Text(
                                    stage.titleForLanguage(lang.code),
                                    style: Theme.of(context)
                                        .textTheme
                                        .titleMedium,
                                  ),
                                ),
                                StatusChip(
                                  label: label,
                                  tone: tone,
                                  icon: icon,
                                ),
                              ],
                            ),
                            const SizedBox(height: 6),
                            Text(
                              stage.descriptionForLanguage(lang.code),
                              style: Theme.of(context).textTheme.bodySmall,
                            ),
                            if (nextStep != null) ...<Widget>[
                              const SizedBox(height: 8),
                              Container(
                                width: double.infinity,
                                padding: const EdgeInsets.all(10),
                                decoration: BoxDecoration(
                                  color: colors.subtleMintSurface,
                                  borderRadius: BorderRadius.circular(10),
                                ),
                                child: Text(
                                  nextStep,
                                  style: Theme.of(context).textTheme.bodySmall,
                                ),
                              ),
                            ],
                            const SizedBox(height: AppSpacing.sm),
                            Align(
                              alignment: Alignment.centerRight,
                              child: OutlinedButton(
                                onPressed: () =>
                                    context.push(stage.targetRoute),
                                child: Text(
                                  stage.actionLabelForLanguage(lang.code),
                                ),
                              ),
                            ),
                          ],
                        ),
                      ),
                    ),
                  ),
                ],
              ),
            );
          }),
        ],
      ),
    );
  }
}
