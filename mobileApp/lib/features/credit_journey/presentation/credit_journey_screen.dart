import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../../app/router/app_routes.dart';
import '../../../app/theme/app_colors.dart';
import '../../../app/theme/app_typography.dart';
import '../../../shared/providers/core_providers.dart';
import '../../../shared/providers/live_workflow_providers.dart';
import '../../../shared/widgets/live_state_widgets.dart';
import '../../../shared/widgets/nidhara_scaffold.dart';

/// Screen 07 — Credit Readiness Journey
/// Uncarded layout allowing timeline milestones to flow naturally along the vertical timeline on plain background.
class CreditJourneyScreen extends ConsumerWidget {
  const CreditJourneyScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final isMock = ref.watch(appModeProvider).isMock;
    if (!isMock) {
      return _buildLiveJourney(context, ref);
    }
    return NidharaScaffold(
      backgroundColor: AppColors.background,
      body: Column(
        children: <Widget>[
          // Header Bar
          Container(
            height: 56,
            padding: const EdgeInsets.symmetric(horizontal: 12),
            child: Row(
              children: <Widget>[
                IconButton(
                  onPressed: () {
                    if (context.canPop()) {
                      context.pop();
                    } else {
                      context.go(AppRoutes.home);
                    }
                  },
                  icon: const Icon(
                    Icons.arrow_back_rounded,
                    color: AppColors.primary,
                  ),
                ),
                const SizedBox(width: 4),
                Text(
                  'Your Credit Journey',
                  style: AppTypography.headlineMd.copyWith(
                    color: AppColors.primary,
                    fontWeight: FontWeight.w800,
                  ),
                ),
              ],
            ),
          ),

          // Scrollable Timeline
          Expanded(
            child: ListView(
              padding: const EdgeInsets.symmetric(horizontal: 20, vertical: 8),
              children: <Widget>[
                // Hero Progress Ring
                Center(
                  child: Column(
                    children: <Widget>[
                      SizedBox(
                        width: 136,
                        height: 136,
                        child: Stack(
                          alignment: Alignment.center,
                          children: <Widget>[
                            SizedBox(
                              width: 120,
                              height: 120,
                              child: CircularProgressIndicator(
                                value: 0.68,
                                strokeWidth: 10,
                                backgroundColor: AppColors.mintSurface,
                                valueColor: const AlwaysStoppedAnimation<Color>(
                                  AppColors.primaryContainer,
                                ),
                              ),
                            ),
                            Column(
                              mainAxisAlignment: MainAxisAlignment.center,
                              children: <Widget>[
                                Text(
                                  '68%',
                                  style: AppTypography.displayHeroMobile.copyWith(
                                    color: AppColors.primary,
                                  ),
                                ),
                                Text(
                                  'READY',
                                  style: AppTypography.labelSm.copyWith(
                                    color: AppColors.textSecondary,
                                    letterSpacing: 1.0,
                                  ),
                                ),
                              ],
                            ),
                          ],
                        ),
                      ),
                      const SizedBox(height: 12),
                      Text(
                        "You're on your way — a few steps left.",
                        style: AppTypography.bodyMd.copyWith(
                          color: AppColors.textSecondary,
                        ),
                      ),
                    ],
                  ),
                ),
                const SizedBox(height: 28),

                // Vertical Journey Timeline (Uncarded, Flowing Milestones)
                // Step 1: Completed
                _buildTimelineStep(
                  isCompleted: true,
                  title: '✓ Business profile created',
                  subtitle: 'Lakshmi Tailoring & Boutique · Est. 2019',
                  isLast: false,
                ),

                // Step 2: Completed
                _buildTimelineStep(
                  isCompleted: true,
                  title: '✓ Business documents uploaded',
                  subtitle: 'Aadhaar, Udyam ID & 4 shop photos verified',
                  isLast: false,
                ),

                // Step 3: In Progress (Subtle Amber Progress Bar, Uncarded)
                _buildInProgressStep(),

                // Step 4: Actionable Step
                _buildActionableStep(
                  title: 'Add bank-verified evidence',
                  subtitle: 'Shows lenders your regular business cash flow',
                  onTap: () => context.push(AppRoutes.schemeDetail),
                  isLast: false,
                ),

                // Step 5: Actionable Step
                _buildActionableStep(
                  title: 'Clarify evidence gaps',
                  subtitle: 'Quickly confirm any seasonal dips or cash sales',
                  onTap: () => context.push(AppRoutes.schemeDetail),
                  isLast: false,
                ),

                // Step 6: Not Yet Started
                _buildTimelineStep(
                  isCompleted: false,
                  title: 'Ready for scheme matching',
                  subtitle:
                      'Unlock personalized loan offers like MUDRA Shishu & PMEGP',
                  isLast: true,
                ),
                const SizedBox(height: 24),

                // Bottom Summary Card ("Nidhara's Honest Take")
                Container(
                  padding: const EdgeInsets.all(16),
                  decoration: BoxDecoration(
                    color: AppColors.mintSurface,
                    borderRadius: BorderRadius.circular(16),
                  ),
                  child: Row(
                    children: <Widget>[
                      Container(
                        width: 40,
                        height: 40,
                        decoration: BoxDecoration(
                          color: AppColors.surfaceCard,
                          borderRadius: BorderRadius.circular(12),
                        ),
                        child: const Icon(
                          Icons.handshake_outlined,
                          color: AppColors.primaryContainer,
                          size: 22,
                        ),
                      ),
                      const SizedBox(width: 14),
                      Expanded(
                        child: Text(
                          "Once you add 2 more months of transactions, you'll likely qualify for MUDRA Shishu and PMEGP.",
                          style: AppTypography.bodyMd.copyWith(
                            fontWeight: FontWeight.w600,
                            color: AppColors.textPrimary,
                          ),
                        ),
                      ),
                    ],
                  ),
                ),
                const SizedBox(height: 16),

                // Primary CTA
                SizedBox(
                  height: 52,
                  child: ElevatedButton.icon(
                    onPressed: () => context.push(AppRoutes.schemeDetail),
                    icon: const Text('Continue where I left off'),
                    label: const Icon(Icons.arrow_forward_rounded, size: 20),
                    style: ElevatedButton.styleFrom(
                      backgroundColor: AppColors.primaryContainer,
                      foregroundColor: Colors.white,
                      shape: const StadiumBorder(),
                      elevation: 0,
                      textStyle: AppTypography.labelLg,
                    ),
                  ),
                ),
                const SizedBox(height: 80),
              ],
            ),
          ),
        ],
      ),
    );
  }

  Widget _buildTimelineStep({
    required bool isCompleted,
    required String title,
    required String subtitle,
    required bool isLast,
  }) {
    return IntrinsicHeight(
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: <Widget>[
          Column(
            children: <Widget>[
              Container(
                width: 28,
                height: 28,
                decoration: BoxDecoration(
                  color: isCompleted
                      ? AppColors.primaryContainer
                      : AppColors.surfaceCard,
                  shape: BoxShape.circle,
                  border: isCompleted
                      ? null
                      : Border.all(color: AppColors.outlineVariant, width: 2),
                ),
                child: isCompleted
                    ? const Icon(Icons.check, size: 16, color: Colors.white)
                    : null,
              ),
              if (!isLast)
                Expanded(
                  child: Container(
                    width: 2,
                    color: isCompleted
                        ? AppColors.primaryContainer
                        : AppColors.borderCard,
                  ),
                ),
            ],
          ),
          const SizedBox(width: 16),
          Expanded(
            child: Padding(
              padding: const EdgeInsets.only(bottom: 24),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: <Widget>[
                  Text(
                    title,
                    style: AppTypography.labelLg.copyWith(
                      fontWeight: FontWeight.w700,
                      color: isCompleted ? AppColors.primaryContainer : AppColors.textPrimary,
                    ),
                  ),
                  const SizedBox(height: 4),
                  Text(subtitle, style: AppTypography.bodySm),
                ],
              ),
            ),
          ),
        ],
      ),
    );
  }

  Widget _buildInProgressStep() {
    return IntrinsicHeight(
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: <Widget>[
          Column(
            children: <Widget>[
              Container(
                width: 28,
                height: 28,
                decoration: BoxDecoration(
                  color: AppColors.badgeAmberBg,
                  shape: BoxShape.circle,
                  border: Border.all(color: AppColors.badgeAmberText, width: 2),
                ),
                child: Center(
                  child: Container(
                    width: 10,
                    height: 10,
                    decoration: const BoxDecoration(
                      color: AppColors.badgeAmberText,
                      shape: BoxShape.circle,
                    ),
                  ),
                ),
              ),
              Expanded(
                child: Container(
                  width: 2,
                  color: AppColors.borderCard,
                ),
              ),
            ],
          ),
          const SizedBox(width: 16),
          Expanded(
            child: Padding(
              padding: const EdgeInsets.only(bottom: 24),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: <Widget>[
                  Text(
                    'Transaction history: 7 of 12 months',
                    style: AppTypography.labelLg.copyWith(
                      fontWeight: FontWeight.w700,
                    ),
                  ),
                  const SizedBox(height: 8),
                  ClipRRect(
                    borderRadius: BorderRadius.circular(9999),
                    child: const LinearProgressIndicator(
                      value: 7 / 12,
                      minHeight: 8,
                      backgroundColor: AppColors.surfaceContainerHigh,
                      valueColor: AlwaysStoppedAnimation<Color>(
                        AppColors.primaryContainer,
                      ),
                    ),
                  ),
                  const SizedBox(height: 6),
                  Text(
                    '5 more months to reach full history',
                    style: AppTypography.bodySm.copyWith(
                      color: AppColors.badgeAmberText,
                      fontWeight: FontWeight.w600,
                    ),
                  ),
                ],
              ),
            ),
          ),
        ],
      ),
    );
  }

  Widget _buildActionableStep({
    required String title,
    required String subtitle,
    required VoidCallback onTap,
    required bool isLast,
  }) {
    return IntrinsicHeight(
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: <Widget>[
          Column(
            children: <Widget>[
              Container(
                width: 28,
                height: 28,
                decoration: BoxDecoration(
                  color: AppColors.surfaceCard,
                  shape: BoxShape.circle,
                  border: Border.all(color: AppColors.outlineVariant, width: 2),
                ),
              ),
              if (!isLast)
                Expanded(
                  child: Container(
                    width: 2,
                    color: AppColors.borderCard,
                  ),
                ),
            ],
          ),
          const SizedBox(width: 16),
          Expanded(
            child: Padding(
              padding: const EdgeInsets.only(bottom: 24),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: <Widget>[
                  Text(
                    title,
                    style: AppTypography.labelLg.copyWith(
                      fontWeight: FontWeight.w700,
                    ),
                  ),
                  const SizedBox(height: 4),
                  Text(subtitle, style: AppTypography.bodySm),
                  const SizedBox(height: 8),
                  GestureDetector(
                    onTap: onTap,
                    child: Row(
                      mainAxisSize: MainAxisSize.min,
                      children: <Widget>[
                        Text(
                          'Start this ',
                          style: AppTypography.labelMd.copyWith(
                            color: AppColors.primaryContainer,
                            fontWeight: FontWeight.w700,
                          ),
                        ),
                        const Icon(
                          Icons.arrow_forward_rounded,
                          size: 14,
                          color: AppColors.primaryContainer,
                        ),
                      ],
                    ),
                  ),
                ],
              ),
            ),
          ),
        ],
      ),
    );
  }

  Widget _buildLiveJourney(BuildContext context, WidgetRef ref) {
    final collAsync = ref.watch(collectionSessionProvider);

    return NidharaScaffold(
      backgroundColor: AppColors.background,
      body: Column(
        children: <Widget>[
          Container(
            height: 56,
            padding: const EdgeInsets.symmetric(horizontal: 12),
            child: Row(
              children: <Widget>[
                IconButton(
                  onPressed: () {
                    if (context.canPop()) {
                      context.pop();
                    } else {
                      context.go(AppRoutes.home);
                    }
                  },
                  icon: const Icon(Icons.arrow_back_rounded, color: AppColors.primary),
                ),
                Text(
                  'Collection Checklist & Readiness',
                  style: AppTypography.headlineSm.copyWith(color: AppColors.primary),
                ),
              ],
            ),
          ),
          Expanded(
            child: collAsync.when(
              loading: () => const Center(child: CircularProgressIndicator()),
              error: (err, _) => Padding(
                padding: const EdgeInsets.all(20),
                child: LiveErrorRetryCard(
                  message: err.toString(),
                  onRetry: () => ref.invalidate(collectionSessionProvider),
                ),
              ),
              data: (coll) {
                if (coll == null) {
                  return Center(
                    child: Text('No active collection session.', style: AppTypography.bodyMd),
                  );
                }
                return ListView(
                  padding: const EdgeInsets.all(20),
                  children: <Widget>[
                    Text(
                      '${coll.completionPct}% Complete',
                      style: AppTypography.headlineLg.copyWith(color: AppColors.primary),
                    ),
                    const SizedBox(height: 4),
                    Text('Status: ${coll.status}', style: AppTypography.bodyMd),
                    const SizedBox(height: 16),
                    if (coll.missingFields.isNotEmpty) ...<Widget>[
                      Text('Missing Required Items', style: AppTypography.titleMd),
                      const SizedBox(height: 6),
                      ...coll.missingFields.map(
                        (f) => ListTile(
                          dense: true,
                          leading: const Icon(Icons.radio_button_unchecked, color: AppColors.badgeAmberText),
                          title: Text(f),
                        ),
                      ),
                    ],
                    const SizedBox(height: 12),
                    Text(
                      'Uploaded Documents (${coll.documents.length})',
                      style: AppTypography.titleMd,
                    ),
                    const SizedBox(height: 8),
                    ...coll.documents.map(
                      (d) => ListTile(
                        dense: true,
                        leading: const Icon(Icons.description_outlined),
                        title: Text(d.originalFilename),
                        subtitle: Text(
                          '${d.classification?.displayLabel ?? 'Unclassified'} · ${d.processingStatus}',
                        ),
                      ),
                    ),
                    const SizedBox(height: 20),
                    if (coll.canComplete)
                      ElevatedButton.icon(
                        onPressed: () async {
                          await ref
                              .read(collectionSessionProvider.notifier)
                              .completeCollection();
                        },
                        icon: const Icon(Icons.play_arrow_rounded),
                        label: const Text('Complete & Process Collection'),
                      )
                    else if (coll.isAwaitingClarification)
                      ElevatedButton.icon(
                        onPressed: () => context.go(AppRoutes.voiceAssistant),
                        icon: const Icon(Icons.question_answer_outlined),
                        label: const Text('Answer Clarification in Voice Assistant'),
                      ),
                  ],
                );
              },
            ),
          ),
        ],
      ),
    );
  }
}
