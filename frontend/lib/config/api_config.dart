class ApiConfig {
  // Configurable base URL for local development (supports Android emulator, Web, Desktop)
  static const String baseUrl = 'http://127.0.0.1:8000';

  static const String dashboardEndpoint = '$baseUrl/api/dashboard';
  static const String searchEndpoint = '$baseUrl/api/search';
  static String paperDetailsEndpoint(int id) => '$baseUrl/api/papers/$id';
}
