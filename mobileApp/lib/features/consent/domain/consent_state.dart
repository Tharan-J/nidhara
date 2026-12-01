import 'package:flutter/foundation.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../shared/providers/core_providers.dart';

enum ConsentKey {
  financialRecords,
  documentOcr,
  microphoneVoice,
  consistencyVerification,
  externalDossierSharing,
}

@immutable
class ConsentOption {
  const ConsentOption({
    required this.key,
    required this.granted,
    this.withdrawable = true,
  });

  final ConsentKey key;
  final bool granted;
  final bool withdrawable;

  ConsentOption copyWith({bool? granted}) {
    return ConsentOption(
      key: key,
      granted: granted ?? this.granted,
      withdrawable: withdrawable,
    );
  }
}

/// Manages explicit, non-preselected granular consents.
final consentProvider =
    NotifierProvider<ConsentNotifier, Map<ConsentKey, bool>>(
      ConsentNotifier.new,
    );

class ConsentNotifier extends Notifier<Map<ConsentKey, bool>> {
  @override
  Map<ConsentKey, bool> build() {
    // Requirement: No preselected consent or automatic authorization.
    return const <ConsentKey, bool>{
      ConsentKey.financialRecords: false,
      ConsentKey.documentOcr: false,
      ConsentKey.microphoneVoice: false,
      ConsentKey.consistencyVerification: false,
      ConsentKey.externalDossierSharing: false,
    };
  }

  Future<void> hydrate() async {
    final storage = ref.read(preferencesStorageProvider);
    final next = <ConsentKey, bool>{};
    for (final key in ConsentKey.values) {
      final saved = await storage.readConsentFlag(key.name);
      next[key] = saved ?? false;
    }
    state = next;
  }

  Future<void> setConsent(ConsentKey key, bool granted) async {
    state = <ConsentKey, bool>{...state, key: granted};
    await ref
        .read(preferencesStorageProvider)
        .saveConsentFlag(key.name, granted);
  }

  bool get hasCorePreparationConsent =>
      (state[ConsentKey.financialRecords] ?? false) &&
      (state[ConsentKey.documentOcr] ?? false);

  bool get canShareExternally =>
      state[ConsentKey.externalDossierSharing] ?? false;

  Future<void> grantDemoConsents() async {
    for (final key in <ConsentKey>[
      ConsentKey.financialRecords,
      ConsentKey.documentOcr,
      ConsentKey.microphoneVoice,
      ConsentKey.consistencyVerification,
    ]) {
      await setConsent(key, true);
    }
  }
}
