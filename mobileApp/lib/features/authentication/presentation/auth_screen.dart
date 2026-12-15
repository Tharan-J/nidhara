import 'dart:async';

import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../../app/router/app_routes.dart';
import '../../../app/theme/app_motion.dart';
import '../../../app/theme/app_radius.dart';
import '../../../app/theme/app_spacing.dart';
import '../../../app/theme/theme_extensions.dart';
import '../../../l10n/app_localizations.dart';
import '../../../shared/providers/core_providers.dart';
import '../../../shared/widgets/nidhara_common_widgets.dart';
import '../../../shared/widgets/nidhara_logo_mark.dart';
import '../../../shared/widgets/nidhara_scaffold.dart';
import 'widgets/nidhara_numeric_keypad.dart';

/// Screen 04 — Mobile & OTP Authentication with custom NIDHARA numeric keypad
/// and native keyboard fallback (never showing both simultaneously).
class AuthScreen extends ConsumerStatefulWidget {
  const AuthScreen({super.key});

  @override
  ConsumerState<AuthScreen> createState() => _AuthScreenState();
}

class _AuthScreenState extends ConsumerState<AuthScreen> {
  final TextEditingController _phoneController = TextEditingController();
  final TextEditingController _otpController = TextEditingController();
  final FocusNode _phoneFocusNode = FocusNode();
  final FocusNode _otpFocusNode = FocusNode();

  bool _otpSent = false;
  bool _isSendingOtp = false;
  bool _isSubmitting = false;
  bool _useNativeKeyboard = false;
  int _resendSeconds = 0;
  Timer? _resendTimer;
  String? _lastAutoSentMobile;
  String? _errorText;

  @override
  void dispose() {
    _resendTimer?.cancel();
    _phoneController.dispose();
    _otpController.dispose();
    _phoneFocusNode.dispose();
    _otpFocusNode.dispose();
    super.dispose();
  }

  void _startResendCooldown() {
    _resendTimer?.cancel();
    setState(() => _resendSeconds = 30);
    _resendTimer = Timer.periodic(const Duration(seconds: 1), (timer) {
      if (!mounted) {
        timer.cancel();
        return;
      }
      if (_resendSeconds <= 1) {
        timer.cancel();
        setState(() => _resendSeconds = 0);
      } else {
        setState(() => _resendSeconds--);
      }
    });
  }

  void _onKeypadDigit(String digit) {
    if (_otpSent) {
      if (_otpController.text.length >= 6) return;
      final next = '${_otpController.text}$digit';
      _otpController.text = next;
      setState(() => _errorText = null);
      if (next.length == 6) {
        _verifyOtp();
      }
      return;
    }

    if (_phoneController.text.length >= 10) return;
    final next = '${_phoneController.text}$digit';
    _phoneController.text = next;
    setState(() => _errorText = null);
    _onMobileChanged(next);
  }

  void _onKeypadBackspace() {
    if (_otpSent) {
      final text = _otpController.text;
      if (text.isEmpty) return;
      _otpController.text = text.substring(0, text.length - 1);
      setState(() => _errorText = null);
      return;
    }

    final text = _phoneController.text;
    if (text.isEmpty) return;
    _phoneController.text = text.substring(0, text.length - 1);
    _lastAutoSentMobile = null;
    setState(() => _errorText = null);
  }

  void _toggleKeyboardMode() {
    setState(() => _useNativeKeyboard = !_useNativeKeyboard);
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (!mounted) return;
      if (_useNativeKeyboard) {
        if (_otpSent) {
          _otpFocusNode.requestFocus();
        } else {
          _phoneFocusNode.requestFocus();
        }
      } else {
        FocusScope.of(context).unfocus();
      }
    });
  }

  void _onMobileChanged(String value) {
    final digits = value.replaceAll(RegExp(r'\D'), '');
    if (digits.length == 10 &&
        !_otpSent &&
        !_isSendingOtp &&
        _lastAutoSentMobile != digits) {
      _lastAutoSentMobile = digits;
      _sendOtp();
    }
  }

  Future<void> _sendOtp() async {
    final l10n = AppLocalizations.of(context);
    final digits = _phoneController.text.replaceAll(RegExp(r'\D'), '');
    if (digits.length != 10) {
      setState(() => _errorText = l10n.invalidMobileError);
      return;
    }
    if (_isSendingOtp) return;

    setState(() {
      _isSendingOtp = true;
      _errorText = null;
    });

    await Future<void>.delayed(const Duration(milliseconds: 280));
    if (!mounted) return;

    setState(() {
      _isSendingOtp = false;
      _otpSent = true;
    });
    _startResendCooldown();

    if (_useNativeKeyboard) {
      WidgetsBinding.instance.addPostFrameCallback((_) {
        if (mounted) _otpFocusNode.requestFocus();
      });
    }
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
    await ref.read(appSessionProvider.notifier).completeSignIn(digits);
    if (!mounted) return;
    context.go(AppRoutes.consent);
  }

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context);
    final colors = context.nidharaColors;
    final phoneDigits = _phoneController.text.replaceAll(RegExp(r'\D'), '');
    final otpDigits = _otpController.text.trim();

    return NidharaScaffold(
      body: Column(
        children: <Widget>[
          Expanded(
            child: SingleChildScrollView(
              padding: AppSpacing.screenInsets,
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: <Widget>[
                  Row(
                    children: <Widget>[
                      const NidharaLogoMark(size: 46),
                      const SizedBox(width: AppSpacing.sm),
                      Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: <Widget>[
                          Text(
                            l10n.appName,
                            style: Theme.of(context).textTheme.titleLarge
                                ?.copyWith(color: colors.brandNavy),
                          ),
                        ],
                      ),
                    ],
                  ),
                  const SizedBox(height: AppSpacing.md),
                  AnimatedSwitcher(
                    duration: AppMotion.resolveDuration(
                      context,
                      AppMotion.screenTransition,
                    ),
                    transitionBuilder: (child, animation) {
                      return FadeTransition(
                        opacity: animation,
                        child: SlideTransition(
                          position: Tween<Offset>(
                            begin: const Offset(0.08, 0),
                            end: Offset.zero,
                          ).animate(animation),
                          child: child,
                        ),
                      );
                    },
                    child: _otpSent
                        ? _buildOtpSection(
                            context,
                            l10n,
                            colors,
                            phoneDigits,
                            otpDigits,
                          )
                        : _buildMobileSection(
                            context,
                            l10n,
                            colors,
                            phoneDigits,
                          ),
                  ),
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
                  const SizedBox(height: AppSpacing.md),
                  NidharaPrimaryButton(
                    label: _otpSent ? l10n.verifyOtp : l10n.sendOtp,
                    isLoading: _isSendingOtp || _isSubmitting,
                    onPressed: _otpSent ? _verifyOtp : _sendOtp,
                  ),
                ],
              ),
            ),
          ),
          if (!_useNativeKeyboard)
            Padding(
              padding: const EdgeInsets.fromLTRB(12, 0, 12, 10),
              child: NidharaNumericKeypad(
                enabled: !_isSendingOtp && !_isSubmitting,
                onDigit: _onKeypadDigit,
                onBackspace: _onKeypadBackspace,
                onToggleNativeKeyboard: _toggleKeyboardMode,
              ),
            ),
        ],
      ),
    );
  }

  Widget _buildMobileSection(
    BuildContext context,
    AppLocalizations l10n,
    NidharaColors colors,
    String phoneDigits,
  ) {
    return Column(
      key: const ValueKey<String>('mobile-step'),
      crossAxisAlignment: CrossAxisAlignment.start,
      children: <Widget>[
        Text(l10n.authTitle, style: Theme.of(context).textTheme.headlineMedium),
        const SizedBox(height: 4),
        Text(
          l10n.authSubtitle,
          style: Theme.of(context).textTheme.bodyMedium
              ?.copyWith(color: colors.secondaryText),
        ),
        const SizedBox(height: AppSpacing.md),
        if (_useNativeKeyboard)
          TextField(
            controller: _phoneController,
            focusNode: _phoneFocusNode,
            keyboardType: TextInputType.phone,
            autofillHints: const <String>[AutofillHints.telephoneNumber],
            inputFormatters: <TextInputFormatter>[
              FilteringTextInputFormatter.digitsOnly,
              LengthLimitingTextInputFormatter(10),
            ],
            onChanged: (v) {
              setState(() => _errorText = null);
              _onMobileChanged(v);
            },
            decoration: InputDecoration(
              labelText: l10n.mobileNumberLabel,
              hintText: l10n.mobileNumberHint,
              prefixText: '+91  ',
              suffixIcon: IconButton(
                tooltip: 'Use custom keypad',
                icon: const Icon(Icons.dialpad_rounded),
                onPressed: _toggleKeyboardMode,
              ),
            ),
          )
        else
          Container(
            padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 16),
            decoration: BoxDecoration(
              color: colors.whiteCard,
              borderRadius: BorderRadius.circular(AppRadius.md),
              border: Border.all(color: colors.forestGreen, width: 2),
            ),
            child: Row(
              children: <Widget>[
                Text(
                  '+91',
                  style: Theme.of(context).textTheme.titleMedium?.copyWith(
                    color: colors.forestGreen,
                    fontWeight: FontWeight.w700,
                  ),
                ),
                const SizedBox(width: 12),
                Expanded(
                  child: Text(
                    phoneDigits.isEmpty ? l10n.mobileNumberHint : phoneDigits,
                    style: Theme.of(context).textTheme.titleLarge?.copyWith(
                      color: phoneDigits.isEmpty
                          ? colors.secondaryText
                          : colors.primaryText,
                      letterSpacing: 1.5,
                    ),
                  ),
                ),
                Text(
                  '${phoneDigits.length}/10',
                  style: Theme.of(context).textTheme.labelMedium?.copyWith(
                    color: phoneDigits.length == 10
                        ? colors.forestGreen
                        : colors.secondaryText,
                  ),
                ),
              ],
            ),
          ),
      ],
    );
  }

  Widget _buildOtpSection(
    BuildContext context,
    AppLocalizations l10n,
    NidharaColors colors,
    String phoneDigits,
    String otpDigits,
  ) {
    return Column(
      key: const ValueKey<String>('otp-step'),
      crossAxisAlignment: CrossAxisAlignment.start,
      children: <Widget>[
        Text(l10n.enterOtp, style: Theme.of(context).textTheme.headlineMedium),
        const SizedBox(height: 4),
        Row(
          children: <Widget>[
            Expanded(
              child: Text(
                'Sent to +91 $phoneDigits',
                style: Theme.of(context).textTheme.bodySmall,
              ),
            ),
            TextButton(
              onPressed: () {
                setState(() {
                  _otpSent = false;
                  _otpController.clear();
                  _lastAutoSentMobile = null;
                  _errorText = null;
                });
              },
              child: const Text('Change Number'),
            ),
          ],
        ),
        const SizedBox(height: AppSpacing.md),
        if (_useNativeKeyboard)
          TextField(
            controller: _otpController,
            focusNode: _otpFocusNode,
            keyboardType: TextInputType.number,
            autofillHints: const <String>[AutofillHints.oneTimeCode],
            inputFormatters: <TextInputFormatter>[
              FilteringTextInputFormatter.digitsOnly,
              LengthLimitingTextInputFormatter(6),
            ],
            onChanged: (v) {
              setState(() => _errorText = null);
              if (v.length == 6) _verifyOtp();
            },
            decoration: InputDecoration(
              labelText: l10n.enterOtp,
              hintText: '######',
              suffixIcon: IconButton(
                tooltip: 'Use custom keypad',
                icon: const Icon(Icons.dialpad_rounded),
                onPressed: _toggleKeyboardMode,
              ),
            ),
          )
        else
          Row(
            mainAxisAlignment: MainAxisAlignment.spaceBetween,
            children: List<Widget>.generate(6, (index) {
              final hasDigit = index < otpDigits.length;
              final isActive = index == otpDigits.length;
              return Expanded(
                child: Container(
                  height: 54,
                  margin: const EdgeInsets.symmetric(horizontal: 4),
                  alignment: Alignment.center,
                  decoration: BoxDecoration(
                    color: colors.whiteCard,
                    borderRadius: BorderRadius.circular(14),
                    border: Border.all(
                      color: isActive
                          ? colors.forestGreen
                          : hasDigit
                          ? colors.leafGreen
                          : colors.cardBorder,
                      width: isActive ? 2 : 1.5,
                    ),
                  ),
                  child: Text(
                    hasDigit ? otpDigits[index] : '',
                    style: Theme.of(context).textTheme.titleLarge?.copyWith(
                      color: colors.brandNavy,
                      fontWeight: FontWeight.w800,
                    ),
                  ),
                ),
              );
            }),
          ),
        const SizedBox(height: AppSpacing.sm),
        Align(
          alignment: Alignment.centerRight,
          child: TextButton(
            onPressed: _resendSeconds > 0
                ? null
                : () {
                    _startResendCooldown();
                    ScaffoldMessenger.of(context).showSnackBar(
                      const SnackBar(
                        content: Text('Verification code re-sent.'),
                      ),
                    );
                  },
            child: Text(
              _resendSeconds > 0
                  ? '${l10n.resendOtp} (${_resendSeconds}s)'
                  : l10n.resendOtp,
            ),
          ),
        ),
      ],
    );
  }
}
