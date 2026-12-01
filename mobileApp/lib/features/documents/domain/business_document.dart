import 'package:flutter/foundation.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/config/app_config.dart';
import '../../../core/errors/app_failure.dart';
import '../../../shared/models/evidence_models.dart';

enum DocumentCategory {
  bankStatement('Bank Statement', 'வங்கி அறிக்கை'),
  invoice('Customer Invoice', 'வாடிக்கையாளர் பில்'),
  receipt('Payment Receipt', 'பணம் பெற்ற ரசீது'),
  handwrittenLedger('Handwritten Ledger', 'கையெழுத்து கணக்குப் புத்தகம்'),
  orderRecord('Order Book Record', 'ஆர்டர் பதிவு'),
  supplierBill('Supplier Bill', 'சப்ளையர் பில்');

  const DocumentCategory(this.labelEn, this.labelTa);
  final String labelEn;
  final String labelTa;

  String labelForLanguage(String langCode) =>
      langCode == 'ta' ? labelTa : labelEn;
}

enum DocumentProcessingState {
  uploading,
  ocrExtracted,
  needsReview,
  processed,
  failed,
}

enum DocumentVerificationState {
  verified,
  partiallyCorroborated,
  selfReportedPending,
  flaggedDuplicate,
}

@immutable
class OcrExtractedFields {
  const OcrExtractedFields({
    required this.vendorOrParty,
    required this.amountInr,
    required this.documentDate,
    required this.invoiceReference,
    required this.confidenceLabel,
    this.isUserConfirmed = false,
  });

  final String vendorOrParty;
  final double amountInr;
  final String documentDate;
  final String invoiceReference;
  final String confidenceLabel;
  final bool isUserConfirmed;

  OcrExtractedFields copyWith({
    String? vendorOrParty,
    double? amountInr,
    String? documentDate,
    String? invoiceReference,
    bool? isUserConfirmed,
  }) {
    return OcrExtractedFields(
      vendorOrParty: vendorOrParty ?? this.vendorOrParty,
      amountInr: amountInr ?? this.amountInr,
      documentDate: documentDate ?? this.documentDate,
      invoiceReference: invoiceReference ?? this.invoiceReference,
      confidenceLabel: confidenceLabel,
      isUserConfirmed: isUserConfirmed ?? this.isUserConfirmed,
    );
  }
}

@immutable
class BusinessDocument {
  const BusinessDocument({
    required this.id,
    required this.title,
    required this.category,
    required this.uploadedAt,
    required this.processingState,
    required this.verificationState,
    required this.evidenceTier,
    this.missingDetails,
    this.ocrFields,
    this.localPath,
    this.canDelete = true,
  });

  final String id;
  final String title;
  final DocumentCategory category;
  final DateTime uploadedAt;
  final DocumentProcessingState processingState;
  final DocumentVerificationState verificationState;
  final EvidenceTier evidenceTier;
  final String? missingDetails;
  final OcrExtractedFields? ocrFields;
  final String? localPath;
  final bool canDelete;

  BusinessDocument copyWith({
    String? title,
    DocumentCategory? category,
    DocumentProcessingState? processingState,
    DocumentVerificationState? verificationState,
    EvidenceTier? evidenceTier,
    String? missingDetails,
    OcrExtractedFields? ocrFields,
  }) {
    return BusinessDocument(
      id: id,
      title: title ?? this.title,
      category: category ?? this.category,
      uploadedAt: uploadedAt,
      processingState: processingState ?? this.processingState,
      verificationState: verificationState ?? this.verificationState,
      evidenceTier: evidenceTier ?? this.evidenceTier,
      missingDetails: missingDetails,
      ocrFields: ocrFields ?? this.ocrFields,
      localPath: localPath,
      canDelete: canDelete,
    );
  }
}

/// Validates file extension and max 10 MB size before upload/processing.
void validateDocumentFile(String fileName, int sizeBytes) {
  final parts = fileName.toLowerCase().split('.');
  final ext = parts.length > 1 ? parts.last : '';
  if (!AppConfig.allowedDocumentExtensions.contains(ext)) {
    throw const ValidationFailure(
      'Only PDF, JPG, JPEG, or PNG files are supported.',
      code: 'UNSUPPORTED_FILE_TYPE',
    );
  }
  if (sizeBytes > AppConfig.maxDocumentSizeBytes) {
    throw const ValidationFailure(
      'File is larger than 10 MB. Please select a smaller scan or photo.',
      code: 'FILE_TOO_LARGE',
    );
  }
}

final documentVaultProvider =
    NotifierProvider<DocumentVaultNotifier, List<BusinessDocument>>(
      DocumentVaultNotifier.new,
    );

class DocumentVaultNotifier extends Notifier<List<BusinessDocument>> {
  @override
  List<BusinessDocument> build() {
    final now = DateTime(2026, 12, 1);
    return <BusinessDocument>[
      BusinessDocument(
        id: 'doc-bank-nov',
        title: 'Indian Bank Savings Statement (Jun–Nov 2026)',
        category: DocumentCategory.bankStatement,
        uploadedAt: now.subtract(const Duration(days: 5)),
        processingState: DocumentProcessingState.processed,
        verificationState: DocumentVerificationState.verified,
        evidenceTier: EvidenceTier.t1,
        canDelete: false,
      ),
      BusinessDocument(
        id: 'doc-sup-21',
        title: 'Madurai Silk Mills Supplier Bill #214',
        category: DocumentCategory.supplierBill,
        uploadedAt: now.subtract(const Duration(days: 4)),
        processingState: DocumentProcessingState.processed,
        verificationState: DocumentVerificationState.partiallyCorroborated,
        evidenceTier: EvidenceTier.t2,
        ocrFields: const OcrExtractedFields(
          vendorOrParty: 'Madurai Silk Mills',
          amountInr: 8500,
          documentDate: '26 Nov 2026',
          invoiceReference: 'MSM-214',
          confidenceLabel: 'OCR Demo Extraction (PaddleOCR-VL model)',
          isUserConfirmed: true,
        ),
      ),
      BusinessDocument(
        id: 'doc-inv-104',
        title: 'School Uniform Order Bill #104',
        category: DocumentCategory.invoice,
        uploadedAt: now.subtract(const Duration(days: 3)),
        processingState: DocumentProcessingState.needsReview,
        verificationState: DocumentVerificationState.partiallyCorroborated,
        evidenceTier: EvidenceTier.t3,
        missingDetails: 'Add customer phone or UPI ref to upgrade verification',
        ocrFields: const OcrExtractedFields(
          vendorOrParty: 'St. Marys Matriculation Uniforms',
          amountInr: 10500,
          documentDate: '27 Nov 2026',
          invoiceReference: 'SLT-104',
          confidenceLabel: 'OCR Demo Extraction • Confirm customer name',
        ),
      ),
      BusinessDocument(
        id: 'doc-dup-09',
        title: 'Cloth Purchase Slip (Duplicate Scan)',
        category: DocumentCategory.receipt,
        uploadedAt: now.subtract(const Duration(days: 2)),
        processingState: DocumentProcessingState.processed,
        verificationState: DocumentVerificationState.flaggedDuplicate,
        evidenceTier: EvidenceTier.t4,
        missingDetails: 'Matches supplier bill #214 — excluded from total',
      ),
    ];
  }

  void addDocument(BusinessDocument doc) {
    state = <BusinessDocument>[doc, ...state];
  }

  void confirmOcrFields(String docId, OcrExtractedFields confirmedFields) {
    state = state.map((doc) {
      if (doc.id != docId) return doc;
      // Note: Confirming OCR extraction does NOT mark a document as bank-verified.
      return doc.copyWith(
        processingState: DocumentProcessingState.processed,
        verificationState: DocumentVerificationState.selfReportedPending,
        ocrFields: confirmedFields.copyWith(isUserConfirmed: true),
        missingDetails: 'User confirmed OCR text; awaiting cross-record check',
      );
    }).toList();
  }

  void removeDocument(String docId) {
    state = state.where((d) => d.id != docId || !d.canDelete).toList();
  }
}
