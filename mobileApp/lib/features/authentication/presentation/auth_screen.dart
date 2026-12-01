import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../../app/router/app_routes.dart';
import '../../../app/theme/app_spacing.dart';
import '../../../app/theme/theme_extensions.dart';
import '../../../l10n/app_localizations.dart';
import '../../../shared/providers/core_providers.dart';
import '../../../shared/widgets/nidhara_common_widgets.dart';
import '../../../shared/widgets/nidhara_scaffold.dart';
import '../../../shared/widgets/status_badges.dart';

/// Screen 04 — Mobile & OTP Authentication (clearly labelled Demo Session when offline).
class AuthScreen extends ConsumerStatefulWidget {
  const AuthScreen({super.key});

  @override
  ConsumerState<AuthScreen> createState() => _AuthScreenState();
}

class _AuthScreenState extends ConsumerState<AuthScreen> {
  final TextEditingController _phoneController = TextEditingController();
  final TextEditingController _otpController = TextEditingController();

  bool _otpSent = false;
  bool _isSubmitting = false;
  String? _errorText;

  @override
  void dispose() {
    _phoneController.dispose();
    _otpController.dispose();
    super.dispose();
  }

  void _sendOtp() {
    final l10n = AppLocalizations.of(context);
    final digits = _phoneController.text.replaceAll(RegExp(r'\D'), '');
    if (digits.length != 10) {
      setState(() => _errorText = l10n.invalidMobileError);
      return;
    }
    setState(() {
      _otpSent = true;
      _errorText = null;
    });
  }

  Future<void> _verifyOtp() async {
    final l10n = AppLocalizations.of(context);
    final otp = _otpController.text.trim();
    if (otp.length != 6 || otp != '123456') {
      setState(() => _errorText = l10n.invalidOtpError);
      return;
    }

    setState(() {
      _isSubmitting = true;
      _errorText = null;
    });

    final digits = _phoneController.text.replaceAll(RegExp(r'\D'), '');
    await ref.read(appSessionProvider.notifier).completeDemoSignIn(digits);
    if (!mounted) return;
    context.go(AppRoutes.consent);
  }

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context);
    final colors = context.nidharaColors;

    return NidharaScaffold(
      appBar: NidharaAppBar(title: l10n.authTitle, showLogo: true),
      body: SingleChildScrollView(
        padding: AppSpacing.screenInsets,
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: <Widget>[
            DemoModePill(label: l10n.demoModeBadge),
            const SizedBox(height: AppSpacing.md),
            NidharaCard(
              backgroundColor: colors.inProgressBackground,
              borderColor: colors.sunriseOrange.withValues(alpha: 0.4),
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
                      l10n.authDemoNotice,
                      style: Theme.of(context).textTheme.bodySmall?.copyWith(
                        color: colors.inProgressText,
                        fontWeight: FontWeight.w600,
                      ),
                    ),
                  ),
                ],
              ),
            ),
            const SizedBox(height: AppSpacing.lg),
            Text(
              l10n.authSubtitle,
              style: Theme.of(context).textTheme.bodyLarge,
            ),
            const SizedBox(height: AppSpacing.md),
            TextField(
              controller: _phoneController,
              keyboardType: TextInputType.phone,
              maxLength: 10,
              decoration: InputDecoration(
                labelText: l10n.mobileNumberLabel,
                hintText: l10n.mobileNumberHint,
                prefixText: '+91  ',
                prefixIcon: const Icon(Icons.phone_android_rounded),
              ),
            ),
            if (_otpSent) ...<Widget>[
              const SizedBox(height: AppSpacing.sm),
              TextField(
                controller: _otpController,
                keyboardType: TextInputType.number,
                maxLength: 6,
                decoration: InputDecoration(
                  labelText: l10n.enterOtp,
                  hintText: '123456',
                  prefixIcon: const Icon(Icons.lock_outline_rounded),
                ),
              ),
            ],
            if (_errorText != null) ...<Widget>[
              const SizedBox(height: AppSpacing.xs),
              Text(
                _errorText!,
                style: Theme.of(context).textTheme.bodySmall?.copyWith(
                  color: colors.destructiveRed,
                  fontWeight: FontWeight.w600,
                ),
              ),
            ],
            const SizedBox(height: AppSpacing.lg),
            NidharaPrimaryButton(
              label: _otpSent ? l10n.verifyOtp : l10n.sendOtp,
              isLoading: _isSubmitting,
              onPressed: _otpSent ? _verifyOtp : _sendOtp,
            ),
            if (_otpSent) ...<Widget>[
              const SizedBox(height: AppSpacing.sm),
              Center(
                child: TextButton(
                  onPressed: () {
                    ScaffoldMessenger.of(context).showSnackBar(
                      const SnackBar(
                        content: Text('Demo OTP 123456 re-displayed.'),
                      ),
                    );
                  },
                  child: Text(l10n.resendOtp),
                ),
              ),
            ],
          ],
        ),
      ),
    );
  }
}
