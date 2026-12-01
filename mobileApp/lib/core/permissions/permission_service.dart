import 'package:permission_handler/permission_handler.dart';

enum AppPermissionResult { granted, denied, permanentlyDenied }

/// Abstracts device runtime permissions for microphone and camera.
class PermissionService {
  Future<AppPermissionResult> requestMicrophone() async {
    return _request(Permission.microphone);
  }

  Future<AppPermissionResult> requestCamera() async {
    return _request(Permission.camera);
  }

  Future<bool> hasMicrophonePermission() async {
    try {
      return await Permission.microphone.isGranted;
    } catch (_) {
      return false;
    }
  }

  Future<bool> openDeviceSettings() async {
    try {
      return await openAppSettings();
    } catch (_) {
      return false;
    }
  }

  Future<AppPermissionResult> _request(Permission permission) async {
    try {
      final status = await permission.request();
      if (status.isGranted || status.isLimited) {
        return AppPermissionResult.granted;
      }
      if (status.isPermanentlyDenied || status.isRestricted) {
        return AppPermissionResult.permanentlyDenied;
      }
      return AppPermissionResult.denied;
    } catch (_) {
      // Graceful fallback on platforms/test environments without plugin channel.
      return AppPermissionResult.denied;
    }
  }
}
