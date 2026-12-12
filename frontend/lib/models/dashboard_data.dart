import 'insights.dart';

class SearchHistoryItem {
  final int id;
  final String query;
  final String mode;
  final int topK;
  final String inputType;
  final DateTime searchedAt;

  SearchHistoryItem({
    required this.id,
    required this.query,
    this.mode = 'lexical',
    this.topK = 10,
    this.inputType = 'single_line',
    required this.searchedAt,
  });

  factory SearchHistoryItem.fromJson(Map<String, dynamic> json) {
    return SearchHistoryItem(
      id: json['id'] as int? ?? 0,
      query: json['query'] as String? ?? '',
      mode: json['mode'] as String? ?? 'lexical',
      topK: json['top_k'] as int? ?? 10,
      inputType: json['input_type'] as String? ?? 'single_line',
      searchedAt: DateTime.tryParse(json['searched_at'].toString()) ?? DateTime.now(),
    );
  }
}

class DashboardData {
  final int totalPapers;
  final int totalSearches;
  final List<SearchHistoryItem> recentSearches;
  final ResearchInsights? insights;

  DashboardData({
    required this.totalPapers,
    required this.totalSearches,
    required this.recentSearches,
    this.insights,
  });

  factory DashboardData.fromJson(Map<String, dynamic> json) {
    var rawList = json['recent_searches'] as List<dynamic>? ?? [];
    List<SearchHistoryItem> parsedList = rawList
        .map((item) => SearchHistoryItem.fromJson(item as Map<String, dynamic>))
        .toList();

    ResearchInsights? parsedInsights;
    if (json.containsKey('insights') && json['insights'] != null) {
      try {
        parsedInsights = ResearchInsights.fromJson(json['insights'] as Map<String, dynamic>);
      } catch (_) {
        parsedInsights = null;
      }
    }

    return DashboardData(
      totalPapers: json['total_papers'] as int? ?? 0,
      totalSearches: json['total_searches'] as int? ?? 0,
      recentSearches: parsedList,
      insights: parsedInsights,
    );
  }
}
