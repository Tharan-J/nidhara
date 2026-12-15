import 'dart:io';

import 'package:file_picker/file_picker.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:image_picker/image_picker.dart';
import 'package:uuid/uuid.dart';

import '../../../app/theme/app_spacing.dart';
import '../../../app/theme/theme_extensions.dart';
import '../../../core/config/app_config.dart';
import '../../../core/errors/app_failure.dart';
import '../../../l10n/app_localizations.dart';
import '../../../shared/models/evidence_models.dart';
import '../../../shared/providers/core_providers.dart';
import '../../../shared/widgets/financial_widgets.dart';
import '../../../shared/widgets/nidhara_common_widgets.dart';
import '../../../shared/widgets/nidhara_scaffold.dart';
import '../domain/business_document.dart';

/// Screen 10 — Document Capture, Preview, Upload Progress & OCR Review Screen.
class DocumentCaptureScreen extends ConsumerStatefulWidget {
  const DocumentCaptureScreen({super.key});

  @override
  ConsumerState<DocumentCaptureScreen> createState() =>
      _DocumentCaptureScreenState();
}

class _DocumentCaptureScreenState extends ConsumerState<DocumentCaptureScreen> {
  static const _uuid = Uuid();
  final ImagePicker _imagePicker = ImagePicker();

  DocumentCategory _selectedCategory = DocumentCategory.supplierBill;
  String? _selectedFileName;
  String? _selectedLocalPath;
  bool _isUploading = false;
  double _uploadProgress = 0;
  String? _errorText;
  bool _showOcrReview = false;

  late final TextEditingController _vendorCtrl = TextEditingController();
  late final TextEditingController _amountCtrl = TextEditingController();
  late final TextEditingController _dateCtrl = TextEditingController();
  late final TextEditingController _refCtrl = TextEditingController();

  @override
  void dispose() {
    _vendorCtrl.dispose();
    _amountCtrl.dispose();
    _dateCtrl.dispose();
    _refCtrl.dispose();
    super.dispose();
  }

  Future<void> _pickImage(ImageSource source) async {
    try {
      final file = await _imagePicker.pickImage(
        source: source,
        imageQuality: 85,
      );
      if (file == null) return;
      final size = await File(file.path).length();
      validateDocumentFile(file.name, size);
      setState(() {
        _selectedFileName = file.name;
        _selectedLocalPath = file.path;
        _errorText = null;
      });
    } on AppFailure catch (e) {
      setState(() => _errorText = e.message);
    } catch (_) {
      setState(
        () => _errorText = 'Camera or gallery unavailable on this device. Use "Select Sample Bill" below to test.',
      );
    }
  }

  Future<void> _pickPdf() async {
    try {
      final files = await FilePicker.pickFiles(
        type: FileType.custom,
        allowedExtensions: <String>['pdf', 'jpg', 'jpeg', 'png'],
      );
      if (files.isEmpty) return;
      final picked = files.first;
      final sizeBytes = await picked.length() ?? 0;
      validateDocumentFile(picked.name, sizeBytes);
      setState(() {
        _selectedFileName = picked.name;
        _selectedLocalPath = picked.path;
        _errorText = null;
      });
    } on AppFailure catch (e) {
      setState(() => _errorText = e.message);
    } catch (_) {
      setState(() => _errorText = 'Could not open file picker.');
    }
  }

  String _backendCategoryFor(DocumentCategory category) {
    return switch (category) {
      DocumentCategory.bankStatement => 'BANK_STATEMENT',
      DocumentCategory.invoice => 'INVOICE',
      DocumentCategory.receipt => 'RECEIPT',
      DocumentCategory.handwrittenLedger => 'LEDGER',
      DocumentCategory.orderRecord => 'OTHER',
      DocumentCategory.supplierBill => 'PURCHASE_RECORD',
    };
  }

  Future<void> _uploadOrSimulate() async {
    if (_selectedFileName == null) return;
    if (AppConfig.hasLiveBackend) {
      final localPath = _selectedLocalPath;
      if (localPath == null || localPath.isEmpty) {
        setState(() {
          _errorText =
              'Please select a real PDF or image file to upload to the backend.';
        });
        return;
      }
      setState(() {
        _isUploading = true;
        _uploadProgress = 0.05;
        _errorText = null;
      });
      try {
        final bytes = await File(localPath).readAsBytes();
        final uploaded = await ref
            .read(documentVaultProvider.notifier)
            .uploadToBackend(
              filename: _selectedFileName!,
              bytes: bytes,
              category: _selectedCategory,
              backendCategory: _backendCategoryFor(_selectedCategory),
              onSendProgress: (sent, total) {
                if (!mounted || total <= 0) return;
                setState(() => _uploadProgress = sent / total);
              },
            );
        if (!mounted) return;
        setState(() {
          _isUploading = false;
          _uploadProgress = 1.0;
        });
        if (uploaded != null) {
          await ref
              .read(documentVaultProvider.notifier)
              .refreshDocumentStatus(uploaded.id);
        }
        if (!mounted) return;
        ScaffoldMessenger.of(context).showSnackBar(
          const SnackBar(
            content: Text('Document uploaded. OCR processing queued.'),
          ),
        );
        context.pop();
      } on AppFailure catch (e) {
        if (!mounted) return;
        setState(() {
          _isUploading = false;
          _errorText = e.message;
        });
      } catch (e) {
        if (!mounted) return;
        setState(() {
          _isUploading = false;
          _errorText = 'Upload failed: $e';
        });
      }
      return;
    }

    setState(() {
      _isUploading = false;
      _errorText =
          'Document file path is invalid. Please select a valid document file.';
    });
  }

  void _saveConfirmedOcrDocument() {
    final amount = double.tryParse(_amountCtrl.text.trim()) ?? 0;
    final doc = BusinessDocument(
      id: 'doc-${_uuid.v4()}',
      title: '${_vendorCtrl.text.trim()} (${_selectedFileName ?? "Scan"})',
      category: _selectedCategory,
      uploadedAt: DateTime.now(),
      processingState: DocumentProcessingState.processed,
      // Explicitly NOT marked as bank-verified solely from OCR success.
      verificationState: DocumentVerificationState.selfReportedPending,
      evidenceTier: EvidenceTier.t4,
      missingDetails: 'User confirmed OCR text; awaiting cross-record check',
      localPath: _selectedLocalPath,
      ocrFields: OcrExtractedFields(
        vendorOrParty: _vendorCtrl.text.trim(),
        amountInr: amount,
        documentDate: _dateCtrl.text.trim(),
        invoiceReference: _refCtrl.text.trim(),
        confidenceLabel: 'Demo OCR Extraction',
        isUserConfirmed: true,
      ),
    );

    ref.read(documentVaultProvider.notifier).addDocument(doc);
    ScaffoldMessenger.of(context).showSnackBar(
      const SnackBar(
        content: Text('Document saved to vault for verification checks.'),
      ),
    );
    context.pop();
  }

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context);
    final lang = ref.watch(languageProvider);
    final colors = context.nidharaColors;

    return NidharaScaffold(
      appBar: NidharaAppBar(
        title: _showOcrReview
            ? l10n.documentsOcrReviewTitle
            : l10n.documentsUploadCta,
      ),
      body: ListView(
        padding: AppSpacing.screenInsets,
        children: <Widget>[
          if (!_showOcrReview) ...<Widget>[
            NidharaCard(
              backgroundColor: colors.mintSurface,
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: <Widget>[
                  Row(
                    children: <Widget>[
                      Icon(
                        Icons.center_focus_weak_rounded,
                        color: colors.forestGreen,
                      ),
                      const SizedBox(width: AppSpacing.xs),
                      Expanded(
                        child: Text(
                          'Capture clear photo or PDF (max 10 MB)',
                          style: Theme.of(context).textTheme.titleMedium,
                        ),
                      ),
                    ],
                  ),
                  const SizedBox(height: 6),
                  Text(
                    'Place the full bill in good light so the shop name, date, and total amount are readable.',
                    style: Theme.of(context).textTheme.bodySmall,
                  ),
                ],
              ),
            ),
            const SizedBox(height: AppSpacing.md),
            Text(
              'Document type',
              style: Theme.of(context).textTheme.titleMedium,
            ),
            const SizedBox(height: AppSpacing.xs),
            Wrap(
              spacing: 8,
              runSpacing: 8,
              children: DocumentCategory.values.map((cat) {
                return ChoiceChip(
                  label: Text(cat.labelForLanguage(lang.code)),
                  selected: cat == _selectedCategory,
                  onSelected: (_) => setState(() => _selectedCategory = cat),
                );
              }).toList(),
            ),
            const SizedBox(height: AppSpacing.md),
            Row(
              children: <Widget>[
                Expanded(
                  child: NidharaSecondaryButton(
                    label: 'Camera',
                    icon: Icons.camera_alt_outlined,
                    onPressed: () => _pickImage(ImageSource.camera),
                  ),
                ),
                const SizedBox(width: AppSpacing.sm),
                Expanded(
                  child: NidharaSecondaryButton(
                    label: 'Gallery',
                    icon: Icons.photo_library_outlined,
                    onPressed: () => _pickImage(ImageSource.gallery),
                  ),
                ),
              ],
            ),
            const SizedBox(height: AppSpacing.sm),
            NidharaSecondaryButton(
              label: 'Select PDF or File',
              icon: Icons.picture_as_pdf_outlined,
              onPressed: _pickPdf,
            ),
            if (_errorText != null) ...<Widget>[
              const SizedBox(height: AppSpacing.sm),
              ErrorState(
                message: _errorText!,
                retryLabel: l10n.retryAction,
                onRetry: () => setState(() => _errorText = null),
              ),
            ],
            if (_selectedFileName != null) ...<Widget>[
              const SizedBox(height: AppSpacing.md),
              NidharaCard(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: <Widget>[
                    Row(
                      children: <Widget>[
                        Icon(
                          Icons.description_outlined,
                          color: colors.forestGreen,
                        ),
                        const SizedBox(width: 8),
                        Expanded(
                          child: Text(
                            _selectedFileName!,
                            style: Theme.of(context).textTheme.titleMedium,
                          ),
                        ),
                        IconButton(
                          tooltip: 'Remove file',
                          icon: const Icon(Icons.close_rounded),
                          onPressed: () => setState(() {
                            _selectedFileName = null;
                            _selectedLocalPath = null;
                          }),
                        ),
                      ],
                    ),
                    if (_isUploading) ...<Widget>[
                      const SizedBox(height: AppSpacing.sm),
                      LinearProgressIndicator(
                        value: _uploadProgress,
                        color: colors.forestGreen,
                        backgroundColor: colors.mintSurface,
                      ),
                      const SizedBox(height: 6),
                      Text(
                        'Reading text (${(_uploadProgress * 100).round()}%)...',
                        style: Theme.of(context).textTheme.bodySmall,
                      ),
                    ] else ...<Widget>[
                      const SizedBox(height: AppSpacing.sm),
                      NidharaPrimaryButton(
                        label: AppConfig.hasLiveBackend
                            ? 'Upload & Start OCR'
                            : 'Read & Review Details',
                        icon: Icons.document_scanner_outlined,
                        onPressed: _uploadOrSimulate,
                      ),
                    ],
                  ],
                ),
              ),
            ],
          ] else ...<Widget>[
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
                  const SizedBox(width: 8),
                  Expanded(
                    child: Text(
                      l10n.documentsOcrNotice,
                      style: Theme.of(context).textTheme.bodySmall?.copyWith(
                        color: colors.inProgressText,
                        fontWeight: FontWeight.w600,
                      ),
                    ),
                  ),
                ],
              ),
            ),
            const SizedBox(height: AppSpacing.md),
            TextField(
              controller: _vendorCtrl,
              decoration: const InputDecoration(labelText: 'Party / Shop Name'),
            ),
            const SizedBox(height: AppSpacing.sm),
            TextField(
              controller: _amountCtrl,
              keyboardType: TextInputType.number,
              decoration: const InputDecoration(
                labelText: 'Total Amount (₹)',
                prefixText: '₹ ',
              ),
            ),
            const SizedBox(height: AppSpacing.sm),
            TextField(
              controller: _dateCtrl,
              decoration: const InputDecoration(labelText: 'Document Date'),
            ),
            const SizedBox(height: AppSpacing.sm),
            TextField(
              controller: _refCtrl,
              decoration: const InputDecoration(
                labelText: 'Invoice / Reference Number',
              ),
            ),
            const SizedBox(height: AppSpacing.lg),
            NidharaPrimaryButton(
              label: l10n.confirmAction,
              onPressed: _saveConfirmedOcrDocument,
            ),
            const SizedBox(height: AppSpacing.sm),
            NidharaSecondaryButton(
              label: 'Retake / Choose Another',
              onPressed: () => setState(() => _showOcrReview = false),
            ),
          ],
        ],
      ),
    );
  }
}
