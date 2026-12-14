import 'package:dio/dio.dart';
import '../storage/secure_token_storage.dart';

class CaseAlertItem {
  const CaseAlertItem({
    required this.alertId,
    required this.schemeId,
    required this.schemeVersion,
    required this.title,
    required this.deliveryStatus,
    required this.read,
  });

  final String alertId;
  final String schemeId;
  final String schemeVersion;
  final String title;
  final String deliveryStatus;
  final bool read;

  factory CaseAlertItem.fromJson(Map<String, dynamic> json) {
    return CaseAlertItem(
      alertId: json['alert_id'] as String? ?? '',
      schemeId: json['scheme_id'] as String? ?? '',
      schemeVersion: json['scheme_version'] as String? ?? '',
      title: json['title'] as String? ?? '',
      deliveryStatus: json['delivery_status'] as String? ?? 'QUEUED',
      read: json['read'] as bool? ?? false,
    );
  }
}

class CaseAlertsService {
  CaseAlertsService({
    required Dio dio,
    required SecureTokenStorage tokenStorage,
  })  : _dio = dio,
        _tokenStorage = tokenStorage;

  final Dio _dio;
  final SecureTokenStorage _tokenStorage;

  Future<List<CaseAlertItem>> fetchBusinessAlerts(String businessId) async {
    final token = await _tokenStorage.readAccessToken();
    final response = await _dio.get<Map<String, dynamic>>(
      '/api/v1/case/alerts/$businessId',
      options: Options(
        headers: token != null ? {'Authorization': 'Bearer $token'} : null,
      ),
    );
    final raw = response.data?['alerts'] as List<dynamic>? ?? const [];
    final seen = <String>{};
    final items = <CaseAlertItem>[];
    for (final entry in raw) {
      final item = CaseAlertItem.fromJson(entry as Map<String, dynamic>);
      if (item.alertId.isNotEmpty && seen.add(item.alertId)) {
        items.add(item);
      }
    }
    return items;
  }
}
