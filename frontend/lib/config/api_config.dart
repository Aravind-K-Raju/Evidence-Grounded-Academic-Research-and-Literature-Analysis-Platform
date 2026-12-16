class ApiConfig {
  // Configurable base URL for local development (supports Android emulator, Web, Desktop)
  static const String baseUrl = 'http://127.0.0.1:8000';

  static const String dashboardEndpoint = '$baseUrl/api/dashboard';
  static const String dashboardInsightsEndpoint = '$baseUrl/api/dashboard/insights';
  static String technologySupportingPapersEndpoint(String techId) =>
      '$dashboardInsightsEndpoint/technologies/${Uri.encodeComponent(techId)}/papers';
  static const String searchEndpoint = '$baseUrl/api/search';
  static const String federatedSearchEndpoint = '$baseUrl/api/search/federated';
  static const String pdfSearchEndpoint = '$baseUrl/api/search/pdf';
  static const String papersEndpoint = '$baseUrl/api/papers';
  static String paperDetailsEndpoint(int id) => '$baseUrl/api/papers/$id';

  // Auth endpoints
  static const String authRegisterEndpoint = '$baseUrl/api/auth/register';
  static const String authLoginEndpoint = '$baseUrl/api/auth/login';
  static const String authMeEndpoint = '$baseUrl/api/auth/me';
  static const String authRefreshEndpoint = '$baseUrl/api/auth/refresh';
  static const String authLogoutEndpoint = '$baseUrl/api/auth/logout';
}
