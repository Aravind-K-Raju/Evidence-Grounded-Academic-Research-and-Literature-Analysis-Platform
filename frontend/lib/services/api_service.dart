import 'dart:convert';
import 'package:http/http.dart' as http;
import '../config/api_config.dart';
import '../models/dashboard_data.dart';
import '../models/paper.dart';
import '../models/search_result.dart';

class ApiException implements Exception {
  final String message;
  final int? statusCode;

  ApiException(this.message, [this.statusCode]);

  @override
  String toString() => message;
}

class ApiService {
  static const Duration timeoutDuration = Duration(seconds: 10);

  // Fetch Dashboard Summary Stats & History
  Future<DashboardData> fetchDashboardData() async {
    try {
      final response = await http
          .get(Uri.parse(ApiConfig.dashboardEndpoint))
          .timeout(timeoutDuration);

      if (response.statusCode == 200) {
        final Map<String, dynamic> data = jsonDecode(utf8.decode(response.bodyBytes));
        return DashboardData.fromJson(data);
      } else {
        throw ApiException(
          'Failed to load dashboard data (Server returned ${response.statusCode})',
          response.statusCode,
        );
      }
    } catch (e) {
      if (e is ApiException) rethrow;
      throw ApiException('Unable to reach backend server. Please verify FastAPI is running at ${ApiConfig.baseUrl}.');
    }
  }

  // Execute Paper Search (supporting single_line/paragraph input_type and lexical/semantic mode)
  Future<SearchResultResponse> searchPapers(
    String query, {
    String inputType = 'single_line',
    int topK = 5,
    String mode = 'lexical',
  }) async {
    try {
      final response = await http
          .post(
            Uri.parse(ApiConfig.searchEndpoint),
            headers: {'Content-Type': 'application/json; charset=UTF-8'},
            body: jsonEncode({
              'query': query.trim(),
              'input_type': inputType,
              'top_k': topK,
              'mode': mode,
            }),
          )
          .timeout(timeoutDuration);

      if (response.statusCode == 200) {
        final Map<String, dynamic> data = jsonDecode(utf8.decode(response.bodyBytes));
        return SearchResultResponse.fromJson(data);
      } else {
        String errorMsg = 'Search request failed (${response.statusCode})';
        try {
          final errBody = jsonDecode(utf8.decode(response.bodyBytes));
          if (errBody is Map && errBody.containsKey('detail')) {
            errorMsg = errBody['detail'].toString();
          }
        } catch (_) {}
        throw ApiException(errorMsg, response.statusCode);
      }
    } catch (e) {
      if (e is ApiException) rethrow;
      throw ApiException('Search failed: $e');
    }
  }

  // Fetch Single Paper Details
  Future<Paper> fetchPaperDetails(int paperId) async {
    try {
      final response = await http
          .get(Uri.parse(ApiConfig.paperDetailsEndpoint(paperId)))
          .timeout(timeoutDuration);

      if (response.statusCode == 200) {
        final Map<String, dynamic> data = jsonDecode(utf8.decode(response.bodyBytes));
        return Paper.fromJson(data);
      } else if (response.statusCode == 404) {
        throw ApiException('Paper with ID $paperId was not found.', 404);
      } else {
        throw ApiException(
          'Failed to load paper details (Server returned ${response.statusCode})',
          response.statusCode,
        );
      }
    } catch (e) {
      if (e is ApiException) rethrow;
      throw ApiException('Unable to fetch paper details: $e');
    }
  }
}
