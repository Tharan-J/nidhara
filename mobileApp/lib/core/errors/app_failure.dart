/// Typed failure hierarchy mapped from network, storage, permission, or validation errors.
sealed class AppFailure implements Exception {
  const AppFailure(this.message, {this.code});

  final String message;
  final String? code;

  @override
  String toString() => 'AppFailure($code): $message';
}

final class NetworkFailure extends AppFailure {
  const NetworkFailure(super.message, {super.code});
}

final class TimeoutFailure extends AppFailure {
  const TimeoutFailure(super.message, {super.code});
}

final class OfflineFailure extends AppFailure {
  const OfflineFailure(super.message, {super.code});
}

final class UnauthorizedFailure extends AppFailure {
  const UnauthorizedFailure(super.message, {super.code});
}

final class ValidationFailure extends AppFailure {
  const ValidationFailure(super.message, {super.code});
}

final class PermissionDeniedFailure extends AppFailure {
  const PermissionDeniedFailure(
    super.message, {
    super.code,
    this.isPermanentlyDenied = false,
  });

  final bool isPermanentlyDenied;
}

final class ServerFailure extends AppFailure {
  const ServerFailure(super.message, {super.code, this.statusCode});

  final int? statusCode;
}

final class UnknownFailure extends AppFailure {
  const UnknownFailure(super.message, {super.code});
}
