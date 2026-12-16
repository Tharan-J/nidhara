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

/// Screen 03 — Credit Tab
/// Rebuilt to strictly reproduce `nidhara_credit_tab/code.html`.
class CreditTabScreen extends ConsumerWidget {
  const CreditTabScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final isMock = ref.watch(appModeProvider).isMock;
    if (!isMock) {
      return _buildLiveCreditTab(context, ref);
    }
    return NidharaScaffold(
      backgroundColor: AppColors.background,
      body: Stack(
        children: <Widget>[
          // Background ambient soft blur orbs
          Positioned(
            top: -64,
            right: -64,
            child: Container(
              width: 256,
              height: 256,
              decoration: BoxDecoration(
                shape: BoxShape.circle,
                color: AppColors.mintSurface.withValues(alpha: 0.70),
              ),
            ),
          ),
          Positioned(
            top: 256,
            left: -80,
            child: Container(
              width: 224,
              height: 224,
              decoration: BoxDecoration(
                shape: BoxShape.circle,
                color: AppColors.chatUserBg.withValues(alpha: 0.40),
              ),
            ),
          ),

          ListView(
            padding: const EdgeInsets.symmetric(horizontal: 20, vertical: 12),
            children: <Widget>[
              // Header Row
              Row(
                mainAxisAlignment: MainAxisAlignment.spaceBetween,
                children: <Widget>[
                  Text(
                    'Credit',
                    style: AppTypography.headlineLg.copyWith(
                      color: AppColors.textPrimary,
                    ),
                  ),
                  OutlinedButton.icon(
                    onPressed: () {},
                    icon: const Icon(
                      Icons.help_outline_rounded,
                      size: 18,
                      color: AppColors.primaryContainer,
                    ),
                    label: const Text(
                      'Help',
                      style: TextStyle(
                        fontFamily: 'Plus Jakarta Sans',
                        fontWeight: FontWeight.w600,
                        fontSize: 14,
                        color: AppColors.textPrimary,
                      ),
                    ),
                    style: OutlinedButton.styleFrom(
                      backgroundColor: AppColors.surfaceCard,
                      side: const BorderSide(color: AppColors.borderCard),
                      shape: const StadiumBorder(),
                      padding: const EdgeInsets.symmetric(
                        horizontal: 14,
                        vertical: 8,
                      ),
                    ),
                  ),
                ],
              ),
              const SizedBox(height: 16),

              // Loan Readiness Hero Card
              Container(
                padding: const EdgeInsets.all(20),
                decoration: BoxDecoration(
                  color: AppColors.surfaceCard,
                  borderRadius: BorderRadius.circular(24),
                  border: Border.all(color: AppColors.borderCard),
                  boxShadow: const <BoxShadow>[
                    BoxShadow(
                      color: Color(0x0C0F2A5C),
                      blurRadius: 16,
                      offset: Offset(0, 4),
                    ),
                  ],
                ),
                child: Row(
                  children: <Widget>[
                    // Readiness Ring
                    SizedBox(
                      width: 96,
                      height: 96,
                      child: Stack(
                        alignment: Alignment.center,
                        children: <Widget>[
                          SizedBox(
                            width: 84,
                            height: 84,
                            child: CircularProgressIndicator(
                              value: 0.68,
                              strokeWidth: 9,
                              backgroundColor: AppColors.mintSurface,
                              valueColor: const AlwaysStoppedAnimation<Color>(
                                AppColors.primaryContainer,
                              ),
                            ),
                          ),
                          Text(
                            '68%',
                            style: AppTypography.headlineMd.copyWith(
                              color: AppColors.primary,
                              fontWeight: FontWeight.w800,
                            ),
                          ),
                        ],
                      ),
                    ),
                    const SizedBox(width: 16),
                    Expanded(
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: <Widget>[
                          Text(
                            "You're 68% ready",
                            style: AppTypography.headlineSm.copyWith(
                              fontWeight: FontWeight.w700,
                            ),
                          ),
                          const SizedBox(height: 4),
                          Text(
                            'Add 2 more things to unlock loan offers.',
                            style: AppTypography.bodySm,
                          ),
                          const SizedBox(height: 14),
                          ElevatedButton.icon(
                            onPressed: () => context.push(AppRoutes.journey),
                            icon: const Text('Upload document'),
                            label: const Icon(Icons.upload_file_rounded, size: 18),
                            style: ElevatedButton.styleFrom(
                              backgroundColor: AppColors.primaryContainer,
                              foregroundColor: Colors.white,
                              padding: const EdgeInsets.symmetric(
                                horizontal: 16,
                                vertical: 10,
                              ),
                              shape: const StadiumBorder(),
                              textStyle: AppTypography.labelLg,
                            ),
                          ),
                        ],
                      ),
                    ),
                  ],
                ),
              ),
              const SizedBox(height: 20),

              // 2 Things Left To Add Section
              Text('2 things left to add', style: AppTypography.headlineSm),
              const SizedBox(height: 12),

              _buildItemToAdd(
                icon: Icons.description_outlined,
                title: 'Bank statement',
                subtitle: 'Last 3 months',
                onAdd: () => context.push(AppRoutes.journey),
              ),
              const SizedBox(height: 10),
              _buildItemToAdd(
                icon: Icons.photo_camera_outlined,
                title: 'Shop photo',
                subtitle: 'Shows your business',
                onAdd: () => context.push(AppRoutes.journey),
              ),
              const SizedBox(height: 12),

              // Verified Summary Card (Fixed 22px Overflow)
              GestureDetector(
                onTap: () => context.push(AppRoutes.journey),
                child: Container(
                  padding: const EdgeInsets.symmetric(
                    horizontal: 16,
                    vertical: 14,
                  ),
                  decoration: BoxDecoration(
                    color: AppColors.subtleMintSurface,
                    borderRadius: BorderRadius.circular(16),
                    border: Border.all(color: AppColors.borderCard),
                  ),
                  child: Row(
                    mainAxisAlignment: MainAxisAlignment.spaceBetween,
                    children: <Widget>[
                      Expanded(
                        child: Row(
                          children: <Widget>[
                            const Icon(
                              Icons.check_circle_rounded,
                              size: 20,
                              color: AppColors.primaryContainer,
                            ),
                            const SizedBox(width: 10),
                            Expanded(
                              child: Text(
                                '3 things already verified (Aadhaar, Udyam, UPI)',
                                style: AppTypography.bodySm.copyWith(
                                  fontWeight: FontWeight.w600,
                                  color: AppColors.primary,
                                ),
                                maxLines: 2,
                                overflow: TextOverflow.ellipsis,
                              ),
                            ),
                          ],
                        ),
                      ),
                      const SizedBox(width: 8),
                      const Icon(
                        Icons.chevron_right_rounded,
                        size: 20,
                        color: AppColors.textSecondary,
                      ),
                    ],
                  ),
                ),
              ),
              const SizedBox(height: 20),

              // Schemes You May Qualify For Section
              Text(
                'Schemes you may qualify for',
                style: AppTypography.headlineSm,
              ),
              const SizedBox(height: 12),

              // Card 1: MUDRA Shishu
              GestureDetector(
                onTap: () => context.push(AppRoutes.schemeDetail),
                child: Container(
                  padding: const EdgeInsets.all(16),
                  decoration: BoxDecoration(
                    color: AppColors.mintSurface,
                    borderRadius: BorderRadius.circular(16),
                    border: Border.all(
                      color: AppColors.onPrimaryContainer.withValues(alpha: 0.50),
                    ),
                    boxShadow: const <BoxShadow>[
                      BoxShadow(
                        color: Color(0x0C0F2A5C),
                        blurRadius: 12,
                        offset: Offset(0, 4),
                      ),
                    ],
                  ),
                  child: Row(
                    mainAxisAlignment: MainAxisAlignment.spaceBetween,
                    children: <Widget>[
                      Expanded(
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: <Widget>[
                            Row(
                              children: <Widget>[
                                Text(
                                  'MUDRA Shishu',
                                  style: AppTypography.labelLg.copyWith(
                                    fontWeight: FontWeight.w700,
                                  ),
                                ),
                                const SizedBox(width: 8),
                                Container(
                                  padding: const EdgeInsets.symmetric(
                                    horizontal: 8,
                                    vertical: 2,
                                  ),
                                  decoration: BoxDecoration(
                                    color: AppColors.badgeAmberBg,
                                    borderRadius: BorderRadius.circular(9999),
                                  ),
                                  child: Text(
                                    'Best Match',
                                    style: AppTypography.labelSm.copyWith(
                                      color: AppColors.badgeAmberText,
                                    ),
                                  ),
                                ),
                              ],
                            ),
                            const SizedBox(height: 4),
                            Text(
                              'Up to ₹50,000 · No collateral',
                              style: AppTypography.bodySm,
                            ),
                          ],
                        ),
                      ),
                      const Icon(
                        Icons.chevron_right_rounded,
                        size: 22,
                        color: AppColors.primary,
                      ),
                    ],
                  ),
                ),
              ),
              const SizedBox(height: 10),

              // Card 2: PMEGP
              GestureDetector(
                onTap: () => context.push(AppRoutes.schemeDetail),
                child: Container(
                  padding: const EdgeInsets.all(16),
                  decoration: BoxDecoration(
                    color: AppColors.surfaceCard,
                    borderRadius: BorderRadius.circular(16),
                    border: Border.all(color: AppColors.borderCard),
                    boxShadow: const <BoxShadow>[
                      BoxShadow(
                        color: Color(0x0C0F2A5C),
                        blurRadius: 12,
                        offset: Offset(0, 4),
                      ),
                    ],
                  ),
                  child: Row(
                    mainAxisAlignment: MainAxisAlignment.spaceBetween,
                    children: <Widget>[
                      Expanded(
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: <Widget>[
                            Text(
                              'PMEGP',
                              style: AppTypography.labelLg.copyWith(
                                fontWeight: FontWeight.w700,
                              ),
                            ),
                            const SizedBox(height: 4),
                            Text(
                              'Government subsidy for equipment',
                              style: AppTypography.bodySm,
                            ),
                          ],
                        ),
                      ),
                      const Icon(
                        Icons.chevron_right_rounded,
                        size: 22,
                        color: AppColors.textSecondary,
                      ),
                    ],
                  ),
                ),
              ),
              const SizedBox(height: 80),
            ],
          ),
        ],
      ),
    );
  }

  Widget _buildItemToAdd({
    required IconData icon,
    required String title,
    required String subtitle,
    required VoidCallback onAdd,
  }) {
    return Container(
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(
        color: AppColors.surfaceCard,
        borderRadius: BorderRadius.circular(16),
        border: Border.all(color: AppColors.borderCard),
        boxShadow: const <BoxShadow>[
          BoxShadow(
            color: Color(0x0C0F2A5C),
            blurRadius: 12,
            offset: Offset(0, 4),
          ),
        ],
      ),
      child: Row(
        mainAxisAlignment: MainAxisAlignment.spaceBetween,
        children: <Widget>[
          Expanded(
            child: Row(
              children: <Widget>[
                Container(
                  width: 44,
                  height: 44,
                  decoration: BoxDecoration(
                    color: AppColors.mintSurface,
                    borderRadius: BorderRadius.circular(12),
                  ),
                  child: Icon(icon, size: 22, color: AppColors.primaryContainer),
                ),
                const SizedBox(width: 14),
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: <Widget>[
                      Text(
                        title,
                        style: AppTypography.labelLg.copyWith(
                          fontWeight: FontWeight.w700,
                        ),
                      ),
                      Text(subtitle, style: AppTypography.bodySm),
                    ],
                  ),
                ),
              ],
            ),
          ),
          const SizedBox(width: 8),
          ElevatedButton(
            onPressed: onAdd,
            style: ElevatedButton.styleFrom(
              backgroundColor: AppColors.mintSurface,
              foregroundColor: AppColors.primary,
              elevation: 0,
              padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 8),
              shape: const StadiumBorder(),
              minimumSize: Size.zero,
            ),
            child: Text(
              'Add',
              style: AppTypography.labelMd.copyWith(
                fontWeight: FontWeight.w700,
                color: AppColors.primary,
              ),
            ),
          ),
        ],
      ),
    );
  }

  Widget _buildLiveCreditTab(BuildContext context, WidgetRef ref) {
    final collectionAsync = ref.watch(collectionSessionProvider);
    final schemesAsync = ref.watch(schemesLiveProvider);
    final lspAsync = ref.watch(lspEligibilityProvider);

    return NidharaScaffold(
      backgroundColor: AppColors.background,
      body: ListView(
        padding: const EdgeInsets.fromLTRB(20, 16, 20, 120),
        children: <Widget>[
          Row(
            mainAxisAlignment: MainAxisAlignment.spaceBetween,
            children: <Widget>[
              Text(
                'Credit',
                style: AppTypography.headlineLg.copyWith(color: AppColors.textPrimary),
              ),
              OutlinedButton.icon(
                onPressed: () => context.push(AppRoutes.creditJourney),
                icon: const Icon(Icons.timeline_rounded, size: 18),
                label: const Text('Checklist'),
              ),
            ],
          ),
          const SizedBox(height: 16),
          collectionAsync.when(
            loading: () => const LinearProgressIndicator(),
            error: (err, _) => LiveErrorRetryCard(
              message: err.toString(),
              onRetry: () => ref.invalidate(collectionSessionProvider),
            ),
            data: (coll) {
              if (coll == null) return const SizedBox.shrink();
              return Container(
                padding: const EdgeInsets.all(16),
                decoration: BoxDecoration(
                  color: AppColors.surfaceCard,
                  borderRadius: BorderRadius.circular(20),
                  border: Border.all(color: AppColors.borderCard),
                ),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: <Widget>[
                    Text('Collection & Readiness', style: AppTypography.headlineSm),
                    const SizedBox(height: 6),
                    Text(
                      'Status: ${coll.status} · ${coll.completionPct}% complete',
                      style: AppTypography.bodyMd,
                    ),
                    if (coll.missingFields.isNotEmpty)
                      Padding(
                        padding: const EdgeInsets.only(top: 6),
                        child: Text(
                          'Missing: ${coll.missingFields.join(', ')}',
                          style: AppTypography.bodySm.copyWith(color: AppColors.badgeAmberText),
                        ),
                      ),
                  ],
                ),
              );
            },
          ),
          const SizedBox(height: 16),
          // Explicit user-triggered Loan Assessment (never triggered automatically)
          Container(
            padding: const EdgeInsets.all(16),
            decoration: BoxDecoration(
              color: AppColors.surfaceCard,
              borderRadius: BorderRadius.circular(20),
              border: Border.all(color: AppColors.borderCard),
            ),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: <Widget>[
                Text('Loan Readiness Assessment', style: AppTypography.headlineSm),
                const SizedBox(height: 6),
                Text(
                  'Run an assessment only when you are ready to evaluate credit purpose, prudence, and scheme fit.',
                  style: AppTypography.bodySm,
                ),
                const SizedBox(height: 12),
                ElevatedButton.icon(
                  onPressed: lspAsync.isLoading
                      ? null
                      : () => ref.read(lspEligibilityProvider.notifier).evaluate(
                            statedPurpose: 'working capital or business growth',
                          ),
                  icon: const Icon(Icons.fact_check_outlined),
                  label: Text(
                    lspAsync.isLoading ? 'Assessing...' : 'Check Loan Readiness',
                  ),
                ),
                const SizedBox(height: 12),
                lspAsync.when(
                  loading: () => const LinearProgressIndicator(),
                  error: (err, _) => LiveErrorRetryCard(
                    message: err.toString(),
                    onRetry: () => ref.read(lspEligibilityProvider.notifier).evaluate(
                          statedPurpose: 'working capital or business growth',
                        ),
                  ),
                  data: (assessment) {
                    if (assessment == null) return const SizedBox.shrink();
                    return Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: <Widget>[
                        Text(
                          'Purpose: ${assessment.purposeClassification ?? '—'}',
                          style: AppTypography.bodyLg.copyWith(fontWeight: FontWeight.w600),
                        ),
                        const SizedBox(height: 4),
                        Text(
                          'Prudence: ${assessment.prudenceDecision ?? '—'}',
                          style: AppTypography.bodyMd.copyWith(color: AppColors.primary),
                        ),
                        if (assessment.prudenceRationale != null) ...<Widget>[
                          const SizedBox(height: 4),
                          Text(assessment.prudenceRationale!, style: AppTypography.bodySm),
                        ],
                        if (assessment.specificGap != null) ...<Widget>[
                          const SizedBox(height: 4),
                          Text(
                            'Gap: ${assessment.specificGap!}',
                            style: AppTypography.bodySm.copyWith(color: AppColors.badgeAmberText),
                          ),
                        ],
                      ],
                    );
                  },
                ),
              ],
            ),
          ),
          const SizedBox(height: 20),
          Text('Available Government Schemes', style: AppTypography.headlineSm),
          const SizedBox(height: 10),
          schemesAsync.when(
            loading: () => const Center(child: CircularProgressIndicator()),
            error: (err, _) => LiveErrorRetryCard(
              message: err.toString(),
              onRetry: () => ref.invalidate(schemesLiveProvider),
            ),
            data: (schemes) {
              if (schemes.isEmpty) {
                return Text('No schemes returned from backend.', style: AppTypography.bodySm);
              }
              return Column(
                children: schemes
                    .map(
                      (s) => Card(
                        margin: const EdgeInsets.only(bottom: 10),
                        child: ListTile(
                          title: Text(
                            s.schemeName,
                            style: AppTypography.bodyLg.copyWith(fontWeight: FontWeight.w600),
                          ),
                          subtitle: Text(
                            '${s.schemeType ?? 'Credit Scheme'} · Max: ${formatInrOrDash(s.creditFacilityMaxInr)}',
                            style: AppTypography.bodySm,
                          ),
                          trailing: const Icon(Icons.chevron_right_rounded),
                          onTap: () => context.push(AppRoutes.schemeDetail),
                        ),
                      ),
                    )
                    .toList(),
              );
            },
          ),
        ],
      ),
    );
  }
}
