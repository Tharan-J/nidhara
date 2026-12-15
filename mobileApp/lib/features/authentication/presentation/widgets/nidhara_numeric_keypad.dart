import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

import '../../../../app/theme/app_radius.dart';
import '../../../../app/theme/theme_extensions.dart';
import '../../../../shared/widgets/motion_widgets.dart';

/// Reusable 3x4 numeric keypad for NIDHARA authentication.
///
/// Provides large touch-friendly rounded keys with tactile scale feedback
/// and a toggle to switch to the device's native keyboard when preferred.
class NidharaNumericKeypad extends StatelessWidget {
  const NidharaNumericKeypad({
    super.key,
    required this.onDigit,
    required this.onBackspace,
    required this.onToggleNativeKeyboard,
    this.enabled = true,
  });

  final ValueChanged<String> onDigit;
  final VoidCallback onBackspace;
  final VoidCallback onToggleNativeKeyboard;
  final bool enabled;

  @override
  Widget build(BuildContext context) {
    final colors = context.nidharaColors;
    final rows = const <List<String>>[
      <String>['1', '2', '3'],
      <String>['4', '5', '6'],
      <String>['7', '8', '9'],
      <String>['KB', '0', 'BS'],
    ];

    return Container(
      padding: const EdgeInsets.fromLTRB(12, 12, 12, 8),
      decoration: BoxDecoration(
        color: colors.subtleMintSurface,
        borderRadius: AppRadius.cardRadius,
        border: Border.all(color: colors.cardBorder),
      ),
      child: Column(
        mainAxisSize: MainAxisSize.min,
        children: rows.map((row) {
          return Padding(
            padding: const EdgeInsets.only(bottom: 8),
            child: Row(
              children: row.map((keyLabel) {
                return Expanded(
                  child: Padding(
                    padding: const EdgeInsets.symmetric(horizontal: 4),
                    child: _KeypadButton(
                      label: keyLabel,
                      enabled: enabled,
                      onTap: () {
                        HapticFeedback.selectionClick();
                        if (keyLabel == 'BS') {
                          onBackspace();
                        } else if (keyLabel == 'KB') {
                          onToggleNativeKeyboard();
                        } else {
                          onDigit(keyLabel);
                        }
                      },
                    ),
                  ),
                );
              }).toList(),
            ),
          );
        }).toList(),
      ),
    );
  }
}

class _KeypadButton extends StatelessWidget {
  const _KeypadButton({
    required this.label,
    required this.enabled,
    required this.onTap,
  });

  final String label;
  final bool enabled;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final colors = context.nidharaColors;
    final isBackspace = label == 'BS';
    final isKeyboardToggle = label == 'KB';

    final String semanticsLabel = isBackspace
        ? 'Backspace'
        : isKeyboardToggle
        ? 'Switch to native keyboard'
        : 'Digit $label';

    return TactilePressScale(
      enabled: enabled,
      pressedScale: 0.94,
      child: Semantics(
        button: true,
        label: semanticsLabel,
        child: Material(
          color: isBackspace || isKeyboardToggle
              ? colors.mintSurface
              : colors.whiteCard,
          borderRadius: BorderRadius.circular(16),
          child: InkWell(
            onTap: enabled ? onTap : null,
            borderRadius: BorderRadius.circular(16),
            child: Container(
              height: 54,
              alignment: Alignment.center,
              decoration: BoxDecoration(
                borderRadius: BorderRadius.circular(16),
                border: Border.all(color: colors.cardBorder),
              ),
              child: isBackspace
                  ? Icon(
                      Icons.backspace_outlined,
                      color: colors.brandNavy,
                      size: 22,
                    )
                  : isKeyboardToggle
                  ? Icon(
                      Icons.keyboard_alt_outlined,
                      color: colors.forestGreen,
                      size: 22,
                    )
                  : Text(
                      label,
                      style: Theme.of(context).textTheme.titleLarge?.copyWith(
                        fontSize: 22,
                        fontWeight: FontWeight.w700,
                        color: colors.primaryText,
                      ),
                    ),
            ),
          ),
        ),
      ),
    );
  }
}
