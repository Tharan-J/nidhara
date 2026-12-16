/// Explicit operating mode for NIDHARA.
///
/// - [AppMode.live]: Connects to the FastAPI backend via Dio. Never falls back to mock data.
/// - [AppMode.mock]: Uses local mock repositories and mock data. Never makes backend requests.
enum AppMode {
  live,
  mock;

  bool get isLive => this == AppMode.live;
  bool get isMock => this == AppMode.mock;

  static AppMode fromStorage(String? value) {
    if (value == 'mock') return AppMode.mock;
    return AppMode.live;
  }
}
