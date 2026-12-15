import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:url_launcher/url_launcher.dart';

import '../../../app/theme/app_spacing.dart';
import '../../../app/theme/theme_extensions.dart';
import '../../../l10n/app_localizations.dart';
import '../../../shared/providers/core_providers.dart';
import '../../../shared/widgets/financial_widgets.dart';
import '../../../shared/widgets/motion_widgets.dart';
import '../../../shared/widgets/nidhara_common_widgets.dart';
import '../../../shared/widgets/nidhara_scaffold.dart';
import '../../../shared/widgets/status_badges.dart';
import '../domain/scheme_models.dart';

/// Phase 4 — AI Scheme Matching & Official PostgreSQL Scheme Catalogue Exploration.
class SchemesScreen extends ConsumerStatefulWidget {
  const SchemesScreen({super.key});

  @override
  ConsumerState<SchemesScreen> createState() => _SchemesScreenState();
}

class _SchemesScreenState extends ConsumerState<SchemesScreen> {
  int _tabIndex = 0; // 0 = Recommended for You, 1 = Explore Catalogue
  final TextEditingController _searchController = TextEditingController();
  String? _selectedCategory;

  @override
  void dispose() {
    _searchController.dispose();
    super.dispose();
  }

  Future<void> _openOfficialSource(BuildContext context, String? url) async {
    if (url == null || url.isEmpty) return;
    final uri = Uri.tryParse(url);
    if (uri == null || (uri.scheme != 'https' && uri.scheme != 'http')) return;
    final launched = await launchUrl(uri, mode: LaunchMode.externalApplication);
    if (!launched && context.mounted) {
      ScaffoldMessenger.of(context)
          .showSnackBar(SnackBar(content: Text('Official portal: $url')));
    }
  }

  void _onSearchChanged(String value) {
    ref
        .read(schemeCatalogueNotifierProvider.notifier)
        .fetchCatalogue(query: value, category: _selectedCategory);
  }

  void _onCategorySelected(String? category) {
    setState(() => _selectedCategory = category);
    ref.read(schemeCatalogueNotifierProvider.notifier).fetchCatalogue(
      query: _searchController.text,
      category: category,
    );
  }

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context);
    final lang = ref.watch(languageProvider);
    final schemes = ref.watch(schemesProvider);
    final catalogueState = ref.watch(schemeCatalogueNotifierProvider);
    final colors = context.nidharaColors;

    final categories = <({String? code, String labelEn, String labelTa})>[
      (code: null, labelEn: 'All Schemes', labelTa: 'அனைத்து திட்டங்கள்'),
      (code: 'MICRO', labelEn: 'Micro Loans', labelTa: 'நுண்கடன்கள்'),
      (code: 'SUBSIDY', labelEn: 'Subsidies', labelTa: 'மானியங்கள்'),
      (code: 'GUARANTEE', labelEn: 'Guarantees', labelTa: 'உத்தரவாதம்'),
      (code: 'GREENFIELD', labelEn: 'Greenfield', labelTa: 'புதிய தொழில்'),
    ];

    return NidharaScaffold(
      appBar: NidharaAppBar(title: l10n.schemesTitle),
      body: Column(
        children: <Widget>[
          // Dual View Switcher
          Padding(
            padding: const EdgeInsets.fromLTRB(16, 12, 16, 8),
            child: SegmentedButton<int>(
              segments: <ButtonSegment<int>>[
                ButtonSegment<int>(
                  value: 0,
                  label: Text(
                    lang.code == 'ta'
                        ? 'உங்களுக்குப் பரிந்துரைக்கப்பட்டவை'
                        : 'Recommended for You',
                  ),
                  icon: const Icon(Icons.star_outline_rounded),
                ),
                ButtonSegment<int>(
                  value: 1,
                  label: Text(
                    lang.code == 'ta'
                        ? 'அரசுத் திட்டங்கள் பட்டியல்'
                        : 'Explore Catalogue',
                  ),
                  icon: const Icon(Icons.saved_search_rounded),
                ),
              ],
              selected: <int>{_tabIndex},
              onSelectionChanged: (set) =>
                  setState(() => _tabIndex = set.first),
            ),
          ),

          Expanded(
            child: _tabIndex == 0
                ? ListView(
                    padding: AppSpacing.screenInsets,
                    children: <Widget>[
                      Text(
                        l10n.schemesSubtitle,
                        style: Theme.of(context).textTheme.bodyMedium
                            ?.copyWith(color: colors.secondaryText),
                      ),
                      const SizedBox(height: AppSpacing.sm),
                      NidharaCard(
                        backgroundColor: colors.inProgressBackground,
                        borderColor: colors.sunriseOrange.withValues(
                          alpha: 0.4,
                        ),
                        padding: const EdgeInsets.all(14),
                        child: Row(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: <Widget>[
                            Icon(
                              Icons.info_outline_rounded,
                              color: colors.inProgressText,
                            ),
                            const SizedBox(width: AppSpacing.xs),
                            Expanded(
                              child: Text(
                                l10n.schemesDisclaimer,
                                style: Theme.of(context).textTheme.bodySmall
                                    ?.copyWith(
                                      color: colors.inProgressText,
                                      fontWeight: FontWeight.w600,
                                    ),
                              ),
                            ),
                          ],
                        ),
                      ),
                      const SizedBox(height: AppSpacing.md),
                      ...schemes.asMap().entries.map((entry) {
                        final index = entry.key;
                        final scheme = entry.value;
                        final tone = switch (scheme.matchStatus) {
                          PreliminaryMatchStatus.potentialMatch =>
                            StatusTone.completed,
                          PreliminaryMatchStatus.needsMoreRecords =>
                            StatusTone.inProgress,
                          PreliminaryMatchStatus.guaranteeSupport =>
                            StatusTone.info,
                        };

                        return StaggeredSlideIn(
                          key: ValueKey<String>('scheme-${scheme.id}'),
                          index: index,
                          child: Padding(
                            padding: const EdgeInsets.only(
                              bottom: AppSpacing.md,
                            ),
                            child: NidharaCard(
                              child: Column(
                                crossAxisAlignment: CrossAxisAlignment.start,
                                children: <Widget>[
                                  Wrap(
                                    spacing: 8,
                                    runSpacing: 6,
                                    children: <Widget>[
                                      StatusChip(
                                        label: scheme.matchStatus
                                            .labelForLanguage(lang.code),
                                        tone: tone,
                                      ),
                                      StatusChip(
                                        label: scheme.shortTag,
                                        tone: scheme.isGuaranteeScheme
                                            ? StatusTone.info
                                            : StatusTone.neutral,
                                        icon: scheme.isGuaranteeScheme
                                            ? Icons.shield_outlined
                                            : Icons.account_balance_outlined,
                                      ),
                                    ],
                                  ),
                                  const SizedBox(height: AppSpacing.sm),
                                  Text(
                                    scheme.name,
                                    style: Theme.of(context).textTheme
                                        .titleLarge?.copyWith(
                                          color: colors.brandNavy,
                                        ),
                                  ),
                                  const SizedBox(height: 6),
                                  Text(
                                    scheme.purposeForLanguage(lang.code),
                                    style: Theme.of(context).textTheme
                                        .bodyMedium,
                                  ),
                                  if (scheme.verifiedTermsSummary != null) ...<Widget>[
                                    const SizedBox(height: AppSpacing.sm),
                                    Container(
                                      width: double.infinity,
                                      padding: const EdgeInsets.all(12),
                                      decoration: BoxDecoration(
                                        color: colors.subtleMintSurface,
                                        borderRadius: BorderRadius.circular(12),
                                      ),
                                      child: Text(
                                        scheme.verifiedTermsSummary!,
                                        style: Theme.of(context).textTheme
                                            .bodySmall,
                                      ),
                                    ),
                                  ],
                                  const SizedBox(height: AppSpacing.md),
                                  _RequirementGroup(
                                    title: l10n.schemesSatisfied,
                                    items: scheme.satisfiedRequirements,
                                    icon: Icons.check_circle_outline_rounded,
                                    iconColor: colors.forestGreen,
                                  ),
                                  if (scheme.missingRequirements.isNotEmpty) ...<Widget>[
                                    const SizedBox(height: AppSpacing.sm),
                                    _RequirementGroup(
                                      title: l10n.schemesMissing,
                                      items: scheme.missingRequirements,
                                      icon: Icons.pending_actions_rounded,
                                      iconColor: colors.inProgressText,
                                    ),
                                  ],
                                  if (scheme.unverifiedRequirements.isNotEmpty) ...<Widget>[
                                    const SizedBox(height: AppSpacing.sm),
                                    _RequirementGroup(
                                      title: l10n.schemesUnverified,
                                      items: scheme.unverifiedRequirements,
                                      icon: Icons.help_outline_rounded,
                                      iconColor: colors.brandNavy,
                                    ),
                                  ],
                                  const SizedBox(height: AppSpacing.md),
                                  Row(
                                    children: <Widget>[
                                      Expanded(
                                        child: Column(
                                          crossAxisAlignment:
                                              CrossAxisAlignment.start,
                                          children: <Widget>[
                                            Text(
                                              l10n.schemesNextAction,
                                              style: Theme.of(context).textTheme
                                                  .labelMedium,
                                            ),
                                            Text(
                                              scheme.nextActionForLanguage(
                                                lang.code,
                                              ),
                                              style: Theme.of(context).textTheme
                                                  .bodyMedium,
                                            ),
                                          ],
                                        ),
                                      ),
                                    ],
                                  ),
                                  const SizedBox(height: AppSpacing.sm),
                                  OutlinedButton.icon(
                                    onPressed: () => _openOfficialSource(
                                      context,
                                      scheme.officialSourceUrl,
                                    ),
                                    icon: const Icon(
                                      Icons.open_in_new_rounded,
                                      size: 18,
                                    ),
                                    label: Text(
                                      '${l10n.schemesOfficialSource}: ${scheme.officialSourceName}',
                                    ),
                                  ),
                                ],
                              ),
                            ),
                          ),
                        );
                      }),
                    ],
                  )
                : ListView(
                    padding: AppSpacing.screenInsets,
                    children: <Widget>[
                      // Search Bar connected to PostgreSQL scheme_catalogue API
                      TextField(
                        controller: _searchController,
                        onChanged: _onSearchChanged,
                        decoration: InputDecoration(
                          hintText: lang.code == 'ta'
                              ? 'திட்டம் அல்லது மூலதனத் தேவை தேடுக...'
                              : 'Search scheme name, sector or agency...',
                          prefixIcon: const Icon(Icons.search_rounded),
                          suffixIcon: _searchController.text.isNotEmpty
                              ? IconButton(
                                  icon: const Icon(Icons.clear_rounded),
                                  onPressed: () {
                                    _searchController.clear();
                                    _onSearchChanged('');
                                  },
                                )
                              : null,
                        ),
                      ),
                      const SizedBox(height: AppSpacing.xs),

                      // Category Chips
                      SizedBox(
                        height: 42,
                        child: ListView.separated(
                          scrollDirection: Axis.horizontal,
                          itemCount: categories.length,
                          separatorBuilder: (_, _) => const SizedBox(width: 6),
                          itemBuilder: (context, index) {
                            final cat = categories[index];
                            final isSelected =
                                _selectedCategory == cat.code;
                            final label = lang.code == 'ta'
                                ? cat.labelTa
                                : cat.labelEn;
                            return ChoiceChip(
                              label: Text(label),
                              selected: isSelected,
                              selectedColor: colors.forestGreen,
                              backgroundColor: colors.whiteCard,
                              labelStyle: TextStyle(
                                color: isSelected
                                    ? colors.whiteCard
                                    : colors.brandNavy,
                                fontSize: 12,
                                fontWeight: isSelected
                                    ? FontWeight.w700
                                    : FontWeight.w500,
                              ),
                              onSelected: (_) =>
                                  _onCategorySelected(cat.code),
                            );
                          },
                        ),
                      ),
                      const SizedBox(height: AppSpacing.md),

                      if (catalogueState.isLoading)
                        const Padding(
                          padding: EdgeInsets.symmetric(vertical: 32),
                          child: Center(child: CircularProgressIndicator()),
                        )
                      else if (catalogueState.errorMessage != null)
                        NidharaCard(
                          child: Column(
                            children: <Widget>[
                              Text(
                                catalogueState.errorMessage!,
                                style: Theme.of(context).textTheme.bodyMedium,
                              ),
                              const SizedBox(height: 8),
                              OutlinedButton(
                                onPressed: () => ref
                                    .read(schemeCatalogueNotifierProvider.notifier)
                                    .fetchCatalogue(
                                      query: _searchController.text,
                                      category: _selectedCategory,
                                    ),
                                child: const Text('Retry'),
                              ),
                            ],
                          ),
                        )
                      else if (catalogueState.schemes.isEmpty)
                        EmptyState(
                          title: 'No Matching Schemes Found',
                          message:
                              'Try adjusting your search query or selecting "All Schemes".',
                          icon: Icons.search_off_rounded,
                        )
                      else ...<Widget>[
                        Text(
                          '${catalogueState.schemes.length} Scheme(s) in Official PostgreSQL Catalogue',
                          style: Theme.of(context).textTheme.labelMedium
                              ?.copyWith(color: colors.secondaryText),
                        ),
                        const SizedBox(height: AppSpacing.sm),
                        ...catalogueState.schemes.asMap().entries.map((entry) {
                          final index = entry.key;
                          final item = entry.value;
                          return StaggeredSlideIn(
                            key: ValueKey<String>('cat-${item.schemeCode}'),
                            index: index,
                            child: Padding(
                              padding: const EdgeInsets.only(
                                bottom: AppSpacing.md,
                              ),
                              child: NidharaCard(
                                child: Column(
                                  crossAxisAlignment: CrossAxisAlignment.start,
                                  children: <Widget>[
                                    Row(
                                      children: <Widget>[
                                        StatusChip(
                                          label: item.schemeType.isEmpty
                                              ? 'GOVT SCHEME'
                                              : item.schemeType,
                                          tone: StatusTone.info,
                                        ),
                                        const SizedBox(width: 6),
                                        Expanded(
                                          child: Text(
                                            '${item.governmentLevel} • ${item.implementingAgency}',
                                            style: Theme.of(context).textTheme
                                                .bodySmall,
                                            overflow: TextOverflow.ellipsis,
                                          ),
                                        ),
                                      ],
                                    ),
                                    const SizedBox(height: AppSpacing.sm),
                                    Text(
                                      item.schemeName,
                                      style: Theme.of(context).textTheme
                                          .titleLarge?.copyWith(
                                            color: colors.brandNavy,
                                          ),
                                    ),
                                    if (item.whoApplies.isNotEmpty) ...<Widget>[
                                      const SizedBox(height: 6),
                                      Text(
                                        'Eligible: ${item.whoApplies}',
                                        style: Theme.of(context).textTheme
                                            .bodyMedium,
                                      ),
                                    ],
                                    if (item.creditFacilityMaxRaw != null ||
                                        item.subsidyRateRaw != null) ...<Widget>[
                                      const SizedBox(height: AppSpacing.sm),
                                      Container(
                                        width: double.infinity,
                                        padding: const EdgeInsets.all(10),
                                        decoration: BoxDecoration(
                                          color: colors.subtleMintSurface,
                                          borderRadius: BorderRadius.circular(
                                            10,
                                          ),
                                        ),
                                        child: Text(
                                          'Facility Limit: ${item.creditFacilityMaxRaw ?? "N/A"} '
                                          '${item.subsidyRateRaw != null ? "• Subsidy: ${item.subsidyRateRaw}" : ""}',
                                          style: Theme.of(context).textTheme
                                              .bodySmall?.copyWith(
                                                fontWeight: FontWeight.w700,
                                              ),
                                        ),
                                      ),
                                    ],
                                    if (item.eligibilityRules.isNotEmpty) ...<Widget>[
                                      const SizedBox(height: AppSpacing.sm),
                                      _RequirementGroup(
                                        title: 'Eligibility Requirements',
                                        items: item.eligibilityRules,
                                        icon: Icons.check_circle_outline_rounded,
                                        iconColor: colors.forestGreen,
                                      ),
                                    ],
                                    if (item.officialSourceUrl != null &&
                                        item.officialSourceUrl!.isNotEmpty) ...<Widget>[
                                      const SizedBox(height: AppSpacing.md),
                                      OutlinedButton.icon(
                                        onPressed: () => _openOfficialSource(
                                          context,
                                          item.officialSourceUrl,
                                        ),
                                        icon: const Icon(
                                          Icons.open_in_new_rounded,
                                          size: 18,
                                        ),
                                        label: const Text(
                                          'Official Portal & Guidelines',
                                        ),
                                      ),
                                    ],
                                  ],
                                ),
                              ),
                            ),
                          );
                        }),
                      ],
                    ],
                  ),
          ),
        ],
      ),
    );
  }
}

class _RequirementGroup extends StatelessWidget {
  const _RequirementGroup({
    required this.title,
    required this.items,
    required this.icon,
    required this.iconColor,
  });

  final String title;
  final List<String> items;
  final IconData icon;
  final Color iconColor;

  @override
  Widget build(BuildContext context) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: <Widget>[
        Text(
          title,
          style: Theme.of(context).textTheme.labelMedium?.copyWith(
            fontWeight: FontWeight.w700,
          ),
        ),
        const SizedBox(height: 4),
        ...items.map(
          (item) => Padding(
            padding: const EdgeInsets.only(bottom: 4),
            child: Row(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: <Widget>[
                Padding(
                  padding: const EdgeInsets.only(top: 2),
                  child: Icon(icon, size: 16, color: iconColor),
                ),
                const SizedBox(width: 8),
                Expanded(
                  child: Text(
                    item,
                    style: Theme.of(context).textTheme.bodySmall?.copyWith(
                      color: Theme.of(context).colorScheme.onSurface,
                    ),
                  ),
                ),
              ],
            ),
          ),
        ),
      ],
    );
  }
}
