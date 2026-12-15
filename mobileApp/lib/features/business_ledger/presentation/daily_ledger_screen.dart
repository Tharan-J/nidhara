import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:uuid/uuid.dart';

import '../../../app/theme/app_spacing.dart';
import '../../../app/theme/theme_extensions.dart';
import '../../../core/errors/app_failure.dart';
import '../../../core/utils/currency_formatter.dart';
import '../../../l10n/app_localizations.dart';
import '../../../shared/providers/core_providers.dart';
import '../../../shared/widgets/financial_widgets.dart';
import '../../../shared/widgets/nidhara_common_widgets.dart';
import '../../../shared/widgets/nidhara_scaffold.dart';
import '../../../shared/widgets/status_badges.dart';
import '../domain/ledger_entry.dart';

/// Screen 09 — Daily Sales & Expenses Ledger with Confirmation & Duplicate Guard.
class DailyLedgerScreen extends ConsumerStatefulWidget {
  const DailyLedgerScreen({super.key});

  @override
  ConsumerState<DailyLedgerScreen> createState() => _DailyLedgerScreenState();
}

class _DailyLedgerScreenState extends ConsumerState<DailyLedgerScreen> {
  static const _uuid = Uuid();

  final TextEditingController _amountCtrl = TextEditingController();
  final TextEditingController _noteCtrl = TextEditingController();

  LedgerEntryType _type = LedgerEntryType.sale;
  LedgerCategory _category = LedgerCategory.cashSale;
  String? _errorText;

  @override
  void dispose() {
    _amountCtrl.dispose();
    _noteCtrl.dispose();
    super.dispose();
  }

  List<LedgerCategory> get _availableCategories {
    return LedgerCategory.values
        .where((c) => _type == LedgerEntryType.sale ? c.isIncome : !c.isIncome)
        .toList();
  }

  Future<void> _previewAndConfirm() async {
    final l10n = AppLocalizations.of(context);
    final lang = ref.read(languageProvider);
    final parsed = double.tryParse(_amountCtrl.text.trim()) ?? 0;
    final draft = LedgerDraft(
      idempotencyKey: 'manual-${_uuid.v4()}',
      type: _type,
      category: _category,
      amountInr: parsed,
      date: DateTime.now(),
      description: _noteCtrl.text.trim().isEmpty
          ? _category.labelForLanguage(lang.code)
          : _noteCtrl.text.trim(),
    );

    try {
      draft.validate();
      setState(() => _errorText = null);
    } on AppFailure catch (e) {
      setState(() => _errorText = e.message);
      return;
    }

    await showModalBottomSheet<void>(
      context: context,
      isScrollControlled: true,
      shape: const RoundedRectangleBorder(
        borderRadius: BorderRadius.vertical(top: Radius.circular(24)),
      ),
      builder: (sheetCtx) {
        return ConfirmationSheet(
          title: l10n.voiceConfirmTitle,
          description: 'Owner-entered records are marked as self-declared until matched with a bill or bank transaction.',
          details: <String, String>{
            'Type': _type == LedgerEntryType.sale ? 'Sale / Income' : 'Expense',
            'Amount': CurrencyFormatter.formatInr(draft.amountInr),
            'Category': draft.category.labelForLanguage(lang.code),
            'Date': 'Today',
            'Note': draft.description,
          },
          confirmLabel: l10n.confirmAction,
          cancelLabel: l10n.cancelAction,
          onConfirm: () {
            final added = ref
                .read(businessLedgerProvider.notifier)
                .addConfirmedDraft(draft);
            Navigator.of(sheetCtx).pop();
            if (added) {
              _amountCtrl.clear();
              _noteCtrl.clear();
              ScaffoldMessenger.of(context).showSnackBar(
                const SnackBar(
                  content: Text('Entry saved as self-declared record (T4).'),
                ),
              );
            }
          },
          onCancel: () => Navigator.of(sheetCtx).pop(),
        );
      },
    );
  }

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context);
    final ledger = ref.watch(businessLedgerProvider);
    final lang = ref.watch(languageProvider);
    final colors = context.nidharaColors;

    return NidharaScaffold(
      appBar: NidharaAppBar(title: l10n.moreSalesExpenses),
      body: ListView(
        padding: AppSpacing.screenInsets,
        children: <Widget>[
          Row(
            children: <Widget>[
              Expanded(
                child: FinancialAmountCard(
                  title: 'Recorded sales',
                  amount: ledger.totalRecordedSales,
                  subtitle: 'Includes self-declared',
                  tone: StatusTone.completed,
                ),
              ),
              const SizedBox(width: AppSpacing.sm),
              Expanded(
                child: FinancialAmountCard(
                  title: 'Recorded expenses',
                  amount: ledger.totalRecordedExpenses,
                  subtitle: 'Materials & utilities',
                  tone: StatusTone.inProgress,
                ),
              ),
            ],
          ),
          const SizedBox(height: AppSpacing.md),
          NidharaCard(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: <Widget>[
                Text(
                  'Add Today’s Entry',
                  style: Theme.of(context).textTheme.titleLarge,
                ),
                const SizedBox(height: AppSpacing.sm),
                SegmentedButton<LedgerEntryType>(
                  segments: const <ButtonSegment<LedgerEntryType>>[
                    ButtonSegment(
                      value: LedgerEntryType.sale,
                      label: Text('Sale / Income'),
                      icon: Icon(Icons.arrow_downward_rounded),
                    ),
                    ButtonSegment(
                      value: LedgerEntryType.expense,
                      label: Text('Expense'),
                      icon: Icon(Icons.arrow_upward_rounded),
                    ),
                  ],
                  selected: <LedgerEntryType>{_type},
                  onSelectionChanged: (sel) {
                    setState(() {
                      _type = sel.first;
                      _category = _availableCategories.first;
                    });
                  },
                ),
                const SizedBox(height: AppSpacing.sm),
                Wrap(
                  spacing: 8,
                  runSpacing: 8,
                  children: _availableCategories.map((cat) {
                    final selected = cat == _category;
                    return ChoiceChip(
                      label: Text(cat.labelForLanguage(lang.code)),
                      selected: selected,
                      onSelected: (_) => setState(() => _category = cat),
                    );
                  }).toList(),
                ),
                const SizedBox(height: AppSpacing.sm),
                TextField(
                  controller: _amountCtrl,
                  keyboardType: TextInputType.number,
                  decoration: const InputDecoration(
                    labelText: 'Amount (₹)',
                    hintText: 'e.g. 5000',
                    prefixText: '₹ ',
                  ),
                ),
                const SizedBox(height: AppSpacing.sm),
                TextField(
                  controller: _noteCtrl,
                  decoration: const InputDecoration(
                    labelText: 'Purpose / short note',
                    hintText: 'e.g. Blouse stitching or cloth purchase',
                  ),
                ),
                if (_errorText != null) ...<Widget>[
                  const SizedBox(height: AppSpacing.xs),
                  Text(
                    _errorText!,
                    style: Theme.of(context).textTheme.bodySmall
                        ?.copyWith(color: colors.destructiveRed),
                  ),
                ],
                const SizedBox(height: AppSpacing.md),
                NidharaPrimaryButton(
                  label: 'Review & Save Entry',
                  onPressed: _previewAndConfirm,
                ),
              ],
            ),
          ),
          const SizedBox(height: AppSpacing.lg),
          Text('Recent Entries', style: Theme.of(context).textTheme.titleLarge),
          const SizedBox(height: AppSpacing.sm),
          if (ledger.entries.isEmpty)
            const EmptyState(
              title: 'No Ledger Entries Yet',
              message:
                  'No daily sales or expenses recorded. Add today’s entry using the form above.',
              icon: Icons.receipt_long_outlined,
            )
          else
            ...ledger.entries.map((entry) {
            final isSale = entry.type == LedgerEntryType.sale;
            return Padding(
              padding: const EdgeInsets.only(bottom: AppSpacing.xs),
              child: NidharaCard(
                padding: const EdgeInsets.all(14),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: <Widget>[
                    Row(
                      children: <Widget>[
                        Expanded(
                          child: Text(
                            entry.description,
                            style: Theme.of(context).textTheme.titleMedium,
                          ),
                        ),
                        Text(
                          '${isSale ? '+' : '-'} ${CurrencyFormatter.formatInr(entry.amountInr)}',
                          style: Theme.of(context).textTheme.titleMedium
                              ?.copyWith(
                                color: isSale
                                    ? colors.forestGreen
                                    : colors.inProgressText,
                                fontWeight: FontWeight.w800,
                              ),
                        ),
                      ],
                    ),
                    const SizedBox(height: 6),
                    Wrap(
                      spacing: 8,
                      runSpacing: 6,
                      children: <Widget>[
                        StatusChip(
                          label: entry.category.labelForLanguage(lang.code),
                          tone: StatusTone.neutral,
                        ),
                        EvidenceTierBadge(
                          tier: entry.tier,
                          languageCode: lang.code,
                        ),
                      ],
                    ),
                  ],
                ),
              ),
            );
          }),
        ],
      ),
    );
  }
}
