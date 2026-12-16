import 'paper.dart';

class SearchResultResponse {
  final String query;
  final String inputType;
  final String mode;
  final int resultCount;
  final int topK;
  final List<Paper> papers;
  // Federated Search metadata
  final List<String> sourcesSearched;
  final int localCount;
  final int openalexCount;
  final int deduplicatedCount;
  final List<String> warnings;
  // PDF query preparation metadata (temporary search input)
  final String? researchTopic;
  final String? researchProblem;
  final String? preparationMethod;
  final String? fallbackReason;
  final String? sourceFilename;
  final int? extractedPageCount;

  SearchResultResponse({
    required this.query,
    this.inputType = 'single_line',
    this.mode = 'lexical',
    required this.resultCount,
    required this.topK,
    required this.papers,
    this.sourcesSearched = const [],
    this.localCount = 0,
    this.openalexCount = 0,
    this.deduplicatedCount = 0,
    this.warnings = const [],
    this.researchTopic,
    this.researchProblem,
    this.preparationMethod,
    this.fallbackReason,
    this.sourceFilename,
    this.extractedPageCount,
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

  factory SearchResultResponse.fromFederatedJson(Map<String, dynamic> json) {
    var rawPapers = json['papers'] as List<dynamic>? ?? [];
    List<Paper> parsedPapers = rawPapers
        .map((p) => Paper.fromFederatedJson(p as Map<String, dynamic>))
        .toList();

    var rawSources = json['sources_searched'] as List<dynamic>? ?? [];
    var rawWarnings = json['warnings'] as List<dynamic>? ?? [];

    return SearchResultResponse(
      query: json['query'] as String? ?? '',
      inputType: 'single_line',
      mode: 'federated',
      resultCount: json['result_count'] as int? ?? 0,
      topK: json['limit'] as int? ?? 15,
      papers: parsedPapers,
      sourcesSearched: rawSources.map((s) => s.toString()).toList(),
      localCount: json['local_count'] as int? ?? 0,
      openalexCount: json['openalex_count'] as int? ?? 0,
      deduplicatedCount: json['deduplicated_count'] as int? ?? 0,
      warnings: rawWarnings.map((w) => w.toString()).toList(),
    );
  }

  factory SearchResultResponse.fromPdfJson(Map<String, dynamic> json) {
    var rawPapers = json['papers'] as List<dynamic>? ?? [];
    List<Paper> parsedPapers = rawPapers
        .map((p) => Paper.fromFederatedJson(p as Map<String, dynamic>))
        .toList();

    var rawSources = json['sources_searched'] as List<dynamic>? ?? [];
    var rawWarnings = json['warnings'] as List<dynamic>? ?? [];
    final fallbackReason = json['fallback_reason'] as String?;

    return SearchResultResponse(
      query: json['query'] as String? ?? json['prepared_query'] as String? ?? '',
      inputType: json['input_type'] as String? ?? 'pdf',
      mode: json['mode'] as String? ?? 'federated',
      resultCount: json['result_count'] as int? ?? 0,
      topK: json['top_k'] as int? ?? 15,
      papers: parsedPapers,
      sourcesSearched: rawSources.map((s) => s.toString()).toList(),
      localCount: json['local_count'] as int? ?? 0,
      openalexCount: json['openalex_count'] as int? ?? 0,
      deduplicatedCount: json['deduplicated_count'] as int? ?? 0,
      warnings: [
        ...rawWarnings.map((w) => w.toString()),
        if (fallbackReason != null && fallbackReason.trim().isNotEmpty) fallbackReason.trim(),
      ],
      researchTopic: json['research_topic'] as String?,
      researchProblem: json['research_problem'] as String?,
      preparationMethod: json['preparation_method'] as String?,
      fallbackReason: fallbackReason,
      sourceFilename: json['source_filename'] as String?,
      extractedPageCount: json['extracted_page_count'] as int?,
    );
  }
}
