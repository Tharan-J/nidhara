import 'package:flutter/material.dart';

/// Evidence tier classification for financial records and claims.
enum EvidenceTier {
  t1(
    code: 'T1',
    simpleLabel: 'Source-Attested (Bank / Official)',
    technicalLabel: 'T1 — Source-attested',
    simpleLabelTamil: 'வங்கி / அதிகாரப்பூர்வ ஆதாரம்',
  ),
  t2(
    code: 'T2',
    simpleLabel: 'Owner-Provided Documentary',
    technicalLabel: 'T2 — Owner-provided documentary',
    simpleLabelTamil: 'உரிமையாளர் வழங்கிய ஆவணம்',
  ),
  t3(
    code: 'T3',
    simpleLabel: 'Self-Declared Only',
    technicalLabel: 'T3 — Self-declared',
    simpleLabelTamil: 'நீங்கள் குறிப்பிட்டது மட்டும்',
  );

  const EvidenceTier({
    required this.code,
    required this.simpleLabel,
    required this.technicalLabel,
    required this.simpleLabelTamil,
  });

  final String code;
  final String simpleLabel;
  final String technicalLabel;
  final String simpleLabelTamil;

  String labelForLanguage(String langCode) {
    return langCode == 'ta' ? simpleLabelTamil : simpleLabel;
  }

  static EvidenceTier fromBackend(String? raw) {
    final s = (raw ?? '').trim().toUpperCase();
    if (s.startsWith('T1')) return EvidenceTier.t1;
    if (s.startsWith('T2')) return EvidenceTier.t2;
    return EvidenceTier.t3;
  }
}

/// The exact four specialized AI agents in the NIDHARA LangGraph architecture.
enum NidharaAgentType {
  intake(
    technicalName: 'Intake Agent',
    simpleTitleEn: 'Understanding your business',
    simpleTitleTa: 'உங்கள் தொழிலைப் புரிந்துகொள்கிறது',
  ),
  evidence(
    technicalName: 'Evidence Agent',
    simpleTitleEn: 'Organizing your records',
    simpleTitleTa: 'உங்கள் பதிவுகளை ஒழுங்குபடுத்துகிறது',
  ),
  verification(
    technicalName: 'Verification Agent',
    simpleTitleEn: 'Checking your information',
    simpleTitleTa: 'உங்கள் தகவலைச் சரிபார்க்கிறது',
  ),
  caseAgent(
    technicalName: 'Case Agent',
    simpleTitleEn: 'Preparing your business report',
    simpleTitleTa: 'உங்கள் தொழில் அறிக்கையைத் தயாரிக்கிறது',
  );

  const NidharaAgentType({
    required this.technicalName,
    required this.simpleTitleEn,
    required this.simpleTitleTa,
  });

  final String technicalName;
  final String simpleTitleEn;
  final String simpleTitleTa;

  String simpleTitle(String langCode) =>
      langCode == 'ta' ? simpleTitleTa : simpleTitleEn;
}

enum AgentActivityStatus { completed, active, pending, attentionNeeded }

@immutable
class AgentActivityEvent {
  const AgentActivityEvent({
    required this.id,
    required this.agent,
    required this.status,
    required this.simpleSummaryEn,
    required this.simpleSummaryTa,
    required this.technicalDetail,
    required this.timestampLabel,
    this.isSimulated = true,
  });

  final String id;
  final NidharaAgentType agent;
  final AgentActivityStatus status;
  final String simpleSummaryEn;
  final String simpleSummaryTa;
  final String technicalDetail;
  final String timestampLabel;
  final bool isSimulated;

  String summaryForLanguage(String langCode) =>
      langCode == 'ta' ? simpleSummaryTa : simpleSummaryEn;
}
