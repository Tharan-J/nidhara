import 'dart:ui';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../../app/router/app_routes.dart';
import '../../../app/theme/app_motion.dart';
import '../../../app/theme/app_radius.dart';
import '../../../app/theme/app_spacing.dart';
import '../../../app/theme/theme_extensions.dart';
import '../../../core/config/app_config.dart';
import '../../../core/config/app_mode.dart';
import '../../../core/localization/supported_language.dart';
import '../../../l10n/app_localizations.dart';
import '../../../shared/providers/core_providers.dart';
import '../../../shared/widgets/nidhara_scaffold.dart';

/// Screen 03 — Authoritative Onboarding Flow matching design/onboarding flow/code.html.
///
/// Features rounded name bar (no person icon), thin rounded top progress bar,
/// no speaker icons, compact language tiles with tight native-to-English spacing,
/// and borderless centered symbol tiles for Gender selection.
class OnboardingScreen extends ConsumerStatefulWidget {
  const OnboardingScreen({super.key});

  @override
  ConsumerState<OnboardingScreen> createState() => _OnboardingScreenState();
}

class _OnboardingScreenState extends ConsumerState<OnboardingScreen> {
  int _currentStep = 1;
  final TextEditingController _nameController = TextEditingController();
  SupportedLanguage _selectedLanguage = SupportedLanguage.english;
  String _selectedGender = 'Female';
  bool _isSubmitting = false;

  final List<({String key, String labelEn, String labelTa, IconData icon})>
  _genderOptions = <({
    String key,
    String labelEn,
    String labelTa,
    IconData icon,
  })>[
    (
      key: 'Male',
      labelEn: 'Male',
      labelTa: 'ஆண்',
      icon: Icons.man_rounded,
    ),
    (
      key: 'Female',
      labelEn: 'Female',
      labelTa: 'பெண்',
      icon: Icons.woman_rounded,
    ),
  ];

  @override
  void dispose() {
    _nameController.dispose();
    super.dispose();
  }

  void _nextStep() {
    if (_currentStep == 1) {
      final name = _nameController.text.trim();
      if (name.isEmpty) {
        ScaffoldMessenger.of(context).showSnackBar(
          const SnackBar(content: Text('Please enter your name to continue.')),
        );
        return;
      }
      setState(() => _currentStep = 2);
    } else if (_currentStep == 2) {
      setState(() => _currentStep = 3);
    }
  }

  Future<void> _finishAndLaunchVoiceAssistant(AppMode mode) async {
    final isPresetMock = mode.isMock;
    final rawName = _nameController.text.trim();
    final name = rawName.isNotEmpty
        ? rawName
        : (isPresetMock ? 'Lakshmi Devi' : '');
    if (name.isEmpty) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('Please enter your name to continue.')),
      );
      return;
    }

    setState(() => _isSubmitting = true);

    try {
      final effectiveMode = mode;
      await ref.read(appModeProvider.notifier).setMode(effectiveMode);

      final prefs = ref.read(preferencesStorageProvider);
      await prefs.setUserName(name);
      await prefs.setGender(_selectedGender);
      await prefs.setLanguageCode(_selectedLanguage.code);

      ref.read(languageProvider.notifier).selectLanguage(_selectedLanguage);
      await ref
          .read(appSessionProvider.notifier)
          .completeOnboarding(name: name, gender: _selectedGender);
      await ref.read(appSessionProvider.notifier).completeSignIn(name);

      if (!mounted) return;

      if (effectiveMode.isLive) {
        // Ensure active FastAPI business & collection session in Live Mode only
        await ref.read(workflowSessionProvider.notifier).ensureSession(
              ownerName: name,
              ownerGender: _selectedGender,
              preferredLanguage: _selectedLanguage.code,
            );
      }

      if (!mounted) return;
      context.go(AppRoutes.voiceAssistant);
    } catch (e) {
      if (!mounted) return;
      setState(() => _isSubmitting = false);
      ScaffoldMessenger.of(
        context,
      ).showSnackBar(SnackBar(content: Text('Setup failed: $e')));
    }
  }

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context);
    final colors = context.nidharaColors;

    return NidharaScaffold(
      body: Stack(
        children: <Widget>[
          // Ambient Gradient Floating Orbs
          Positioned(
            top: -64,
            left: -64,
            child: Container(
              width: 288,
              height: 288,
              decoration: BoxDecoration(
                shape: BoxShape.circle,
                color: colors.mintSurface.withValues(alpha: 0.9),
              ),
            ),
          ),
          Positioned(
            top: MediaQuery.of(context).size.height * 0.33,
            right: -80,
            child: Container(
              width: 256,
              height: 256,
              decoration: const BoxDecoration(
                shape: BoxShape.circle,
                color: Color(0x33FFB869),
              ),
            ),
          ),
          Positioned(
            bottom: -64,
            left: MediaQuery.of(context).size.width * 0.25,
            child: Container(
              width: 288,
              height: 288,
              decoration: BoxDecoration(
                shape: BoxShape.circle,
                color: colors.subtleMintSurface.withValues(alpha: 0.8),
              ),
            ),
          ),

          // Main Screen Layout
          SafeArea(
            child: Column(
              children: <Widget>[
                // Header Bar & Thin Rounded Progress Bar
                Padding(
                  padding: const EdgeInsets.fromLTRB(16, 8, 16, 12),
                  child: Column(
                    children: <Widget>[
                      Row(
                        mainAxisAlignment: MainAxisAlignment.spaceBetween,
                        children: <Widget>[
                          // Back Button (Hidden on Step 1)
                          Opacity(
                            opacity: _currentStep > 1 ? 1.0 : 0.0,
                            child: Material(
                              color: Colors.white.withValues(alpha: 0.7),
                              shape: const CircleBorder(),
                              child: InkWell(
                                customBorder: const CircleBorder(),
                                onTap: _currentStep > 1
                                    ? () => setState(
                                          () => _currentStep = _currentStep - 1,
                                        )
                                    : null,
                                child: Container(
                                  width: 40,
                                  height: 40,
                                  decoration: BoxDecoration(
                                    shape: BoxShape.circle,
                                    border: Border.all(color: colors.cardBorder),
                                  ),
                                  child: Icon(
                                    Icons.arrow_back_rounded,
                                    size: 20,
                                    color: colors.forestGreen,
                                  ),
                                ),
                              ),
                            ),
                          ),

                          // Nidhara Brand Logo
                          Row(
                            children: <Widget>[
                              Container(
                                width: 36,
                                height: 36,
                                decoration: BoxDecoration(
                                  color: colors.mintSurface,
                                  borderRadius: BorderRadius.circular(12),
                                ),
                                child: Icon(
                                  Icons.eco_rounded,
                                  color: colors.forestGreen,
                                  size: 22,
                                ),
                              ),
                              const SizedBox(width: 8),
                              Text(
                                l10n.appName,
                                style: Theme.of(context)
                                    .textTheme
                                    .headlineMedium
                                    ?.copyWith(
                                      color: colors.forestGreen,
                                      fontWeight: FontWeight.w800,
                                    ),
                              ),
                            ],
                          ),

                          // Step Counter Pill
                          Container(
                            padding: const EdgeInsets.symmetric(
                              horizontal: 12,
                              vertical: 4,
                            ),
                            decoration: BoxDecoration(
                              color: Colors.white.withValues(alpha: 0.7),
                              borderRadius: AppRadius.pillRadius,
                              border: Border.all(color: colors.cardBorder),
                            ),
                            child: Text(
                              '$_currentStep / 3',
                              style: Theme.of(context)
                                  .textTheme
                                  .labelSmall
                                  ?.copyWith(
                                    color: colors.forestGreen,
                                    fontWeight: FontWeight.w700,
                                  ),
                            ),
                          ),
                        ],
                      ),
                      const SizedBox(height: 12),

                      // Thin Animated Step Progress Bar with Rounded Ends
                      ClipRRect(
                        borderRadius: BorderRadius.circular(9999),
                        child: LinearProgressIndicator(
                          value: _currentStep / 3.0,
                          minHeight: 4,
                          backgroundColor: colors.cardBorder.withValues(alpha: 0.6),
                          valueColor:
                              AlwaysStoppedAnimation<Color>(colors.forestGreen),
                        ),
                      ),
                    ],
                  ),
                ),

                // Main Step Panels & Compact Button Vertically Centered Together
                Expanded(
                  child: Center(
                    child: SingleChildScrollView(
                      padding: AppSpacing.screenInsets,
                      child: Column(
                        mainAxisAlignment: MainAxisAlignment.center,
                        children: <Widget>[
                          AnimatedSwitcher(
                            duration: AppMotion.resolveDuration(
                              context,
                              AppMotion.screenTransition,
                            ),
                            child: switch (_currentStep) {
                              1 => _buildStep1Name(context, colors),
                              2 => _buildStep2Language(context, colors),
                              _ => _buildStep3Gender(context, colors),
                            },
                          ),
                          const SizedBox(height: AppSpacing.xl),

                          // Compact Centered CTA Button (Not Full Screen Width)
                          Center(
                            child: ElevatedButton(
                              style: ElevatedButton.styleFrom(
                                backgroundColor: colors.forestGreen,
                                foregroundColor: Colors.white,
                                elevation: 2,
                                padding: const EdgeInsets.symmetric(
                                  horizontal: 40,
                                  vertical: 14,
                                ),
                                shape: RoundedRectangleBorder(
                                  borderRadius: BorderRadius.circular(9999),
                                ),
                              ),
                              onPressed: _isSubmitting
                                  ? null
                                  : (_currentStep < 3
                                      ? _nextStep
                                      : () => _finishAndLaunchVoiceAssistant(
                                            AppMode.live,
                                          )),
                              child: Row(
                                mainAxisSize: MainAxisSize.min,
                                children: <Widget>[
                                  Text(
                                    _currentStep < 3
                                        ? l10n.continueAction
                                        : (_isSubmitting
                                            ? 'Starting...'
                                            : 'Get Started'),
                                    style: const TextStyle(
                                      fontSize: 16,
                                      fontWeight: FontWeight.w700,
                                    ),
                                  ),
                                  const SizedBox(width: 8),
                                  const Icon(
                                    Icons.arrow_forward_rounded,
                                    size: 20,
                                  ),
                                ],
                              ),
                            ),
                          ),
                          if (_currentStep == 3) ...<Widget>[
                            const SizedBox(height: 12),
                            Center(
                              child: OutlinedButton(
                                style: OutlinedButton.styleFrom(
                                  foregroundColor: colors.forestGreen,
                                  side: BorderSide(color: colors.forestGreen),
                                  padding: const EdgeInsets.symmetric(
                                    horizontal: 32,
                                    vertical: 14,
                                  ),
                                  shape: RoundedRectangleBorder(
                                    borderRadius: BorderRadius.circular(9999),
                                  ),
                                ),
                                onPressed: _isSubmitting
                                    ? null
                                    : () => _finishAndLaunchVoiceAssistant(
                                          AppMode.mock,
                                        ),
                                child: const Text(
                                  'Proceed with mock data',
                                  style: TextStyle(
                                    fontSize: 15,
                                    fontWeight: FontWeight.w600,
                                  ),
                                ),
                              ),
                            ),
                          ],
                        ],
                      ),
                    ),
                  ),
                ),

                // Trust Footer
                Padding(
                  padding: const EdgeInsets.only(bottom: 12),
                  child: Row(
                    mainAxisAlignment: MainAxisAlignment.center,
                    children: <Widget>[
                      Icon(
                        Icons.verified_user_rounded,
                        size: 16,
                        color: colors.forestGreen,
                      ),
                      const SizedBox(width: 6),
                      Text(
                        'Your information is safe & private',
                        style: Theme.of(context).textTheme.bodySmall?.copyWith(
                              color: colors.secondaryText,
                            ),
                      ),
                    ],
                  ),
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }

  Widget _buildStep1Name(BuildContext context, dynamic colors) {
    return Padding(
      padding: const EdgeInsets.symmetric(horizontal: 16),
      child: Column(
        key: const ValueKey<int>(1),
        mainAxisAlignment: MainAxisAlignment.center,
        crossAxisAlignment: CrossAxisAlignment.start,
        children: <Widget>[
          Text(
            'What is your name?',
            style: Theme.of(context).textTheme.headlineMedium?.copyWith(
                  color: colors.primaryText,
                  fontWeight: FontWeight.w800,
                ),
          ),
          const SizedBox(height: 4),
          Text(
            'Tell us what we should call you.',
            style: Theme.of(context).textTheme.bodyMedium?.copyWith(
                  color: colors.secondaryText,
                ),
          ),
          const SizedBox(height: AppSpacing.xl),

          // Rounded Pill Name Input (No Person Symbol Icon)
          Text(
            'Your Name',
            style: Theme.of(context).textTheme.titleLarge?.copyWith(
                  color: colors.primaryText,
                ),
          ),
          const SizedBox(height: AppSpacing.xs),
          ClipRRect(
            borderRadius: BorderRadius.circular(9999),
            child: BackdropFilter(
              filter: ImageFilter.blur(sigmaX: 8, sigmaY: 8),
              child: TextField(
                controller: _nameController,
                textCapitalization: TextCapitalization.words,
                onSubmitted: (_) => _nextStep(),
                decoration: InputDecoration(
                  filled: true,
                  fillColor: Colors.white.withValues(alpha: 0.8),
                  contentPadding: const EdgeInsets.symmetric(
                    horizontal: 24,
                    vertical: 16,
                  ),
                  border: OutlineInputBorder(
                    borderRadius: BorderRadius.circular(9999),
                    borderSide: BorderSide(color: colors.cardBorder),
                  ),
                  enabledBorder: OutlineInputBorder(
                    borderRadius: BorderRadius.circular(9999),
                    borderSide: BorderSide(color: colors.cardBorder),
                  ),
                  focusedBorder: OutlineInputBorder(
                    borderRadius: BorderRadius.circular(9999),
                    borderSide: BorderSide(color: colors.forestGreen, width: 2),
                  ),
                ),
              ),
            ),
          ),
        ],
      ),
    );
  }

  Widget _buildStep2Language(BuildContext context, dynamic colors) {
    final languageList = <SupportedLanguage>[
      SupportedLanguage.tamil,
      SupportedLanguage.english,
      SupportedLanguage.hindi,
      SupportedLanguage.telugu,
      SupportedLanguage.kannada,
      SupportedLanguage.malayalam,
    ];

    return Column(
      key: const ValueKey<int>(2),
      mainAxisAlignment: MainAxisAlignment.center,
      crossAxisAlignment: CrossAxisAlignment.start,
      children: <Widget>[
        Text(
          'Preferred Language',
          style: Theme.of(context).textTheme.headlineMedium?.copyWith(
                color: colors.primaryText,
                fontWeight: FontWeight.w800,
              ),
        ),
        const SizedBox(height: 4),
        Text(
          'Select the language you are most comfortable speaking.',
          style: Theme.of(context).textTheme.bodyMedium?.copyWith(
                color: colors.secondaryText,
              ),
        ),
        const SizedBox(height: AppSpacing.lg),

        // Selectable 2-Column Compact Language Cards Grid with Tight Spacing
        GridView.builder(
          shrinkWrap: true,
          physics: const NeverScrollableScrollPhysics(),
          gridDelegate: const SliverGridDelegateWithFixedCrossAxisCount(
            crossAxisCount: 2,
            crossAxisSpacing: 10,
            mainAxisSpacing: 10,
            childAspectRatio: 2.2,
          ),
          itemCount: languageList.length,
          itemBuilder: (context, index) {
            final lang = languageList[index];
            final isSelected = lang == _selectedLanguage;

            return ClipRRect(
              borderRadius: BorderRadius.circular(16),
              child: BackdropFilter(
                filter: ImageFilter.blur(sigmaX: 8, sigmaY: 8),
                child: Material(
                  color: isSelected
                      ? colors.mintSurface.withValues(alpha: 0.85)
                      : Colors.white.withValues(alpha: 0.75),
                  shape: RoundedRectangleBorder(
                    borderRadius: BorderRadius.circular(16),
                    side: BorderSide(
                      color: isSelected ? colors.forestGreen : colors.cardBorder,
                      width: isSelected ? 1.8 : 1,
                    ),
                  ),
                  child: InkWell(
                    borderRadius: BorderRadius.circular(16),
                    onTap: () {
                      setState(() => _selectedLanguage = lang);
                    },
                    child: Padding(
                      padding: const EdgeInsets.symmetric(
                        horizontal: 12,
                        vertical: 8,
                      ),
                      child: Row(
                        children: <Widget>[
                          Expanded(
                            child: Column(
                              crossAxisAlignment: CrossAxisAlignment.start,
                              mainAxisAlignment: MainAxisAlignment.center,
                              children: <Widget>[
                                Text(
                                  lang.nativeName,
                                  style: Theme.of(context)
                                      .textTheme
                                      .titleMedium
                                      ?.copyWith(
                                        fontWeight: FontWeight.w700,
                                        color: colors.primaryText,
                                        height: 1.1,
                                      ),
                                ),
                                const SizedBox(height: 2),
                                Text(
                                  lang.englishName,
                                  style: Theme.of(context)
                                      .textTheme
                                      .bodySmall
                                      ?.copyWith(
                                        color: colors.secondaryText,
                                        height: 1.1,
                                        fontSize: 12,
                                      ),
                                ),
                              ],
                            ),
                          ),
                          Icon(
                            isSelected
                                ? Icons.check_circle_rounded
                                : Icons.check_circle_outline_rounded,
                            size: 18,
                            color: isSelected
                                ? colors.forestGreen
                                : colors.cardBorder,
                          ),
                        ],
                      ),
                    ),
                  ),
                ),
              ),
            );
          },
        ),
      ],
    );
  }

  Widget _buildStep3Gender(BuildContext context, dynamic colors) {
    return Column(
      key: const ValueKey<int>(3),
      mainAxisAlignment: MainAxisAlignment.center,
      crossAxisAlignment: CrossAxisAlignment.start,
      children: <Widget>[
        Text(
          'Select Gender',
          style: Theme.of(context).textTheme.headlineMedium?.copyWith(
                color: colors.primaryText,
                fontWeight: FontWeight.w800,
              ),
        ),
        const SizedBox(height: 4),
        Text(
          'This helps us find the right government schemes for you.',
          style: Theme.of(context).textTheme.bodyMedium?.copyWith(
                color: colors.secondaryText,
              ),
        ),
        const SizedBox(height: AppSpacing.xl),

        // Centered Male & Female Symbol Icons Only (No Square Border Box)
        Row(
          mainAxisAlignment: MainAxisAlignment.center,
          children: _genderOptions.map((opt) {
            final isSelected = _selectedGender == opt.key;
            return InkWell(
              borderRadius: BorderRadius.circular(40),
              onTap: () {
                setState(() => _selectedGender = opt.key);
              },
              child: Padding(
                padding: const EdgeInsets.symmetric(horizontal: 24, vertical: 12),
                child: Column(
                  mainAxisSize: MainAxisSize.min,
                  children: <Widget>[
                    Stack(
                      alignment: Alignment.topRight,
                      children: <Widget>[
                        Container(
                          width: 80,
                          height: 80,
                          decoration: BoxDecoration(
                            shape: BoxShape.circle,
                            color: isSelected
                                ? (opt.key == 'Male'
                                    ? colors.forestGreen
                                    : colors.forestGreen)
                                : (opt.key == 'Male'
                                    ? colors.mintSurface
                                    : const Color(0x80FFDCBB)),
                          ),
                          child: Icon(
                            opt.icon,
                            size: 42,
                            color: isSelected
                                ? Colors.white
                                : colors.forestGreen,
                          ),
                        ),
                        if (isSelected)
                          Container(
                            padding: const EdgeInsets.all(2),
                            decoration: const BoxDecoration(
                              shape: BoxShape.circle,
                              color: Colors.white,
                            ),
                            child: Icon(
                              Icons.check_circle_rounded,
                              size: 22,
                              color: colors.forestGreen,
                            ),
                          ),
                      ],
                    ),
                    const SizedBox(height: 10),
                    Text(
                      opt.labelEn,
                      style: Theme.of(context).textTheme.titleMedium?.copyWith(
                            fontWeight:
                                isSelected ? FontWeight.w800 : FontWeight.w600,
                            color: isSelected
                                ? colors.forestGreen
                                : colors.primaryText,
                          ),
                    ),
                  ],
                ),
              ),
            );
          }).toList(),
        ),
      ],
    );
  }
}
