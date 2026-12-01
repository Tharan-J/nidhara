import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../app/theme/app_spacing.dart';
import '../../../app/theme/theme_extensions.dart';
import '../../../core/utils/currency_formatter.dart';
import '../../../l10n/app_localizations.dart';
import '../../../shared/providers/core_providers.dart';
import '../../../shared/widgets/nidhara_common_widgets.dart';
import '../../../shared/widgets/nidhara_scaffold.dart';
import '../../../shared/widgets/status_badges.dart';
import '../domain/financial_evidence_models.dart';

/// Screen 13 — Business Transaction Evidence Graph.
///
/// Shows simple expandable relationship paths for entrepreneurs plus an
/// optional detailed relationship graph mode, explicitly ensuring multiple
/// instalment payments for one sale are never double-counted as multiple sales.
class EvidenceGraphScreen extends ConsumerStatefulWidget {
  const EvidenceGraphScreen({super.key});

  @override
  ConsumerState<EvidenceGraphScreen> createState() =>
      _EvidenceGraphScreenState();
}

class _EvidenceGraphScreenState extends ConsumerState<EvidenceGraphScreen> {
  bool _detailedGraphMode = false;

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context);
    final graph = ref.watch(evidenceGraphProvider);
    final lang = ref.watch(languageProvider);
    final colors = context.nidharaColors;

    final nodeById = <String, EvidenceGraphNode>{
      for (final node in graph.nodes) node.id: node,
    };

    return NidharaScaffold(
      appBar: NidharaAppBar(
        title: l10n.moreEvidenceGraph,
        actions: <Widget>[
          TextButton(
            onPressed: () =>
                setState(() => _detailedGraphMode = !_detailedGraphMode),
            child: Text(_detailedGraphMode ? 'Simple view' : 'Detailed links'),
          ),
        ],
      ),
      body: ListView(
        padding: AppSpacing.screenInsets,
        children: <Widget>[
          NidharaCard(
            backgroundColor: colors.mintSurface,
            child: Row(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: <Widget>[
                Icon(Icons.merge_type_rounded, color: colors.forestGreen),
                const SizedBox(width: AppSpacing.sm),
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: <Widget>[
                      Text(
                        'Instalment Protection Rule',
                        style: Theme.of(context).textTheme.titleMedium,
                      ),
                      const SizedBox(height: 4),
                      Text(
                        'Customer Order #98 had 2 UPI payments (₹6,000 advance + ₹8,500 delivery). '
                        'NIDHARA links both payments to 1 sale of ₹14,500 instead of counting 2 sales.',
                        style: Theme.of(context).textTheme.bodySmall,
                      ),
                    ],
                  ),
                ),
              ],
            ),
          ),
          const SizedBox(height: AppSpacing.md),

          // Entrepreneur Expandable Relationship Cards
          ExpansionTile(
            initiallyExpanded: true,
            shape: RoundedRectangleBorder(
              borderRadius: BorderRadius.circular(20),
              side: BorderSide(color: colors.cardBorder),
            ),
            collapsedShape: RoundedRectangleBorder(
              borderRadius: BorderRadius.circular(20),
              side: BorderSide(color: colors.cardBorder),
            ),
            backgroundColor: colors.whiteCard,
            collapsedBackgroundColor: colors.whiteCard,
            title: Text(
              'Sale Chain: Meenakshi Bridal Boutique (Order #98)',
              style: Theme.of(context).textTheme.titleMedium,
            ),
            subtitle: const Text(
              '1 order • 2 UPI instalments • ₹14,500 settled',
            ),
            children: <Widget>[
              Padding(
                padding: const EdgeInsets.fromLTRB(16, 0, 16, 16),
                child: Column(
                  children: <Widget>[
                    _ChainNodeTile(node: nodeById['cust-1']!, lang: lang.code),
                    const _ChainConnector('placed 1 stitching order'),
                    _ChainNodeTile(node: nodeById['ord-98']!, lang: lang.code),
                    const _ChainConnector('paid in 2 instalments'),
                    Row(
                      children: <Widget>[
                        Expanded(
                          child: _ChainNodeTile(
                            node: nodeById['pay-1']!,
                            lang: lang.code,
                          ),
                        ),
                        const SizedBox(width: 8),
                        Expanded(
                          child: _ChainNodeTile(
                            node: nodeById['pay-2']!,
                            lang: lang.code,
                          ),
                        ),
                      ],
                    ),
                    const _ChainConnector('settled to bank'),
                    _ChainNodeTile(node: nodeById['bank-1']!, lang: lang.code),
                  ],
                ),
              ),
            ],
          ),
          const SizedBox(height: AppSpacing.md),
          ExpansionTile(
            initiallyExpanded: true,
            shape: RoundedRectangleBorder(
              borderRadius: BorderRadius.circular(20),
              side: BorderSide(color: colors.cardBorder),
            ),
            collapsedShape: RoundedRectangleBorder(
              borderRadius: BorderRadius.circular(20),
              side: BorderSide(color: colors.cardBorder),
            ),
            backgroundColor: colors.whiteCard,
            collapsedBackgroundColor: colors.whiteCard,
            title: Text(
              'Supplier & Expense Chain: Madurai Silk Mills',
              style: Theme.of(context).textTheme.titleMedium,
            ),
            subtitle: const Text(
              'Raw cloth purchase supporting production capacity',
            ),
            children: <Widget>[
              Padding(
                padding: const EdgeInsets.fromLTRB(16, 0, 16, 16),
                child: Column(
                  children: <Widget>[
                    _ChainNodeTile(node: nodeById['owner']!, lang: lang.code),
                    const _ChainConnector('purchased fabric'),
                    _ChainNodeTile(node: nodeById['sup-1']!, lang: lang.code),
                    const _ChainConnector('invoice MSM-214'),
                    _ChainNodeTile(node: nodeById['exp-1']!, lang: lang.code),
                  ],
                ),
              ),
            ],
          ),

          if (_detailedGraphMode) ...<Widget>[
            const SizedBox(height: AppSpacing.lg),
            Text(
              'Detailed Relationship Edges (${graph.edges.length})',
              style: Theme.of(context).textTheme.titleLarge,
            ),
            const SizedBox(height: AppSpacing.sm),
            ...graph.edges.map((edge) {
              final from = nodeById[edge.fromId];
              final to = nodeById[edge.toId];
              return Padding(
                padding: const EdgeInsets.only(bottom: AppSpacing.xs),
                child: NidharaCard(
                  padding: const EdgeInsets.all(12),
                  child: Row(
                    children: <Widget>[
                      Icon(Icons.link_rounded, color: colors.brandNavy),
                      const SizedBox(width: 8),
                      Expanded(
                        child: Text(
                          '${from?.label ?? edge.fromId}  →  [${edge.relationship}]  →  ${to?.label ?? edge.toId}',
                          style: Theme.of(context).textTheme.bodySmall,
                        ),
                      ),
                    ],
                  ),
                ),
              );
            }),
          ],
        ],
      ),
    );
  }
}

class _ChainNodeTile extends StatelessWidget {
  const _ChainNodeTile({required this.node, required this.lang});

  final EvidenceGraphNode node;
  final String lang;

  @override
  Widget build(BuildContext context) {
    final colors = context.nidharaColors;
    return Container(
      width: double.infinity,
      padding: const EdgeInsets.all(12),
      decoration: BoxDecoration(
        color: colors.subtleMintSurface,
        borderRadius: BorderRadius.circular(14),
        border: Border.all(color: colors.cardBorder),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: <Widget>[
          Text(node.label, style: Theme.of(context).textTheme.titleMedium),
          if (node.amountInr != null) ...<Widget>[
            const SizedBox(height: 2),
            Text(
              CurrencyFormatter.formatInr(node.amountInr!),
              style: Theme.of(context).textTheme.bodyMedium?.copyWith(
                color: colors.forestGreen,
                fontWeight: FontWeight.w700,
              ),
            ),
          ],
          if (node.note != null) ...<Widget>[
            const SizedBox(height: 4),
            Text(node.note!, style: Theme.of(context).textTheme.bodySmall),
          ],
          const SizedBox(height: 6),
          EvidenceTierBadge(tier: node.tier, languageCode: lang),
        ],
      ),
    );
  }
}

class _ChainConnector extends StatelessWidget {
  const _ChainConnector(this.label);

  final String label;

  @override
  Widget build(BuildContext context) {
    final colors = context.nidharaColors;
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 4),
      child: Row(
        mainAxisAlignment: MainAxisAlignment.center,
        children: <Widget>[
          Icon(
            Icons.arrow_downward_rounded,
            size: 16,
            color: colors.secondaryText,
          ),
          const SizedBox(width: 4),
          Text(label, style: Theme.of(context).textTheme.bodySmall),
        ],
      ),
    );
  }
}
