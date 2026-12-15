import 'package:dio/dio.dart';
import 'package:flutter/foundation.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/config/app_config.dart';
import '../../../core/errors/app_failure.dart';
import '../../../shared/models/evidence_models.dart';
import '../../../shared/providers/core_providers.dart';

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
    return const <BusinessDocument>[];
  }

  void addDocument(BusinessDocument doc) {
    state = <BusinessDocument>[doc, ...state];
  }

  void syncFromBackend() {}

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

  /// Uploads a document to POST /api/v1/intake/sessions/{sessionId}/documents.
  /// Never marks a document as verified merely because upload succeeded.
  Future<BusinessDocument?> uploadToBackend({
    required String filename,
    required List<int> bytes,
    required DocumentCategory category,
    String backendCategory = 'OTHER',
    ProgressCallback? onSendProgress,
    CancelToken? cancelToken,
  }) async {
    if (!AppConfig.hasLiveBackend) return null;
    if (bytes.length > AppConfig.maxDocumentSizeBytes) {
      throw const ValidationFailure(
        'File exceeds maximum 10 MB upload limit.',
        code: 'FILE_TOO_LARGE',
      );
    }
    final sessionId = await ref
        .read(workflowSessionProvider.notifier)
        .ensureSession();
    if (sessionId == null || sessionId.isEmpty) {
      throw const NetworkFailure(
        'Unable to start an intake session for document upload.',
        code: 'NO_SESSION',
      );
    }

    final res = await ref
        .read(nidharaBackendServiceProvider)
        .uploadDocument(
          sessionId: sessionId,
          filename: filename,
          bytes: bytes,
          documentCategory: backendCategory,
          onSendProgress: onSendProgress,
          cancelToken: cancelToken,
        );

    final docId = (res['document_id'] ?? res['id'] ?? filename).toString();
    final doc = BusinessDocument(
      id: docId,
      title: filename,
      category: category,
      uploadedAt: DateTime.now(),
      processingState: DocumentProcessingState.uploading,
      verificationState: DocumentVerificationState.selfReportedPending,
      evidenceTier: EvidenceTier.t3,
      missingDetails: 'Uploaded to backend; awaiting Evidence Agent processing',
    );
    addDocument(doc);
    return doc;
  }

  /// Refreshes document processing status from GET /api/v1/intake/sessions/{id}/documents/{doc_id}.
  /// Uses the backend contract fields: `ocr_status` and `extraction_error`.
  Future<void> refreshDocumentStatus(String documentId) async {
    if (!AppConfig.hasLiveBackend) return;
    final sessionId = ref.read(workflowSessionProvider).sessionId;
    if (sessionId.isEmpty) return;
    final res = await ref
        .read(nidharaBackendServiceProvider)
        .getDocumentStatus(sessionId: sessionId, documentId: documentId);
    final rawStatus = (res['ocr_status'] ?? res['status'] ?? '')
        .toString()
        .toUpperCase();
    final nextProcessing = switch (rawStatus) {
      'PROCESSED' || 'COMPLETED' || 'SUCCEEDED' =>
        DocumentProcessingState.processed,
      'FAILED' || 'ERROR' => DocumentProcessingState.failed,
      'NEEDS_REVIEW' => DocumentProcessingState.needsReview,
      _ => DocumentProcessingState.uploading,
    };
    final extractionError = res['extraction_error']?.toString();
    final extracted = res['extracted_fields'];
    OcrExtractedFields? parsedOcrFields;
    if (nextProcessing == DocumentProcessingState.processed &&
        extracted is Map<String, dynamic> &&
        extracted.isNotEmpty) {
      final rawAmount = extracted['total_amount'] ??
          extracted['amount'] ??
          extracted['grand_total'] ??
          extracted['net_amount'];
      final parsedAmount = rawAmount is num
          ? rawAmount.toDouble()
          : (double.tryParse(
                  (rawAmount ?? '').toString().replaceAll(RegExp(r'[^0-9.]'), ''),
                ) ??
                0);
      final vendor = (extracted['vendor_name'] ??
              extracted['supplier_name'] ??
              extracted['party_name'] ??
              extracted['merchant_name'] ??
              extracted['counterparty_name'] ??
              '')
          .toString()
          .trim();
      final docDate = (extracted['invoice_date'] ??
              extracted['document_date'] ??
              extracted['date'] ??
              '')
          .toString()
          .trim();
      final invRef = (extracted['invoice_number'] ??
              extracted['reference_number'] ??
              extracted['receipt_number'] ??
              '')
          .toString()
          .trim();
      final modelName = (res['extraction_model'] ?? 'Backend OCR').toString();
      if (vendor.isNotEmpty || parsedAmount > 0 || docDate.isNotEmpty || invRef.isNotEmpty) {
        parsedOcrFields = OcrExtractedFields(
          vendorOrParty: vendor.isNotEmpty ? vendor : 'Unknown party',
          amountInr: parsedAmount,
          documentDate: docDate,
          invoiceReference: invRef,
          confidenceLabel: modelName,
          isUserConfirmed: false,
        );
      }
    }
    state = state.map((doc) {
      if (doc.id != documentId) return doc;
      return doc.copyWith(
        processingState: nextProcessing,
        ocrFields: parsedOcrFields ?? doc.ocrFields,
        missingDetails: (extractionError != null && extractionError.isNotEmpty)
            ? extractionError
            : (nextProcessing == DocumentProcessingState.processed
                  ? 'OCR complete; awaiting Evidence Agent verification'
                  : 'OCR status: ${rawStatus.isEmpty ? "PENDING" : rawStatus}'),
      );
    }).toList();
  }
}
