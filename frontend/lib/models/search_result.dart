import 'paper.dart';

class SearchResultResponse {
  final String query;
  final String inputType;
  final String mode;
  final int resultCount;
  final int topK;
  final List<Paper> papers;

  SearchResultResponse({
    required this.query,
    this.inputType = 'single_line',
    this.mode = 'lexical',
    required this.resultCount,
    required this.topK,
    required this.papers,
  });

  factory SearchResultResponse.fromJson(Map<String, dynamic> json) {
    var rawPapers = json['papers'] as List<dynamic>? ?? [];
    List<Paper> parsedPapers = rawPapers
        .map((p) => Paper.fromJson(p as Map<String, dynamic>))
        .toList();

    return SearchResultResponse(
      query: json['query'] as String? ?? '',
      inputType: json['input_type'] as String? ?? 'single_line',
      mode: json['mode'] as String? ?? 'lexical',
      resultCount: json['result_count'] as int? ?? 0,
      topK: json['top_k'] as int? ?? 5,
      papers: parsedPapers,
    );
  }
}
