import 'dart:convert';
import 'dart:typed_data';
import 'package:http/http.dart' as http;
import '../config/api_config.dart';
import '../models/dashboard_data.dart';
import '../models/insights.dart';
import '../models/paper.dart';
import '../models/search_result.dart';
import 'auth_service.dart';

class ApiException implements Exception {
  final String message;
  final int? statusCode;

  ApiException(this.message, [this.statusCode]);

  @override
  String toString() => message;
}

class ApiService {
  static const Duration timeoutDuration = Duration(seconds: 60);
  final AuthService _authService;
  final http.Client _client;

  ApiService({AuthService? authService, http.Client? client})
      : _authService = authService ?? AuthService(),
        _client = client ?? http.Client();

  Map<String, String> get _headers => {
    'Content-Type': 'application/json; charset=UTF-8',
    ..._authService.authHeaders,
  };

  /// Cleanly expires session only when backend explicitly rejected the refresh token (401),
  /// preserving stored credentials during transient network disconnections.
  Future<void> _handleSessionExpiration() async {
    if (_authService.lastRefreshStatusCode == 401 || _authService.refreshToken == null) {
      await _authService.logout();
    }
  }

  // Fetch Dashboard Summary Stats & History (Scoped to current authenticated user)
  Future<DashboardData> fetchDashboardData() async {
    try {
      var response = await _client
          .get(Uri.parse(ApiConfig.dashboardEndpoint), headers: _headers)
          .timeout(timeoutDuration);

      if (response.statusCode == 401) {
        final refreshed = await _authService.refreshTokens();
        if (refreshed) {
          response = await _client
              .get(Uri.parse(ApiConfig.dashboardEndpoint), headers: _headers)
              .timeout(timeoutDuration);
        }
      }

      if (response.statusCode == 200) {
        final Map<String, dynamic> data = jsonDecode(utf8.decode(response.bodyBytes));
        return DashboardData.fromJson(data);
      } else if (response.statusCode == 401) {
        await _handleSessionExpiration();
        throw ApiException('Your session has expired. Please sign in again.', 401);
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

  // Execute Paper Search (Authenticated; records query in user's search history)
  Future<SearchResultResponse> searchPapers(
    String query, {
    String inputType = 'single_line',
    int topK = 5,
    String mode = 'lexical',
  }) async {
    try {
      final body = jsonEncode({
        'query': query.trim(),
        'input_type': inputType,
        'top_k': topK,
        'mode': mode,
      });

      var response = await _client
          .post(
            Uri.parse(ApiConfig.searchEndpoint),
            headers: _headers,
            body: body,
          )
          .timeout(timeoutDuration);

      if (response.statusCode == 401) {
        final refreshed = await _authService.refreshTokens();
        if (refreshed) {
          response = await _client
              .post(
                Uri.parse(ApiConfig.searchEndpoint),
                headers: _headers,
                body: body,
              )
              .timeout(timeoutDuration);
        }
      }

      if (response.statusCode == 200) {
        final Map<String, dynamic> data = jsonDecode(utf8.decode(response.bodyBytes));
        return SearchResultResponse.fromJson(data);
      } else if (response.statusCode == 401) {
        await _handleSessionExpiration();
        throw ApiException('Your session has expired. Please sign in again.', 401);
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

  // Execute Federated Paper Search (Local Hybrid + OpenAlex Live + Reranker)
  Future<SearchResultResponse> searchFederated(
    String query, {
    int limit = 5,
  }) async {
    try {
      final body = jsonEncode({
        'query': query.trim(),
        'limit': limit,
      });

      var response = await _client
          .post(
            Uri.parse(ApiConfig.federatedSearchEndpoint),
            headers: _headers,
            body: body,
          )
          .timeout(timeoutDuration);

      if (response.statusCode == 401) {
        final refreshed = await _authService.refreshTokens();
        if (refreshed) {
          response = await _client
              .post(
                Uri.parse(ApiConfig.federatedSearchEndpoint),
                headers: _headers,
                body: body,
              )
              .timeout(timeoutDuration);
        }
      }

      if (response.statusCode == 200) {
        final Map<String, dynamic> data = jsonDecode(utf8.decode(response.bodyBytes));
        return SearchResultResponse.fromFederatedJson(data);
      } else if (response.statusCode == 401) {
        await _handleSessionExpiration();
        throw ApiException('Your session has expired. Please sign in again.', 401);
      } else if (response.statusCode == 502) {
        throw ApiException(
          'Both local retrieval and OpenAlex live search are currently unavailable. Please try again shortly.',
          502,
        );
      } else {
        String errorMsg = 'Federated search failed (${response.statusCode})';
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
      throw ApiException('Federated search failed: $e');
    }
  }

  // Fetch Multiple Papers from Corpus
  Future<List<Paper>> fetchPapers({int limit = 10}) async {
    try {
      final uri = Uri.parse(ApiConfig.papersEndpoint).replace(
        queryParameters: {'limit': limit.toString()},
      );
      var response = await _client.get(uri, headers: _headers).timeout(timeoutDuration);

      if (response.statusCode == 401) {
        final refreshed = await _authService.refreshTokens();
        if (refreshed) {
          response = await _client.get(uri, headers: _headers).timeout(timeoutDuration);
        }
      }

      if (response.statusCode == 200) {
        final List<dynamic> rawList = jsonDecode(utf8.decode(response.bodyBytes));
        return rawList.map((item) => Paper.fromJson(item as Map<String, dynamic>)).toList();
      } else if (response.statusCode == 401) {
        await _handleSessionExpiration();
        throw ApiException('Your session has expired. Please sign in again.', 401);
      } else {
        throw ApiException(
          'Failed to load papers (Server returned ${response.statusCode})',
          response.statusCode,
        );
      }
    } catch (e) {
      if (e is ApiException) rethrow;
      throw ApiException('Unable to fetch papers: $e');
    }
  }

  // Fetch Single Paper Details (Authenticated)
  Future<Paper> fetchPaperDetails(int paperId) async {
    try {
      var response = await _client
          .get(Uri.parse(ApiConfig.paperDetailsEndpoint(paperId)), headers: _headers)
          .timeout(timeoutDuration);

      if (response.statusCode == 401) {
        final refreshed = await _authService.refreshTokens();
        if (refreshed) {
          response = await _client
              .get(Uri.parse(ApiConfig.paperDetailsEndpoint(paperId)), headers: _headers)
              .timeout(timeoutDuration);
        }
      }

      if (response.statusCode == 200) {
        final Map<String, dynamic> data = jsonDecode(utf8.decode(response.bodyBytes));
        return Paper.fromJson(data);
      } else if (response.statusCode == 404) {
        throw ApiException('Paper with ID $paperId was not found.', 404);
      } else if (response.statusCode == 401) {
        await _handleSessionExpiration();
        throw ApiException('Your session has expired. Please sign in again.', 401);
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

  // Fetch Research Insights (Trends, Gaps, Methods, Limitations)
  Future<ResearchInsights> fetchResearchInsights({bool forceRefresh = false}) async {
    try {
      final uri = Uri.parse(ApiConfig.dashboardInsightsEndpoint).replace(
        queryParameters: forceRefresh ? {'force_refresh': 'true'} : null,
      );

      var response = await _client.get(uri, headers: _headers).timeout(timeoutDuration);

      if (response.statusCode == 401) {
        final refreshed = await _authService.refreshTokens();
        if (refreshed) {
          response = await _client.get(uri, headers: _headers).timeout(timeoutDuration);
        }
      }

      if (response.statusCode == 200) {
        final Map<String, dynamic> data = jsonDecode(utf8.decode(response.bodyBytes));
        return ResearchInsights.fromJson(data);
      } else if (response.statusCode == 401) {
        await _handleSessionExpiration();
        throw ApiException('Your session has expired. Please sign in again.', 401);
      } else {
        throw ApiException(
          'Failed to load research insights (Server returned ${response.statusCode})',
          response.statusCode,
        );
      }
    } catch (e) {
      if (e is ApiException) rethrow;
      throw ApiException('Unable to fetch research insights: $e');
    }
  }

  // Fetch all unique corpus supporting papers for a selected technology/method
  Future<List<SupportingPaperRef>> fetchTechnologySupportingPapers(String techId) async {
    try {
      final uri = Uri.parse(ApiConfig.technologySupportingPapersEndpoint(techId));
      var response = await _client.get(uri, headers: _headers).timeout(timeoutDuration);

      if (response.statusCode == 401) {
        final refreshed = await _authService.refreshTokens();
        if (refreshed) {
          response = await _client.get(uri, headers: _headers).timeout(timeoutDuration);
        }
      }

      if (response.statusCode == 200) {
        final Map<String, dynamic> data = jsonDecode(utf8.decode(response.bodyBytes));
        final rawPapers = data['papers'] as List<dynamic>? ?? [];
        return rawPapers
            .map((p) => SupportingPaperRef.fromJson(p as Map<String, dynamic>))
            .toList();
      } else if (response.statusCode == 404) {
        throw ApiException('Supporting papers for "$techId" were not found.', 404);
      } else if (response.statusCode == 401) {
        await _handleSessionExpiration();
        throw ApiException('Your session has expired. Please sign in again.', 401);
      } else {
        throw ApiException(
          'Failed to load supporting papers (Server returned ${response.statusCode})',
          response.statusCode,
        );
      }
    } catch (e) {
      if (e is ApiException) rethrow;
      throw ApiException('Unable to fetch supporting papers: $e');
    }
  }

  // Execute PDF-Based Research Search (Temporary multipart upload; never persisted)
  Future<SearchResultResponse> searchByPdf({
    required Uint8List pdfBytes,
    required String filename,
    String mode = 'federated',
    int topK = 15,
  }) async {
    Future<http.Response> sendMultipart() async {
      final request = http.MultipartRequest(
        'POST',
        Uri.parse(ApiConfig.pdfSearchEndpoint),
      );
      request.headers.addAll(_authService.authHeaders);
      request.fields['mode'] = mode;
      request.fields['top_k'] = topK.toString();
      request.files.add(
        http.MultipartFile.fromBytes(
          'file',
          pdfBytes,
          filename: filename,
        ),
      );
      final streamed = await _client.send(request).timeout(timeoutDuration);
      return http.Response.fromStream(streamed);
    }

    try {
      var response = await sendMultipart();

      if (response.statusCode == 401) {
        final refreshed = await _authService.refreshTokens();
        if (refreshed) {
          response = await sendMultipart();
        }
      }

      if (response.statusCode == 200) {
        final Map<String, dynamic> data = jsonDecode(utf8.decode(response.bodyBytes));
        return SearchResultResponse.fromPdfJson(data);
      } else if (response.statusCode == 401) {
        await _handleSessionExpiration();
        throw ApiException('Your session has expired. Please sign in again.', 401);
      } else {
        String errorMsg = 'PDF search failed (${response.statusCode})';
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
      throw ApiException('PDF search failed: $e');
    }
  }
}
