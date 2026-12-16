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

/// Screen 08 — Scheme Detail (MUDRA Shishu Loan)
/// Rebuilt to strictly reproduce `nidhara_scheme_detail_mudra_shishu/code.html`.
class SchemeDetailScreen extends ConsumerWidget {
  const SchemeDetailScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final isMock = ref.watch(appModeProvider).isMock;
    if (!isMock) {
      return _buildLiveSchemeDetail(context, ref);
    }
    return NidharaScaffold(
      backgroundColor: AppColors.background,
      body: Stack(
        children: <Widget>[
          Column(
            children: <Widget>[
              // Top Bar
              Container(
                height: 56,
                padding: const EdgeInsets.symmetric(horizontal: 12),
                child: Row(
                  mainAxisAlignment: MainAxisAlignment.spaceBetween,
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
                    IconButton(
                      onPressed: () {},
                      icon: const Icon(
                        Icons.volume_up_rounded,
                        color: AppColors.primary,
                      ),
                    ),
                  ],
                ),
              ),

              // Scrollable Details
              Expanded(
                child: ListView(
                  padding: const EdgeInsets.symmetric(horizontal: 20, vertical: 8),
                  children: <Widget>[
                    // Good Fit Badge & Title
                    Align(
                      alignment: Alignment.centerLeft,
                      child: Container(
                        padding: const EdgeInsets.symmetric(
                          horizontal: 12,
                          vertical: 4,
                        ),
                        decoration: BoxDecoration(
                          color: AppColors.mintSurface,
                          borderRadius: BorderRadius.circular(9999),
                        ),
                        child: Row(
                          mainAxisSize: MainAxisSize.min,
                          children: <Widget>[
                            const Icon(
                              Icons.check_circle_rounded,
                              size: 16,
                              color: AppColors.badgeMintText,
                            ),
                            const SizedBox(width: 6),
                            Text(
                              'Good fit',
                              style: AppTypography.labelMd.copyWith(
                                color: AppColors.badgeMintText,
                              ),
                            ),
                          ],
                        ),
                      ),
                    ),
                    const SizedBox(height: 8),
                    Text(
                      'MUDRA Shishu Loan',
                      style: AppTypography.headlineLg.copyWith(
                        color: AppColors.primary,
                      ),
                    ),
                    const SizedBox(height: 2),
                    Text(
                      'Government of India · Ministry of Finance',
                      style: AppTypography.bodySm,
                    ),
                    const SizedBox(height: 20),

                    // Section 1: WHAT THIS SCHEME OFFERS
                    _buildSectionHeader('WHAT THIS SCHEME OFFERS'),
                    const SizedBox(height: 8),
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
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: <Widget>[
                          Text(
                            "Designed for small businesses just getting started or needing a small boost for equipment, stock, or working capital. You don't need to pledge any property or collateral to apply.",
                            style: AppTypography.bodyMd.copyWith(height: 1.5),
                          ),
                          const SizedBox(height: 16),
                          const Divider(color: AppColors.borderCard),
                          const SizedBox(height: 16),
                          GridView.count(
                            shrinkWrap: true,
                            physics: const NeverScrollableScrollPhysics(),
                            crossAxisCount: 2,
                            childAspectRatio: 2.2,
                            mainAxisSpacing: 12,
                            crossAxisSpacing: 12,
                            children: <Widget>[
                              _buildOfferStat('Loan limit', 'Up to ₹50,000', isPrimary: true),
                              _buildOfferStat('Security', 'No collateral needed'),
                              _buildOfferStat('Interest', 'As per lender'),
                              _buildOfferStat('Who applies', 'You, via your lender'),
                            ],
                          ),
                        ],
                      ),
                    ),
                    const SizedBox(height: 20),

                    // Section 2: DO YOU MEET THE CRITERIA
                    _buildSectionHeader('DO YOU MEET THE CRITERIA'),
                    const SizedBox(height: 8),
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
                      child: Column(
                        children: <Widget>[
                          _buildCriteriaRow(
                            isMet: true,
                            text: 'Business is a non-farm micro enterprise',
                          ),
                          const SizedBox(height: 14),
                          _buildCriteriaRow(
                            isMet: true,
                            text: 'Loan amount within ₹50,000 limit',
                          ),
                          const SizedBox(height: 14),
                          _buildCriteriaRow(
                            isMet: true,
                            text: 'Udyam & Aadhaar identity verified',
                          ),
                          const SizedBox(height: 14),
                          // Pending Criteria Row
                          Row(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: <Widget>[
                              const Icon(
                                Icons.schedule_rounded,
                                size: 22,
                                color: AppColors.badgeAmberText,
                              ),
                              const SizedBox(width: 12),
                              Expanded(
                                child: Column(
                                  crossAxisAlignment: CrossAxisAlignment.start,
                                  children: <Widget>[
                                    Text(
                                      '12 months of transaction history',
                                      style: AppTypography.bodyMd,
                                    ),
                                    const SizedBox(height: 6),
                                    Container(
                                      padding: const EdgeInsets.all(10),
                                      decoration: BoxDecoration(
                                        color: AppColors.badgeAmberBg.withValues(alpha: 0.60),
                                        borderRadius: BorderRadius.circular(12),
                                      ),
                                      child: Text(
                                        'You have 9 months — add 3 more months of bank statements to strengthen this',
                                        style: AppTypography.bodySm.copyWith(
                                          color: AppColors.badgeAmberText,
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
                    ),
                    const SizedBox(height: 20),

                    // Section 3: NIDHARA'S HONEST TAKE
                    Container(
                      padding: const EdgeInsets.all(20),
                      decoration: BoxDecoration(
                        color: AppColors.mintSurface,
                        borderRadius: BorderRadius.circular(24),
                        border: Border.all(
                          color: AppColors.onPrimaryContainer.withValues(alpha: 0.60),
                        ),
                      ),
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: <Widget>[
                          Row(
                            children: <Widget>[
                              Container(
                                width: 32,
                                height: 32,
                                decoration: const BoxDecoration(
                                  color: AppColors.surfaceCard,
                                  shape: BoxShape.circle,
                                ),
                                child: const Icon(
                                  Icons.handshake_outlined,
                                  size: 18,
                                  color: AppColors.badgeMintText,
                                ),
                              ),
                              const SizedBox(width: 10),
                              Text(
                                "Nidhara's honest take",
                                style: AppTypography.headlineSm.copyWith(
                                  color: AppColors.badgeMintText,
                                ),
                              ),
                            ],
                          ),
                          const SizedBox(height: 12),
                          Text(
                            'This looks like a strong fit for your tailoring unit — your revenue has been steady and this scheme is built for equipment and stock needs. Before applying, note that you have ₹6,000 in unpaid customer dues; collecting that first could cover part of what you need.',
                            style: AppTypography.bodyMd.copyWith(height: 1.5),
                          ),
                          const SizedBox(height: 12),
                          GestureDetector(
                            onTap: () {},
                            child: Row(
                              children: <Widget>[
                                Text(
                                  'Compare with PMEGP instead ',
                                  style: AppTypography.labelLg.copyWith(
                                    color: AppColors.badgeMintText,
                                  ),
                                ),
                                const Icon(
                                  Icons.chevron_right_rounded,
                                  size: 18,
                                  color: AppColors.badgeMintText,
                                ),
                              ],
                            ),
                          ),
                        ],
                      ),
                    ),
                    const SizedBox(height: 100),
                  ],
                ),
              ),
            ],
          ),

          // Bottom Action Button Sticky Bar
          Positioned(
            bottom: 0,
            left: 0,
            right: 0,
            child: Container(
              padding: const EdgeInsets.symmetric(horizontal: 20, vertical: 14),
              decoration: BoxDecoration(
                color: AppColors.background.withValues(alpha: 0.95),
                border: Border(
                  top: BorderSide(
                    color: AppColors.borderCard.withValues(alpha: 0.60),
                  ),
                ),
              ),
              child: SizedBox(
                height: 52,
                child: ElevatedButton.icon(
                  onPressed: () => context.push(AppRoutes.auth),
                  icon: const Text('Continue to apply'),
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
            ),
          ),
        ],
      ),
    );
  }

  Widget _buildSectionHeader(String title) {
    return Padding(
      padding: const EdgeInsets.only(left: 4),
      child: Text(
        title,
        style: AppTypography.labelSm.copyWith(
          color: AppColors.textSecondary,
          letterSpacing: 0.8,
        ),
      ),
    );
  }

  Widget _buildOfferStat(String label, String value, {bool isPrimary = false}) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: <Widget>[
        Text(label, style: AppTypography.labelSm),
        const SizedBox(height: 2),
        Text(
          value,
          style: AppTypography.labelLg.copyWith(
            color: isPrimary ? AppColors.primary : AppColors.textPrimary,
            fontWeight: FontWeight.w700,
          ),
        ),
      ],
    );
  }

  Widget _buildCriteriaRow({required bool isMet, required String text}) {
    return Row(
      children: <Widget>[
        const Icon(
          Icons.check_circle_rounded,
          size: 22,
          color: AppColors.badgeMintText,
        ),
        const SizedBox(width: 12),
        Expanded(child: Text(text, style: AppTypography.bodyMd)),
      ],
    );
  }

  Widget _buildLiveSchemeDetail(BuildContext context, WidgetRef ref) {
    final schemesAsync = ref.watch(schemesLiveProvider);
    final dossierAsync = ref.watch(schemeDossierProvider);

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
                Text('Scheme Details & Dossier', style: AppTypography.headlineSm),
              ],
            ),
          ),
          Expanded(
            child: schemesAsync.when(
              loading: () => const Center(child: CircularProgressIndicator()),
              error: (err, _) => Padding(
                padding: const EdgeInsets.all(20),
                child: LiveErrorRetryCard(
                  message: err.toString(),
                  onRetry: () => ref.invalidate(schemesLiveProvider),
                ),
              ),
              data: (schemes) {
                if (schemes.isEmpty) {
                  return Center(
                    child: Text('No schemes available.', style: AppTypography.bodyMd),
                  );
                }
                final scheme = schemes.first;
                return ListView(
                  padding: const EdgeInsets.all(20),
                  children: <Widget>[
                    Text(scheme.schemeName, style: AppTypography.headlineMd),
                    const SizedBox(height: 6),
                    Text(
                      '${scheme.schemeType ?? 'Credit Scheme'} · Max Facility: ${formatInrOrDash(scheme.creditFacilityMaxInr)}',
                      style: AppTypography.bodyMd,
                    ),
                    if (scheme.collateralRule != null) ...<Widget>[
                      const SizedBox(height: 6),
                      Text('Collateral: ${scheme.collateralRule}', style: AppTypography.bodySm),
                    ],
                    const SizedBox(height: 20),
                    ElevatedButton.icon(
                      onPressed: dossierAsync.isLoading
                          ? null
                          : () => ref
                                .read(schemeDossierProvider.notifier)
                                .generate(schemeCode: scheme.schemeCode),
                      icon: const Icon(Icons.description_outlined),
                      label: Text(
                        dossierAsync.isLoading
                            ? 'Generating Dossier...'
                            : 'Generate Loan Dossier',
                      ),
                    ),
                    const SizedBox(height: 16),
                    dossierAsync.when(
                      loading: () => const LinearProgressIndicator(),
                      error: (err, _) => LiveErrorRetryCard(
                        message: err.toString(),
                        onRetry: () => ref
                            .read(schemeDossierProvider.notifier)
                            .generate(schemeCode: scheme.schemeCode),
                      ),
                      data: (dossier) {
                        if (dossier == null) return const SizedBox.shrink();
                        return Container(
                          padding: const EdgeInsets.all(16),
                          decoration: BoxDecoration(
                            color: AppColors.surfaceCard,
                            borderRadius: BorderRadius.circular(16),
                            border: Border.all(color: AppColors.borderCard),
                          ),
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: <Widget>[
                              Text('Generated Dossier Summary', style: AppTypography.titleMd),
                              const SizedBox(height: 6),
                              Text(
                                (dossier.lspNarrative['summary'] ?? 'Dossier generated.').toString(),
                                style: AppTypography.bodyMd,
                              ),
                              const SizedBox(height: 8),
                              Text(dossier.clarificationSummary, style: AppTypography.bodySm),
                              const SizedBox(height: 8),
                              Text(dossier.disclaimer, style: AppTypography.bodySm),
                            ],
                          ),
                        );
                      },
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
