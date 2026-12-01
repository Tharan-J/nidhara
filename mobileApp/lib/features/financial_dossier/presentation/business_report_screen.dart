import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../../app/router/app_routes.dart';
import '../../../app/theme/app_spacing.dart';
import '../../../app/theme/theme_extensions.dart';
import '../../../core/utils/currency_formatter.dart';
import '../../../l10n/app_localizations.dart';
import '../../../shared/widgets/nidhara_common_widgets.dart';
import '../../../shared/widgets/nidhara_scaffold.dart';
import '../../../shared/widgets/status_badges.dart';
import '../../business_profile/domain/business_profile.dart';
import '../../documents/domain/business_document.dart';
import '../../financial_evidence/domain/financial_evidence_models.dart';
import '../../schemes/domain/scheme_models.dart';

/// Screen 17 — Lender-Ready Financial Dossier ("Your Business Report").
class BusinessReportScreen extends ConsumerWidget {
  const BusinessReportScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l10n = AppLocalizations.of(context);
    final profile = ref.watch(businessProfileProvider);
    final evidence = ref.watch(financialEvidenceProvider);
    final proof = ref.watch(incomeFloorProofProvider);
    final docs = ref.watch(documentVaultProvider);
    final schemes = ref.watch(schemesProvider);
    final colors = context.nidharaColors;

    final exportSummary = StringBuffer()
      ..writeln('NIDHARA BUSINESS READINESS REPORT (DEMO)')
      ..writeln('Business: ${profile.businessName} (${profile.ownerName})')
      ..writeln('Location: ${profile.location}')
      ..writeln(
        'Funding Goal: ${CurrencyFormatter.formatInr(profile.fundingRequirementInr)} (${profile.fundingPurpose})',
      )
      ..writeln(
        'Owner-Declared Revenue: ${CurrencyFormatter.formatInr(evidence.ownerDeclaredRevenueInr)}/mo',
      )
      ..writeln(
        'Evidence-Supported Revenue Floor: ${CurrencyFormatter.formatInr(evidence.supportedRevenueFloorInr)}/mo',
      )
      ..writeln('Calculation Version: ${proof.calculationVersion}')
      ..writeln('Preliminary Scheme Match: ${schemes.first.name}')
      ..writeln(
        'Note: Preparation report only; not a credit score or sanction.',
      );

    return NidharaScaffold(
      appBar: NidharaAppBar(title: l10n.reportTitle),
      body: ListView(
        padding: AppSpacing.screenInsets,
        children: <Widget>[
          DemoModePill(label: l10n.demoModeBadge),
          const SizedBox(height: AppSpacing.xs),
          Text(
            l10n.reportSubtitle,
            style: Theme.of(context).textTheme.bodyMedium
                ?.copyWith(color: colors.secondaryText),
          ),
          const SizedBox(height: AppSpacing.md),

          NidharaCard(
            backgroundColor: colors.mintSurface,
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: <Widget>[
                Text(
                  profile.businessName,
                  style: Theme.of(context).textTheme.headlineMedium,
                ),
                const SizedBox(height: 4),
                Text(
                  '${profile.ownerName} • ${profile.location}',
                  style: Theme.of(context).textTheme.bodyMedium,
                ),
                const SizedBox(height: 6),
                Text(
                  'Funding Need: ${CurrencyFormatter.formatInr(profile.fundingRequirementInr)} — ${profile.fundingPurpose}',
                  style: Theme.of(context).textTheme.bodySmall,
                ),
              ],
            ),
          ),
          const SizedBox(height: AppSpacing.md),

          NidharaCard(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: <Widget>[
                Text(
                  'Financial & Evidence Summary',
                  style: Theme.of(context).textTheme.titleMedium,
                ),
                const SizedBox(height: AppSpacing.xs),
                _ReportRow(
                  'Owner-declared sales',
                  CurrencyFormatter.formatInr(evidence.ownerDeclaredRevenueInr),
                ),
                _ReportRow(
                  'Income supported by records',
                  CurrencyFormatter.formatInr(
                    evidence.supportedRevenueFloorInr,
                  ),
                ),
                _ReportRow(
                  'Claims under review',
                  CurrencyFormatter.formatInr(evidence.underReviewInr),
                ),
                _ReportRow(
                  'Excluded non-business / duplicates',
                  CurrencyFormatter.formatInr(evidence.excludedNonBusinessInr),
                ),
                _ReportRow('Calculation version', proof.calculationVersion),
              ],
            ),
          ),
          const SizedBox(height: AppSpacing.md),

          NidharaCard(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: <Widget>[
                Text(
                  'Verification Findings & Missing Details',
                  style: Theme.of(context).textTheme.titleMedium,
                ),
                const SizedBox(height: AppSpacing.xs),
                const Text(
                  '• 2 UPI instalments for Order #98 merged into 1 sale (₹14,500).',
                ),
                const SizedBox(height: 4),
                const Text(
                  '• ₹10,000 circular self-transfer & 1 duplicate scan excluded.',
                ),
                const SizedBox(height: 4),
                const Text(
                  '• Missing: Machine quotation & clarification on ₹6,000 family transfer.',
                ),
              ],
            ),
          ),
          const SizedBox(height: AppSpacing.md),

          NidharaCard(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: <Widget>[
                Text(
                  'Supporting Documents (${docs.length})',
                  style: Theme.of(context).textTheme.titleMedium,
                ),
                const SizedBox(height: AppSpacing.xs),
                ...docs.map(
                  (d) => Padding(
                    padding: const EdgeInsets.only(bottom: 4),
                    child: Text(
                      '• ${d.title} (${d.evidenceTier.code})',
                      style: Theme.of(context).textTheme.bodySmall,
                    ),
                  ),
                ),
              ],
            ),
          ),
          const SizedBox(height: AppSpacing.md),

          NidharaSecondaryButton(
            label: 'Copy / Export Summary Text (Demo)',
            icon: Icons.download_outlined,
            onPressed: () async {
              await Clipboard.setData(
                ClipboardData(text: exportSummary.toString()),
              );
              if (!context.mounted) return;
              ScaffoldMessenger.of(context).showSnackBar(
                const SnackBar(
                  content: Text(
                    'Business report summary copied. PDF download requires live backend service.',
                  ),
                ),
              );
            },
          ),
          const SizedBox(height: AppSpacing.sm),
          NidharaPrimaryButton(
            label: l10n.reportShareReview,
            icon: Icons.verified_user_outlined,
            onPressed: () => context.push(AppRoutes.applicationApproval),
          ),
        ],
      ),
    );
  }
}

class _ReportRow extends StatelessWidget {
  const _ReportRow(this.label, this.value);

  final String label;
  final String value;

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 5),
      child: Row(
        children: <Widget>[
          Expanded(
            child: Text(label, style: Theme.of(context).textTheme.bodySmall),
          ),
          Text(
            value,
            style: Theme.of(context).textTheme.bodyMedium
                ?.copyWith(fontWeight: FontWeight.w700),
          ),
        ],
      ),
    );
  }
}
