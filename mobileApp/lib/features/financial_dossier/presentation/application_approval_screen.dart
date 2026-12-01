import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../app/theme/app_spacing.dart';
import '../../../app/theme/theme_extensions.dart';
import '../../../core/utils/currency_formatter.dart';
import '../../../l10n/app_localizations.dart';
import '../../../shared/widgets/nidhara_common_widgets.dart';
import '../../../shared/widgets/nidhara_scaffold.dart';
import '../../business_profile/domain/business_profile.dart';
import '../../consent/domain/consent_state.dart';
import '../../credit_journey/domain/credit_journey_models.dart';
import '../../documents/domain/business_document.dart';
import '../../financial_evidence/domain/financial_evidence_models.dart';
import '../../schemes/domain/scheme_models.dart';

/// Screen 18 — Explicit Application & External Sharing Approval.
///
/// Requires explicit entrepreneur confirmation before preparing or sharing
/// any dossier, and never simulates real lender acceptance or portal submission.
class ApplicationApprovalScreen extends ConsumerStatefulWidget {
  const ApplicationApprovalScreen({super.key});

  @override
  ConsumerState<ApplicationApprovalScreen> createState() =>
      _ApplicationApprovalScreenState();
}

class _ApplicationApprovalScreenState
    extends ConsumerState<ApplicationApprovalScreen> {
  bool _confirmedAccuracy = false;
  bool _confirmedShareConsent = false;

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context);
    final profile = ref.watch(businessProfileProvider);
    final evidence = ref.watch(financialEvidenceProvider);
    final docs = ref.watch(documentVaultProvider);
    final schemes = ref.watch(schemesProvider);
    final approved = ref.watch(dossierApprovedProvider);
    final colors = context.nidharaColors;

    final canConfirm = _confirmedAccuracy && _confirmedShareConsent;

    return NidharaScaffold(
      appBar: NidharaAppBar(title: l10n.approvalTitle),
      body: ListView(
        padding: AppSpacing.screenInsets,
        children: <Widget>[
          NidharaCard(
            backgroundColor: colors.inProgressBackground,
            borderColor: colors.sunriseOrange.withValues(alpha: 0.4),
            child: Row(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: <Widget>[
                Icon(Icons.shield_outlined, color: colors.inProgressText),
                const SizedBox(width: 8),
                Expanded(
                  child: Text(
                    l10n.approvalWarning,
                    style: Theme.of(context).textTheme.bodySmall?.copyWith(
                      color: colors.inProgressText,
                      fontWeight: FontWeight.w600,
                    ),
                  ),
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
                  'Sharing Summary',
                  style: Theme.of(context).textTheme.titleLarge,
                ),
                const SizedBox(height: AppSpacing.sm),
                _SummaryItem('Selected Scheme', schemes.first.name),
                const _SummaryItem(
                  'Recipient',
                  'Participating MUDRA Partner Bank (Only when you submit)',
                ),
                _SummaryItem('Purpose', profile.fundingPurpose),
                _SummaryItem(
                  'Financial Summary Included',
                  'Declared ${CurrencyFormatter.formatInr(profile.declaredMonthlyRevenueInr)} | '
                      'Evidence Floor ${CurrencyFormatter.formatInr(evidence.supportedRevenueFloorInr)}',
                ),
                _SummaryItem(
                  'Documents Included',
                  '${docs.where((d) => d.verificationState != DocumentVerificationState.flaggedDuplicate).length} non-duplicate records',
                ),
              ],
            ),
          ),
          const SizedBox(height: AppSpacing.md),

          CheckboxListTile(
            value: _confirmedAccuracy,
            onChanged: (v) => setState(() => _confirmedAccuracy = v ?? false),
            title: const Text(
              'I have reviewed my business profile, documents, and evidence summary.',
            ),
            controlAffinity: ListTileControlAffinity.leading,
          ),
          CheckboxListTile(
            value: _confirmedShareConsent,
            onChanged: (v) =>
                setState(() => _confirmedShareConsent = v ?? false),
            title: const Text(
              'I authorize preparing this Business Report for my review before any external lender submission.',
            ),
            controlAffinity: ListTileControlAffinity.leading,
          ),
          const SizedBox(height: AppSpacing.md),

          if (approved)
            NidharaCard(
              backgroundColor: colors.completedBackground,
              child: Row(
                children: <Widget>[
                  Icon(Icons.check_circle_rounded, color: colors.forestGreen),
                  const SizedBox(width: 8),
                  const Expanded(
                    child: Text(
                      'Report preparation approved locally. Connect an authorized bank/portal integration on the backend to submit externally.',
                    ),
                  ),
                ],
              ),
            )
          else
            NidharaPrimaryButton(
              label: l10n.approvalConfirmButton,
              onPressed: canConfirm
                  ? () async {
                      await ref
                          .read(consentProvider.notifier)
                          .setConsent(ConsentKey.externalDossierSharing, true);
                      ref.read(dossierApprovedProvider.notifier).approve();
                      if (!context.mounted) return;
                      ScaffoldMessenger.of(context).showSnackBar(
                        const SnackBar(
                          content: Text(
                            'Preparation approved. No external loan portal submission was simulated.',
                          ),
                        ),
                      );
                    }
                  : null,
            ),
        ],
      ),
    );
  }
}

class _SummaryItem extends StatelessWidget {
  const _SummaryItem(this.label, this.value);

  final String label;
  final String value;

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.only(bottom: 10),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: <Widget>[
          Text(label, style: Theme.of(context).textTheme.labelMedium),
          const SizedBox(height: 2),
          Text(value, style: Theme.of(context).textTheme.bodyMedium),
        ],
      ),
    );
  }
}
