import 'package:flutter/material.dart';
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
import '../domain/business_profile.dart';

/// Screen 08 — Guided One-Question-at-a-Time Business Profile Editor.
class BusinessProfileScreen extends ConsumerStatefulWidget {
  const BusinessProfileScreen({super.key});

  @override
  ConsumerState<BusinessProfileScreen> createState() =>
      _BusinessProfileScreenState();
}

class _BusinessProfileScreenState extends ConsumerState<BusinessProfileScreen> {
  int _stepIndex = 0;
  bool _editMode = false;

  late final TextEditingController _nameCtrl;
  late final TextEditingController _ownerCtrl;
  late final TextEditingController _categoryCtrl;
  late final TextEditingController _locationCtrl;
  late final TextEditingController _yearsCtrl;
  late final TextEditingController _fundingCtrl;
  late final TextEditingController _purposeCtrl;
  late final TextEditingController _revenueCtrl;
  late final TextEditingController _expenseCtrl;

  @override
  void initState() {
    super.initState();
    final p = ref.read(businessProfileProvider);
    _nameCtrl = TextEditingController(text: p.businessName);
    _ownerCtrl = TextEditingController(text: p.ownerName);
    _categoryCtrl = TextEditingController(text: p.category);
    _locationCtrl = TextEditingController(text: p.location);
    _yearsCtrl = TextEditingController(
      text: (p.operatingDurationMonths ~/ 12).toString(),
    );
    _fundingCtrl = TextEditingController(
      text: p.fundingRequirementInr.toStringAsFixed(0),
    );
    _purposeCtrl = TextEditingController(text: p.fundingPurpose);
    _revenueCtrl = TextEditingController(
      text: p.declaredMonthlyRevenueInr.toStringAsFixed(0),
    );
    _expenseCtrl = TextEditingController(
      text: p.declaredMonthlyExpensesInr.toStringAsFixed(0),
    );
  }

  @override
  void dispose() {
    _nameCtrl.dispose();
    _ownerCtrl.dispose();
    _categoryCtrl.dispose();
    _locationCtrl.dispose();
    _yearsCtrl.dispose();
    _fundingCtrl.dispose();
    _purposeCtrl.dispose();
    _revenueCtrl.dispose();
    _expenseCtrl.dispose();
    super.dispose();
  }

  void _saveProfile() {
    final current = ref.read(businessProfileProvider);
    final years = int.tryParse(_yearsCtrl.text.trim()) ?? 4;
    final funding =
        double.tryParse(_fundingCtrl.text.trim()) ??
        current.fundingRequirementInr;
    final revenue =
        double.tryParse(_revenueCtrl.text.trim()) ??
        current.declaredMonthlyRevenueInr;
    final expenses =
        double.tryParse(_expenseCtrl.text.trim()) ??
        current.declaredMonthlyExpensesInr;

    ref
        .read(businessProfileProvider.notifier)
        .updateProfile(
          current.copyWith(
            businessName: _nameCtrl.text.trim(),
            ownerName: _ownerCtrl.text.trim(),
            category: _categoryCtrl.text.trim(),
            location: _locationCtrl.text.trim(),
            operatingDurationMonths: years * 12,
            fundingRequirementInr: funding,
            fundingPurpose: _purposeCtrl.text.trim(),
            declaredMonthlyRevenueInr: revenue,
            declaredMonthlyExpensesInr: expenses,
          ),
        );

    setState(() => _editMode = false);
    ScaffoldMessenger.of(context)
        .showSnackBar(const SnackBar(content: Text('Business profile saved.')));
  }

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context);
    final profile = ref.watch(businessProfileProvider);
    final colors = context.nidharaColors;

    final questions =
        <
          ({
            String question,
            String hint,
            TextEditingController controller,
            TextInputType keyboard,
          })
        >[
          (
            question: 'What is your business name?',
            hint: 'e.g. Sri Lakshmi Tailoring',
            controller: _nameCtrl,
            keyboard: TextInputType.text,
          ),
          (
            question: 'Owner full name',
            hint: 'Name as per bank account',
            controller: _ownerCtrl,
            keyboard: TextInputType.name,
          ),
          (
            question: 'What work does your business do?',
            hint: 'e.g. Tailoring, Dairy, Welding, Street Food',
            controller: _categoryCtrl,
            keyboard: TextInputType.text,
          ),
          (
            question: 'Town / City & State',
            hint: 'e.g. Madurai, Tamil Nadu',
            controller: _locationCtrl,
            keyboard: TextInputType.text,
          ),
          (
            question: 'How many years have you been running it?',
            hint: 'Years in operation',
            controller: _yearsCtrl,
            keyboard: TextInputType.number,
          ),
          (
            question: 'How much funding are you preparing for (₹)?',
            hint: 'e.g. 150000',
            controller: _fundingCtrl,
            keyboard: TextInputType.number,
          ),
          (
            question: 'What will the funding be used for?',
            hint: 'e.g. 2 industrial sewing machines',
            controller: _purposeCtrl,
            keyboard: TextInputType.text,
          ),
          (
            question: 'Approximate monthly sales you declare (₹)?',
            hint: 'Self-declared monthly revenue',
            controller: _revenueCtrl,
            keyboard: TextInputType.number,
          ),
          (
            question: 'Approximate monthly expenses (₹)?',
            hint: 'Cloth, rent, electricity, wages',
            controller: _expenseCtrl,
            keyboard: TextInputType.number,
          ),
        ];

    return NidharaScaffold(
      appBar: NidharaAppBar(
        title: l10n.moreBusinessProfile,
        actions: <Widget>[
          IconButton(
            tooltip: 'Use Voice Assistant',
            icon: const Icon(Icons.mic_rounded),
            onPressed: () => context.push(AppRoutes.voiceAssistant),
          ),
        ],
      ),
      body: _editMode
          ? Padding(
              padding: AppSpacing.screenInsets,
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: <Widget>[
                  LinearProgressIndicator(
                    value: (_stepIndex + 1) / questions.length,
                    color: colors.forestGreen,
                    backgroundColor: colors.mintSurface,
                  ),
                  const SizedBox(height: AppSpacing.md),
                  Text(
                    'Question ${_stepIndex + 1} of ${questions.length}',
                    style: Theme.of(context).textTheme.labelMedium,
                  ),
                  const SizedBox(height: AppSpacing.xs),
                  Text(
                    questions[_stepIndex].question,
                    style: Theme.of(context).textTheme.headlineMedium,
                  ),
                  const SizedBox(height: AppSpacing.md),
                  TextField(
                    controller: questions[_stepIndex].controller,
                    keyboardType: questions[_stepIndex].keyboard,
                    decoration: InputDecoration(
                      hintText: questions[_stepIndex].hint,
                    ),
                  ),
                  const Spacer(),
                  Row(
                    children: <Widget>[
                      Expanded(
                        child: NidharaSecondaryButton(
                          label: _stepIndex == 0
                              ? l10n.cancelAction
                              : l10n.backAction,
                          onPressed: () {
                            if (_stepIndex == 0) {
                              setState(() => _editMode = false);
                            } else {
                              setState(() => _stepIndex--);
                            }
                          },
                        ),
                      ),
                      const SizedBox(width: AppSpacing.sm),
                      Expanded(
                        child: NidharaPrimaryButton(
                          label: _stepIndex == questions.length - 1
                              ? l10n.saveAction
                              : l10n.continueAction,
                          onPressed: () {
                            if (_stepIndex == questions.length - 1) {
                              _saveProfile();
                            } else {
                              setState(() => _stepIndex++);
                            }
                          },
                        ),
                      ),
                    ],
                  ),
                ],
              ),
            )
          : ListView(
              padding: AppSpacing.screenInsets,
              children: <Widget>[
                if (profile.isDemo) ...<Widget>[
                  Align(
                    alignment: Alignment.centerLeft,
                    child: DemoModePill(label: l10n.demoModeBadge),
                  ),
                  const SizedBox(height: AppSpacing.sm),
                ],
                NidharaCard(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: <Widget>[
                      _ProfileRow('Business name', profile.businessName),
                      _ProfileRow('Owner', profile.ownerName),
                      _ProfileRow('Category', profile.category),
                      _ProfileRow('Location', profile.location),
                      _ProfileRow(
                        'Operating duration',
                        '${profile.operatingDurationMonths ~/ 12} years',
                      ),
                      _ProfileRow(
                        'Funding goal',
                        CurrencyFormatter.formatInr(
                          profile.fundingRequirementInr,
                        ),
                      ),
                      _ProfileRow('Funding purpose', profile.fundingPurpose),
                      _ProfileRow(
                        'Declared monthly sales',
                        CurrencyFormatter.formatInr(
                          profile.declaredMonthlyRevenueInr,
                        ),
                      ),
                      _ProfileRow(
                        'Declared monthly expenses',
                        CurrencyFormatter.formatInr(
                          profile.declaredMonthlyExpensesInr,
                        ),
                      ),
                    ],
                  ),
                ),
                const SizedBox(height: AppSpacing.md),
                NidharaCard(
                  backgroundColor: colors.subtleMintSurface,
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: <Widget>[
                      Text(
                        'Existing business records',
                        style: Theme.of(context).textTheme.titleMedium,
                      ),
                      const SizedBox(height: AppSpacing.xs),
                      Wrap(
                        spacing: 8,
                        runSpacing: 6,
                        children: profile.existingRecords
                            .map(
                              (r) => StatusChip(
                                label: r,
                                tone: StatusTone.info,
                                icon: Icons.check_circle_outline_rounded,
                              ),
                            )
                            .toList(),
                      ),
                    ],
                  ),
                ),
                const SizedBox(height: AppSpacing.lg),
                NidharaPrimaryButton(
                  label: 'Update Answers Step-by-Step',
                  icon: Icons.edit_outlined,
                  onPressed: () => setState(() {
                    _stepIndex = 0;
                    _editMode = true;
                  }),
                ),
              ],
            ),
    );
  }
}

class _ProfileRow extends StatelessWidget {
  const _ProfileRow(this.label, this.value);

  final String label;
  final String value;

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 7),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: <Widget>[
          Expanded(
            flex: 2,
            child: Text(label, style: Theme.of(context).textTheme.bodySmall),
          ),
          Expanded(
            flex: 3,
            child: Text(
              value,
              textAlign: TextAlign.right,
              style: Theme.of(context).textTheme.bodyMedium
                  ?.copyWith(fontWeight: FontWeight.w600),
            ),
          ),
        ],
      ),
    );
  }
}
