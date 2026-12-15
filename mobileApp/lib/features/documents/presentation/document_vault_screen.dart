import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../../app/router/app_routes.dart';
import '../../../app/theme/app_spacing.dart';
import '../../../app/theme/theme_extensions.dart';
import '../../../core/config/app_config.dart';
import '../../../core/utils/currency_formatter.dart';
import '../../../l10n/app_localizations.dart';
import '../../../shared/providers/core_providers.dart';
import '../../../shared/widgets/financial_widgets.dart';
import '../../../shared/widgets/motion_widgets.dart';
import '../../../shared/widgets/nidhara_common_widgets.dart';
import '../../../shared/widgets/nidhara_scaffold.dart';
import '../../../shared/widgets/status_badges.dart';
import '../domain/business_document.dart';

/// Screen 11 — Organized Business Document Vault.
class DocumentVaultScreen extends ConsumerWidget {
  const DocumentVaultScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l10n = AppLocalizations.of(context);
    final docs = ref.watch(documentVaultProvider);
    final lang = ref.watch(languageProvider);
    final colors = context.nidharaColors;

    return NidharaScaffold(
      appBar: NidharaAppBar(title: l10n.documentsTitle),
      body: ListView(
        padding: AppSpacing.screenInsets,
        children: <Widget>[
          NidharaPrimaryButton(
            label: l10n.documentsUploadCta,
            icon: Icons.add_a_photo_outlined,
            onPressed: () => context.push(AppRoutes.documentCapture),
          ),
          const SizedBox(height: AppSpacing.md),
          if (docs.isEmpty)
            EmptyState(
              icon: Icons.folder_open_rounded,
              title: l10n.documentsTitle,
              message: l10n.documentsEmpty,
            )
          else
            ...docs.asMap().entries.map((entry) {
              final index = entry.key;
              final doc = entry.value;
              final (
                String verLabel,
                StatusTone verTone,
              ) = switch (doc.verificationState) {
                DocumentVerificationState.verified => (
                  'Verified source',
                  StatusTone.completed,
                ),
                DocumentVerificationState.partiallyCorroborated => (
                  'Partially matched',
                  StatusTone.info,
                ),
                DocumentVerificationState.selfReportedPending => (
                  'OCR confirmed • Pending check',
                  StatusTone.inProgress,
                ),
                DocumentVerificationState.flaggedDuplicate => (
                  'Duplicate flagged',
                  StatusTone.attention,
                ),
              };

              return StaggeredSlideIn(
                key: ValueKey<String>('doc-${doc.id}'),
                index: index,
                child: Padding(
                  padding: const EdgeInsets.only(bottom: AppSpacing.sm),
                  child: NidharaCard(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: <Widget>[
                        Row(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: <Widget>[
                            Icon(
                              doc.category == DocumentCategory.bankStatement
                                  ? Icons.account_balance_rounded
                                  : Icons.receipt_long_rounded,
                              color: colors.forestGreen,
                            ),
                            const SizedBox(width: AppSpacing.xs),
                            Expanded(
                              child: Column(
                                crossAxisAlignment: CrossAxisAlignment.start,
                                children: <Widget>[
                                  Text(
                                    doc.title,
                                    style: Theme.of(context)
                                        .textTheme
                                        .titleMedium,
                                  ),
                                  const SizedBox(height: 2),
                                  Text(
                                    '${doc.category.labelForLanguage(lang.code)} • '
                                    '${doc.uploadedAt.day}/${doc.uploadedAt.month}/${doc.uploadedAt.year}',
                                    style: Theme.of(context)
                                        .textTheme
                                        .bodySmall,
                                  ),
                                ],
                              ),
                            ),
                            if (AppConfig.hasLiveBackend &&
                                doc.processingState ==
                                    DocumentProcessingState.uploading)
                              AccessibleIconButton(
                                icon: Icons.refresh_rounded,
                                tooltip: 'Refresh OCR status',
                                color: colors.forestGreen,
                                onPressed: () => ref
                                    .read(documentVaultProvider.notifier)
                                    .refreshDocumentStatus(doc.id),
                              ),
                            if (doc.canDelete)
                              AccessibleIconButton(
                                icon: Icons.delete_outline_rounded,
                                tooltip: 'Delete document',
                                color: colors.destructiveRed,
                                onPressed: () => ref
                                    .read(documentVaultProvider.notifier)
                                    .removeDocument(doc.id),
                              ),
                          ],
                        ),
                        const SizedBox(height: AppSpacing.sm),
                        Wrap(
                          spacing: 8,
                          runSpacing: 6,
                          children: <Widget>[
                            StatusChip(label: verLabel, tone: verTone),
                            EvidenceTierBadge(
                              tier: doc.evidenceTier,
                              languageCode: lang.code,
                            ),
                          ],
                        ),
                        if (doc.ocrFields != null) ...<Widget>[
                          const SizedBox(height: AppSpacing.xs),
                          Text(
                            'Extracted: ${doc.ocrFields!.vendorOrParty} • '
                            '${CurrencyFormatter.formatInr(doc.ocrFields!.amountInr)}',
                            style: Theme.of(context).textTheme.bodySmall,
                          ),
                        ],
                        if (doc.missingDetails != null) ...<Widget>[
                          const SizedBox(height: 6),
                          Text(
                            doc.missingDetails!,
                            style: Theme.of(context).textTheme.bodySmall
                                ?.copyWith(color: colors.inProgressText),
                          ),
                        ],
                        if (doc.processingState ==
                                DocumentProcessingState.needsReview &&
                            doc.ocrFields != null) ...<Widget>[
                          const SizedBox(height: AppSpacing.sm),
                          OutlinedButton(
                            onPressed: () {
                              ref
                                  .read(documentVaultProvider.notifier)
                                  .confirmOcrFields(doc.id, doc.ocrFields!);
                              ScaffoldMessenger.of(context).showSnackBar(
                                const SnackBar(
                                  content: Text(
                                    'OCR fields confirmed. Sent for consistency check.',
                                  ),
                                ),
                              );
                            },
                            child: const Text('Confirm Extracted Details'),
                          ),
                        ],
                      ],
                    ),
                  ),
                ),
              );
            }),
        ],
      ),
    );
  }
}
