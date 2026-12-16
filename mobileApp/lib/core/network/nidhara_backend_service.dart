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
    String? ownerName,
    String? ownerGender,
    String? preferredLanguage,
    String? phone,
    String? address,
    String category = 'General',
    String constitution = 'Proprietorship',
    String? dateOfEstablishment,
    String? panNumber,
    String? udyamNumber,
    double? annualTurnoverInr,
  }) async {
    final payload = <String, dynamic>{
      if (userId != null && userId.isNotEmpty) 'user_id': userId,
      'name': name.trim(),
      'sector': sector.trim(),
      if (ownerName != null && ownerName.trim().isNotEmpty)
        'owner_name': ownerName.trim(),
      if (ownerGender != null && ownerGender.trim().isNotEmpty)
        'owner_gender': ownerGender.trim(),
      if (preferredLanguage != null && preferredLanguage.trim().isNotEmpty)
        'preferred_language': preferredLanguage.trim(),
      if (phone != null && phone.trim().isNotEmpty) 'phone': phone.trim(),
      if (address != null && address.trim().isNotEmpty)
        'address': address.trim(),
      'category': category,
      'constitution': constitution,
      if (dateOfEstablishment != null && dateOfEstablishment.trim().isNotEmpty)
        'date_of_establishment': dateOfEstablishment.trim(),
      if (panNumber != null && panNumber.trim().isNotEmpty)
        'pan_number': panNumber.trim(),
      if (udyamNumber != null && udyamNumber.trim().isNotEmpty)
        'udyam_number': udyamNumber.trim(),
      if (annualTurnoverInr != null) 'annual_turnover_inr': annualTurnoverInr,
    };
    final res = await _apiClient.post<Map<String, dynamic>>(
      '/business',
      data: payload,
    );
    return res.data ?? const <String, dynamic>{};
  }

  /// `GET /business/{user_id}`
  Future<Map<String, dynamic>> getBusiness({required String userId}) async {
    final res = await _apiClient.get<Map<String, dynamic>>('/business/$userId');
    return res.data ?? const <String, dynamic>{};
  }

  /// `PATCH /business/{user_id}`
  Future<Map<String, dynamic>> updateBusiness({
    required String userId,
    Map<String, dynamic> updates = const <String, dynamic>{},
  }) async {
    final res = await _apiClient.patch<Map<String, dynamic>>(
      '/business/$userId',
      data: updates,
    );
    return res.data ?? const <String, dynamic>{};
  }

  /// `GET /checklist/{user_id}`
  Future<Map<String, dynamic>> getChecklist({required String userId}) async {
    final res = await _apiClient.get<Map<String, dynamic>>(
      '/checklist/$userId',
    );
    return res.data ?? const <String, dynamic>{};
  }

  /// `PATCH /checklist/{user_id}`
  Future<Map<String, dynamic>> updateChecklist({
    required String userId,
    required Map<String, dynamic> updates,
  }) async {
    final res = await _apiClient.patch<Map<String, dynamic>>(
      '/checklist/$userId',
      data: updates,
    );
    return res.data ?? const <String, dynamic>{};
  }

  /// `POST /documents/upload` (`multipart/form-data`, deferred processing)
  Future<Map<String, dynamic>> uploadDocument({
    required String userId,
    required List<int> bytes,
    required String filename,
    String? caption,
    ProgressCallback? onSendProgress,
    CancelToken? cancelToken,
  }) async {
    final formData = FormData.fromMap(<String, dynamic>{
      'user_id': userId,
      'file': MultipartFile.fromBytes(bytes, filename: filename),
      if (caption != null && caption.trim().isNotEmpty)
        'caption': caption.trim(),
    });
    final res = await _apiClient.postMultipart<Map<String, dynamic>>(
      '/documents/upload',
      formData: formData,
      onSendProgress: onSendProgress,
      cancelToken: cancelToken,
    );
    return res.data ?? const <String, dynamic>{};
  }

  /// `GET /documents/{user_id}`
  Future<List<Map<String, dynamic>>> listDocuments({
    required String userId,
  }) async {
    final res = await _apiClient.get<Map<String, dynamic>>(
      '/documents/$userId',
    );
    final raw = (res.data ?? const <String, dynamic>{})['documents'];
    if (raw is List) {
      return raw.whereType<Map<String, dynamic>>().toList();
    }
    return const <Map<String, dynamic>>[];
  }

  /// `POST /collection/{user_id}/complete`
  Future<Map<String, dynamic>> completeCollection({
    required String userId,
  }) async {
    final res = await _apiClient.post<Map<String, dynamic>>(
      '/collection/$userId/complete',
      receiveTimeout: AppConfig.longReceiveTimeout,
    );
    return res.data ?? const <String, dynamic>{};
  }

  /// `POST /conversations/message`
  Future<Map<String, dynamic>> sendConversationMessage({
    required String userId,
    required String text,
    String? conversationId,
    String languageCode = 'en',
    String? idempotencyKey,
    bool wantTts = false,
  }) async {
    final payload = <String, dynamic>{
      'user_id': userId,
      'text': text,
      if (conversationId != null && conversationId.isNotEmpty)
        'conversation_id': conversationId,
      'language_code': languageCode,
      if (idempotencyKey != null && idempotencyKey.isNotEmpty)
        'idempotency_key': idempotencyKey,
      'want_tts': wantTts,
    };
    final res = await _apiClient.post<Map<String, dynamic>>(
      '/conversations/message',
      data: payload,
      receiveTimeout: AppConfig.longReceiveTimeout,
    );
    return res.data ?? const <String, dynamic>{};
  }

  /// `GET /conversations/{conversation_id}`
  Future<Map<String, dynamic>> getConversation({
    required String conversationId,
  }) async {
    final res = await _apiClient.get<Map<String, dynamic>>(
      '/conversations/$conversationId',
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

  /// `GET /bi/{user_id}`
  Future<Map<String, dynamic>> getBusinessIntelligence({
    required String userId,
    String? period,
    String? startDate,
    String? endDate,
    String? tier,
    String? query,
  }) async {
    final res = await _apiClient.get<Map<String, dynamic>>(
      '/bi/$userId',
      queryParameters: <String, dynamic>{
        if (period != null && period.isNotEmpty) 'period': period,
        if (startDate != null && startDate.isNotEmpty) 'start_date': startDate,
        if (endDate != null && endDate.isNotEmpty) 'end_date': endDate,
        if (tier != null && tier.isNotEmpty) 'tier': tier,
        if (query != null && query.isNotEmpty) 'query': query,
      },
    );
    return res.data ?? const <String, dynamic>{};
  }

  /// `GET /bi/{user_id}/revenue`
  Future<Map<String, dynamic>> getBiRevenue({
    required String userId,
    String? period,
    String? tier,
  }) async {
    final res = await _apiClient.get<Map<String, dynamic>>(
      '/bi/$userId/revenue',
      queryParameters: <String, dynamic>{
        if (period != null && period.isNotEmpty) 'period': period,
        if (tier != null && tier.isNotEmpty) 'tier': tier,
      },
    );
    return res.data ?? const <String, dynamic>{};
  }

  /// `GET /bi/{user_id}/expenses`
  Future<Map<String, dynamic>> getBiExpenses({
    required String userId,
    String? period,
    String? tier,
  }) async {
    final res = await _apiClient.get<Map<String, dynamic>>(
      '/bi/$userId/expenses',
      queryParameters: <String, dynamic>{
        if (period != null && period.isNotEmpty) 'period': period,
        if (tier != null && tier.isNotEmpty) 'tier': tier,
      },
    );
    return res.data ?? const <String, dynamic>{};
  }

  /// `GET /bi/{user_id}/profit`
  Future<Map<String, dynamic>> getBiProfit({
    required String userId,
    String? period,
    String? tier,
  }) async {
    final res = await _apiClient.get<Map<String, dynamic>>(
      '/bi/$userId/profit',
      queryParameters: <String, dynamic>{
        if (period != null && period.isNotEmpty) 'period': period,
        if (tier != null && tier.isNotEmpty) 'tier': tier,
      },
    );
    return res.data ?? const <String, dynamic>{};
  }

  /// `GET /bi/{user_id}/receivables`
  Future<Map<String, dynamic>> getBiReceivables({
    required String userId,
  }) async {
    final res = await _apiClient.get<Map<String, dynamic>>(
      '/bi/$userId/receivables',
    );
    return res.data ?? const <String, dynamic>{};
  }

  /// `GET /bi/{user_id}/charts`
  Future<Map<String, dynamic>> getBiCharts({
    required String userId,
    String? period,
    String? tier,
  }) async {
    final res = await _apiClient.get<Map<String, dynamic>>(
      '/bi/$userId/charts',
      queryParameters: <String, dynamic>{
        if (period != null && period.isNotEmpty) 'period': period,
        if (tier != null && tier.isNotEmpty) 'tier': tier,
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
