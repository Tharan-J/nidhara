import 'package:dio/dio.dart';

import '../config/app_config.dart';
import 'api_client.dart';

/// Typed wrapper around the actual NIDHARA FastAPI endpoints (`backend/app/api/routes.py`).
class NidharaBackendService {
  NidharaBackendService({required ApiClient apiClient})
    : _apiClient = apiClient;

  final ApiClient _apiClient;

  /// `GET /health`
  Future<Map<String, dynamic>> getHealth() async {
    final res = await _apiClient.get<Map<String, dynamic>>('/health');
    return res.data ?? const <String, dynamic>{};
  }

  /// `POST /business`
  /// Creates a business record and returns the canonical PostgreSQL UUID `user_id`.
  Future<Map<String, dynamic>> createBusiness({
    String? userId,
    required String name,
    required String sector,
    String? address,
    String category = 'General',
    String constitution = 'Proprietorship',
    String? dateOfEstablishment,
    String? panNumber,
  }) async {
    final payload = <String, dynamic>{
      if (userId != null && userId.isNotEmpty) 'user_id': userId,
      'name': name.trim(),
      'sector': sector.trim(),
      if (address != null && address.trim().isNotEmpty)
        'address': address.trim(),
      'category': category,
      'constitution': constitution,
      if (dateOfEstablishment != null && dateOfEstablishment.trim().isNotEmpty)
        'date_of_establishment': dateOfEstablishment.trim(),
      if (panNumber != null && panNumber.trim().isNotEmpty)
        'pan_number': panNumber.trim(),
    };
    final res = await _apiClient.post<Map<String, dynamic>>(
      '/business',
      data: payload,
    );
    return res.data ?? const <String, dynamic>{};
  }

  /// `POST /ingest/voice` (`multipart/form-data`)
  Future<Map<String, dynamic>> ingestVoice({
    required String userId,
    required List<int> bytes,
    String filename = 'voice.wav',
    String languageCode = 'unknown',
    String? sessionId,
    ProgressCallback? onSendProgress,
    CancelToken? cancelToken,
  }) async {
    final formData = FormData.fromMap(<String, dynamic>{
      'user_id': userId,
      'file': MultipartFile.fromBytes(bytes, filename: filename),
      'language_code': languageCode,
      if (sessionId != null && sessionId.isNotEmpty) 'session_id': sessionId,
    });
    final res = await _apiClient.postMultipart<Map<String, dynamic>>(
      '/ingest/voice',
      formData: formData,
      onSendProgress: onSendProgress,
      cancelToken: cancelToken,
    );
    return res.data ?? const <String, dynamic>{};
  }

  /// `POST /ingest/photo` (`multipart/form-data`)
  /// Synchronous photo/document ingestion through LangGraph.
  Future<Map<String, dynamic>> ingestPhoto({
    required String userId,
    required List<int> bytes,
    required String filename,
    String sourceType = 'invoice_photo',
    String? caption,
    String? sessionId,
    ProgressCallback? onSendProgress,
    CancelToken? cancelToken,
  }) async {
    final formData = FormData.fromMap(<String, dynamic>{
      'user_id': userId,
      'file': MultipartFile.fromBytes(bytes, filename: filename),
      'source_type': sourceType,
      if (caption != null && caption.trim().isNotEmpty)
        'caption': caption.trim(),
      if (sessionId != null && sessionId.isNotEmpty) 'session_id': sessionId,
    });
    final res = await _apiClient.postMultipart<Map<String, dynamic>>(
      '/ingest/photo',
      formData: formData,
      onSendProgress: onSendProgress,
      cancelToken: cancelToken,
    );
    return res.data ?? const <String, dynamic>{};
  }

  /// `POST /ingest/text`
  Future<Map<String, dynamic>> ingestText({
    required String userId,
    required String text,
    String sourceType = 'manual_text',
    String? sessionId,
    String? statedPurpose,
    double? requestedAmount,
    CancelToken? cancelToken,
  }) async {
    final payload = <String, dynamic>{
      'user_id': userId,
      'text': text,
      'source_type': sourceType,
      if (sessionId != null && sessionId.isNotEmpty) 'session_id': sessionId,
      if (statedPurpose != null && statedPurpose.trim().isNotEmpty)
        'stated_purpose': statedPurpose.trim(),
      if (requestedAmount != null) 'requested_amount': requestedAmount,
    };
    final res = await _apiClient.post<Map<String, dynamic>>(
      '/ingest/text',
      data: payload,
      cancelToken: cancelToken,
      receiveTimeout: AppConfig.longReceiveTimeout,
    );
    return res.data ?? const <String, dynamic>{};
  }

  /// `GET /clarifications/pending/{user_id}`
  Future<List<Map<String, dynamic>>> listPendingClarifications({
    required String userId,
  }) async {
    final res = await _apiClient.get<List<dynamic>>(
      '/clarifications/pending/$userId',
    );
    final raw = res.data ?? const <dynamic>[];
    return raw.whereType<Map<String, dynamic>>().toList();
  }

  /// `POST /clarifications/{exchange_id}/answer`
  Future<Map<String, dynamic>> answerClarification({
    required String exchangeId,
    required String ownerResponse,
    double? correctedAmount,
    bool supportingPhotoProvided = false,
  }) async {
    final payload = <String, dynamic>{
      'owner_response': ownerResponse,
      if (correctedAmount != null) 'corrected_amount': correctedAmount,
      'supporting_photo_provided': supportingPhotoProvided,
    };
    final res = await _apiClient.post<Map<String, dynamic>>(
      '/clarifications/$exchangeId/answer',
      data: payload,
      receiveTimeout: AppConfig.longReceiveTimeout,
    );
    return res.data ?? const <String, dynamic>{};
  }

  /// `GET /insight/weekly/{user_id}`
  Future<Map<String, dynamic>> getWeeklyInsight({
    required String userId,
  }) async {
    final res = await _apiClient.get<Map<String, dynamic>>(
      '/insight/weekly/$userId',
    );
    return res.data ?? const <String, dynamic>{};
  }

  /// `GET /receivables/{user_id}`
  Future<List<Map<String, dynamic>>> listReceivables({
    required String userId,
  }) async {
    final res = await _apiClient.get<List<dynamic>>('/receivables/$userId');
    final raw = res.data ?? const <dynamic>[];
    return raw.whereType<Map<String, dynamic>>().toList();
  }

  /// `POST /receivables/{receivable_id}/send-reminder`
  Future<Map<String, dynamic>> sendReceivableReminder({
    required String receivableId,
  }) async {
    final res = await _apiClient.post<Map<String, dynamic>>(
      '/receivables/$receivableId/send-reminder',
    );
    return res.data ?? const <String, dynamic>{};
  }

  /// `POST /receivables/{receivable_id}/file-samadhaan`
  Future<Map<String, dynamic>> fileSamadhaan({
    required String receivableId,
  }) async {
    final res = await _apiClient.post<Map<String, dynamic>>(
      '/receivables/$receivableId/file-samadhaan',
    );
    return res.data ?? const <String, dynamic>{};
  }

  /// `POST /lsp/query`
  Future<Map<String, dynamic>> queryLsp({
    required String userId,
    required String statedPurpose,
    double? requestedAmount,
    String? sessionId,
  }) async {
    final payload = <String, dynamic>{
      'user_id': userId,
      'stated_purpose': statedPurpose,
      if (requestedAmount != null) 'requested_amount': requestedAmount,
      if (sessionId != null && sessionId.isNotEmpty) 'session_id': sessionId,
    };
    final res = await _apiClient.post<Map<String, dynamic>>(
      '/lsp/query',
      data: payload,
      receiveTimeout: AppConfig.longReceiveTimeout,
    );
    return res.data ?? const <String, dynamic>{};
  }

  /// `GET /dossier/{user_id}/{scheme_code}`
  Future<Map<String, dynamic>> getDossier({
    required String userId,
    required String schemeCode,
    String statedPurpose = 'working capital or business growth',
    double? requestedAmount,
    String? sessionId,
  }) async {
    final res = await _apiClient.get<Map<String, dynamic>>(
      '/dossier/$userId/$schemeCode',
      queryParameters: <String, dynamic>{
        'stated_purpose': statedPurpose,
        if (requestedAmount != null) 'requested_amount': requestedAmount,
        if (sessionId != null && sessionId.isNotEmpty) 'session_id': sessionId,
      },
    );
    return res.data ?? const <String, dynamic>{};
  }

  /// `GET /schemes`
  Future<List<Map<String, dynamic>>> listSchemes() async {
    final res = await _apiClient.get<List<dynamic>>('/schemes');
    final raw = res.data ?? const <dynamic>[];
    return raw.whereType<Map<String, dynamic>>().toList();
  }
}
