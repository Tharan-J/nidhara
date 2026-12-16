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
    ref.listen<WorkflowSessionState>(workflowSessionProvider, (prev, next) {
      if (next.sessionId.isNotEmpty && prev?.sessionId != next.sessionId) {
        syncFromBackend();
      }
    });
    final sessionId = ref.read(workflowSessionProvider).sessionId;
    if (sessionId.isNotEmpty) {
      Future<void>.microtask(syncFromBackend);
    }
    return const <BusinessDocument>[];
  }

  void addDocument(BusinessDocument doc) {
    state = <BusinessDocument>[
      doc,
      ...state.where((existing) => existing.id != doc.id),
    ];
  }

  DocumentCategory _mapBackendCategory(String rawCategory) {
    return switch (rawCategory.toUpperCase()) {
      'BANK_STATEMENT' => DocumentCategory.bankStatement,
      'INVOICE' => DocumentCategory.invoice,
      'HANDWRITTEN_BILL' => DocumentCategory.handwrittenLedger,
      _ => DocumentCategory.supplierBill,
    };
  }

  DocumentProcessingState _mapProcessingState(String rawStatus) {
    return switch (rawStatus.toUpperCase()) {
      'PROCESSED' || 'COMPLETED' || 'SUCCEEDED' =>
        DocumentProcessingState.processed,
      'FAILED' || 'ERROR' => DocumentProcessingState.failed,
      'NEEDS_REVIEW' => DocumentProcessingState.needsReview,
      _ => DocumentProcessingState.uploading,
    };
  }

  OcrExtractedFields? _parseOcrFields(
    DocumentProcessingState processingState,
    dynamic extracted,
    String modelName,
  ) {
    if (processingState != DocumentProcessingState.processed ||
        extracted is! Map<String, dynamic> ||
        extracted.isEmpty) {
      return null;
    }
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
            extracted['seller_name'] ??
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
    if (vendor.isEmpty &&
        parsedAmount <= 0 &&
        docDate.isEmpty &&
        invRef.isEmpty) {
      return null;
    }
    return OcrExtractedFields(
      vendorOrParty: vendor.isNotEmpty ? vendor : 'Unknown party',
      amountInr: parsedAmount,
      documentDate: docDate,
      invoiceReference: invRef,
      confidenceLabel: modelName,
      isUserConfirmed: false,
    );
  }

  Future<void> syncFromBackend() async {
    // Backend /ingest/photo processes uploads synchronously and does not expose
    // a document listing endpoint; local vault state holds uploaded records.
    return;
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

  /// Uploads a document/photo to `POST /ingest/photo` (`multipart/form-data`).
  /// Processed synchronously by the backend LangGraph pipeline.
  Future<BusinessDocument?> uploadToBackend({
    required String filename,
    required List<int> bytes,
    required DocumentCategory category,
    String backendCategory = 'invoice_photo',
    ProgressCallback? onSendProgress,
    CancelToken? cancelToken,
  }) async {
    if (ref.read(appModeProvider).isMock || !AppConfig.hasLiveBackend) {
      return null;
    }
    if (bytes.length > AppConfig.maxDocumentSizeBytes) {
      throw const ValidationFailure(
        'File exceeds maximum 10 MB upload limit.',
        code: 'FILE_TOO_LARGE',
      );
    }
    final userId = await ref
        .read(workflowSessionProvider.notifier)
        .ensureSession();
    if (userId == null || userId.isEmpty) {
      throw const NetworkFailure(
        'Unable to create or restore business profile for document upload.',
        code: 'NO_USER_ID',
      );
    }

    final currentSessionId = ref.read(workflowSessionProvider).sessionId;
    final res = await ref
        .read(nidharaBackendServiceProvider)
        .ingestPhoto(
          userId: userId,
          filename: filename,
          bytes: bytes,
          sourceType: backendCategory == 'OTHER' ? 'invoice_photo' : backendCategory,
          sessionId: currentSessionId.isNotEmpty ? currentSessionId : null,
          onSendProgress: onSendProgress,
          cancelToken: cancelToken,
        );

    final returnedSid = res['session_id'];
    if (returnedSid is String && returnedSid.isNotEmpty) {
      ref.read(workflowSessionProvider.notifier).updateIds(sessionId: returnedSid);
    }

    final status = (res['status'] ?? 'completed').toString();
    final docId = (res['last_created_node_id'] ?? filename).toString();
    final procState = status == 'clarification_required'
        ? DocumentProcessingState.needsReview
        : DocumentProcessingState.processed;
    final doc = BusinessDocument(
      id: docId,
      title: filename,
      category: category,
      uploadedAt: DateTime.now(),
      processingState: procState,
      verificationState: DocumentVerificationState.selfReportedPending,
      evidenceTier: EvidenceTier.t3,
      missingDetails: status == 'clarification_required'
          ? 'Clarification required by Readiness Coach'
          : 'Processed by backend LangGraph pipeline',
    );
    addDocument(doc);
    return doc;
  }

  /// Photo ingestion is synchronous on the backend; no polling needed.
  Future<void> refreshDocumentStatus(String documentId) async {
    return;
  }
}
