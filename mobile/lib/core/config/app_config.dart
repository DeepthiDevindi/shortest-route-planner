class AppConfig {
  const AppConfig({required this.backendBaseUrl, required this.requestTimeout});

  final String backendBaseUrl;
  final Duration requestTimeout;

  static const appName = 'Shortest Route Planner';

  static AppConfig fromEnvironment() {
    const configuredUrl = String.fromEnvironment(
      'BACKEND_BASE_URL',
      defaultValue: '',
    );
    final baseUrl = configuredUrl.isNotEmpty
        ? configuredUrl
        : 'http://10.0.2.2:8080';
    return AppConfig(
      backendBaseUrl: baseUrl,
      requestTimeout: const Duration(seconds: 5),
    );
  }
}
