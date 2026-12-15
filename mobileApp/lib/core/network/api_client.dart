import 'dart:io';

import 'package:dio/dio.dart';

import '../config/app_config.dart';
import '../errors/app_failure.dart';
import '../logging/app_logger.dart';
import '../storage/secure_token_storage.dart';

/// Centralized HTTP client built on Dio with auth injection,
/// redacted logging, request cancellation, idempotent write headers,
/// and centralized [AppFailure] mapping.
class ApiClient {
  ApiClient({
    required SecureTokenStorage tokenStorage,
    Dio? dio,
    String? baseUrl,
  }) : _tokenStorage = tokenStorage,
       _dio =
           dio ??
           Dio(
             BaseOptions(
               baseUrl: baseUrl ?? AppConfig.apiBaseUrl,
               connectTimeout: AppConfig.connectTimeout,
               receiveTimeout: AppConfig.receiveTimeout,
               headers: const <String, String>{
                 'Accept': 'application/json',
                 'Content-Type': 'application/json',
               },
             ),
           ) {
    _dio.interceptors.add(
      InterceptorsWrapper(
        onRequest: (options, handler) async {
          final token = await _tokenStorage.readAccessToken();
          if (token != null && token.isNotEmpty) {
            options.headers['Authorization'] = 'Bearer $token';
          }
          if (AppConfig.devSubjectId.isNotEmpty) {
            options.headers['X-Nidhara-Subject'] = AppConfig.devSubjectId;
          }
          if (AppConfig.devRole.isNotEmpty) {
            options.headers['X-Nidhara-Role'] = AppConfig.devRole;
          }
          if (AppConfig.devBusinessIds.isNotEmpty) {
            options.headers['X-Nidhara-Business-Ids'] =
                AppConfig.devBusinessIds;
          }
          AppLogger.info('API', '${options.method} ${options.path}');
          handler.next(options);
        },
        onError: (error, handler) {
          AppLogger.warn(
            'API',
            'Request error on ${error.requestOptions.path}: ${error.type.name}',
          );
          handler.next(error);
        },
      ),
    );
  }

  final Dio _dio;
  final SecureTokenStorage _tokenStorage;

  bool get isConfigured => _dio.options.baseUrl.trim().isNotEmpty;

  Future<Response<T>> get<T>(
    String path, {
    Map<String, dynamic>? queryParameters,
    CancelToken? cancelToken,
    int maxRetries = 1,
  }) async {
    int attempt = 0;
    while (true) {
      try {
        return await _dio.get<T>(
          path,
          queryParameters: queryParameters,
          cancelToken: cancelToken,
        );
      } on DioException catch (e) {
        final retryable =
            e.type == DioExceptionType.connectionTimeout ||
            e.type == DioExceptionType.receiveTimeout;
        if (retryable &&
            attempt < maxRetries &&
            !(cancelToken?.isCancelled ?? false)) {
          attempt++;
          continue;
        }
        throw mapDioException(e);
      }
    }
  }

  Future<Response<T>> post<T>(
    String path, {
    Object? data,
    String? idempotencyKey,
    CancelToken? cancelToken,
    Duration? receiveTimeout,
  }) async {
    try {
      return await _dio.post<T>(
        path,
        data: data,
        cancelToken: cancelToken,
        options: Options(
          receiveTimeout: receiveTimeout,
          headers: idempotencyKey == null
              ? null
              : <String, String>{'X-Idempotency-Key': idempotencyKey},
        ),
      );
    } on DioException catch (e) {
      throw mapDioException(e);
    }
  }

  Future<Response<T>> patch<T>(
    String path, {
    Object? data,
    CancelToken? cancelToken,
    Duration? receiveTimeout,
  }) async {
    try {
      return await _dio.patch<T>(
        path,
        data: data,
        cancelToken: cancelToken,
        options: receiveTimeout == null
            ? null
            : Options(receiveTimeout: receiveTimeout),
      );
    } on DioException catch (e) {
      throw mapDioException(e);
    }
  }

  Future<Response<T>> postMultipart<T>(
    String path, {
    required FormData formData,
    CancelToken? cancelToken,
    ProgressCallback? onSendProgress,
    Duration? receiveTimeout,
  }) async {
    try {
      return await _dio.post<T>(
        path,
        data: formData,
        cancelToken: cancelToken,
        onSendProgress: onSendProgress,
        options: Options(
          contentType: 'multipart/form-data',
          receiveTimeout: receiveTimeout ?? AppConfig.longReceiveTimeout,
        ),
      );
    } on DioException catch (e) {
      throw mapDioException(e);
    }
  }

  Future<Response<List<int>>> getBytes(
    String path, {
    Map<String, dynamic>? queryParameters,
    CancelToken? cancelToken,
    Duration? receiveTimeout,
  }) async {
    try {
      return await _dio.get<List<int>>(
        path,
        queryParameters: queryParameters,
        cancelToken: cancelToken,
        options: Options(
          responseType: ResponseType.bytes,
          receiveTimeout: receiveTimeout ?? AppConfig.longReceiveTimeout,
        ),
      );
    } on DioException catch (e) {
      throw mapDioException(e);
    }
  }

  static AppFailure mapDioException(DioException error) {
    switch (error.type) {
      case DioExceptionType.connectionTimeout:
      case DioExceptionType.sendTimeout:
      case DioExceptionType.receiveTimeout:
      case DioExceptionType.transformTimeout:
        return const TimeoutFailure(
          'Request timed out. Please check your connection and try again.',
          code: 'TIMEOUT',
        );
      case DioExceptionType.connectionError:
        if (error.error is SocketException) {
          return const OfflineFailure(
            'You appear to be offline. Changes stay saved on your device.',
            code: 'OFFLINE',
          );
        }
        return const NetworkFailure(
          'Could not connect to NIDHARA server.',
          code: 'CONNECTION_ERROR',
        );
      case DioExceptionType.badResponse:
        final status = error.response?.statusCode;
        if (status == 401 || status == 403) {
          return const UnauthorizedFailure(
            'Your session has expired. Please sign in again.',
            code: 'UNAUTHORIZED',
          );
        }
        return ServerFailure(
          'Server could not complete the request.',
          code: 'SERVER_ERROR',
          statusCode: status,
        );
      case DioExceptionType.cancel:
        return const NetworkFailure('Request cancelled.', code: 'CANCELLED');
      case DioExceptionType.badCertificate:
      case DioExceptionType.unknown:
        return const UnknownFailure(
          'An unexpected communication error occurred.',
          code: 'UNKNOWN',
        );
    }
  }
}
