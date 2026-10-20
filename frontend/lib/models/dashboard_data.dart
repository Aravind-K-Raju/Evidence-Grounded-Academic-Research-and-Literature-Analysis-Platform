class SearchHistoryItem {
  final int id;
  final String query;
  final DateTime searchedAt;

  SearchHistoryItem({
    required this.id,
    required this.query,
    required this.searchedAt,
  });

  factory SearchHistoryItem.fromJson(Map<String, dynamic> json) {
    return SearchHistoryItem(
      id: json['id'] as int,
      query: json['query'] as String? ?? '',
      searchedAt: DateTime.tryParse(json['searched_at'].toString()) ?? DateTime.now(),
    );
  }
}

class DashboardData {
  final int totalPapers;
  final int totalSearches;
  final List<SearchHistoryItem> recentSearches;

  DashboardData({
    required this.totalPapers,
    required this.totalSearches,
    required this.recentSearches,
  });

  factory DashboardData.fromJson(Map<String, dynamic> json) {
    var rawList = json['recent_searches'] as List<dynamic>? ?? [];
    List<SearchHistoryItem> parsedList = rawList
        .map((item) => SearchHistoryItem.fromJson(item as Map<String, dynamic>))
        .toList();

    return DashboardData(
      totalPapers: json['total_papers'] as int? ?? 0,
      totalSearches: json['total_searches'] as int? ?? 0,
      recentSearches: parsedList,
    );
  }
}
