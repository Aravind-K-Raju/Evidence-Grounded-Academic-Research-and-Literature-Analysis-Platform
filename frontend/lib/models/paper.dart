class Paper {
  final int id;
  final String title;
  final String? authors;
  final String? abstractText;
  final int? publicationYear;
  final String? venue;
  final String? doi;
  final String? url;
  final String? keywords;
  final DateTime? createdAt;
  final double? relevanceScore;
  final double? semanticScore;
  final double? hybridScore;
  final double? rerankerScore;
  final int? lexicalRank;
  final int? semanticRank;
  final String? abstractSnippet;
  // Federated Search fields
  final String? source; // 'local', 'openalex', or 'both'
  final int? localPaperId;
  final String? openalexId;
  final int? citationCount;

  Paper({
    required this.id,
    required this.title,
    this.authors,
    this.abstractText,
    this.publicationYear,
    this.venue,
    this.doi,
    this.url,
    this.keywords,
    this.createdAt,
    this.relevanceScore,
    this.semanticScore,
    this.hybridScore,
    this.rerankerScore,
    this.lexicalRank,
    this.semanticRank,
    this.abstractSnippet,
    this.source,
    this.localPaperId,
    this.openalexId,
    this.citationCount,
  });

  factory Paper.fromJson(Map<String, dynamic> json) {
    final localId = json['local_paper_id'] as int? ?? json['id'] as int? ?? 0;
    return Paper(
      id: localId,
      title: json['title'] as String? ?? 'Untitled Paper',
      authors: json['authors'] as String?,
      abstractText: json['abstract'] as String? ?? json['abstract_text'] as String?,
      publicationYear: json['publication_year'] as int?,
      venue: json['venue'] as String?,
      doi: json['doi'] as String?,
      url: json['url'] as String? ?? json['source_url'] as String?,
      keywords: json['keywords'] as String?,
      createdAt: json['created_at'] != null ? DateTime.tryParse(json['created_at'].toString()) : null,
      relevanceScore: json['relevance_score'] != null ? (json['relevance_score'] as num).toDouble() : null,
      semanticScore: json['semantic_score'] != null ? (json['semantic_score'] as num).toDouble() : null,
      hybridScore: json['hybrid_score'] != null ? (json['hybrid_score'] as num).toDouble() : null,
      rerankerScore: json['reranker_score'] != null ? (json['reranker_score'] as num).toDouble() : null,
      lexicalRank: json['lexical_rank'] != null ? (json['lexical_rank'] as num).toInt() : null,
      semanticRank: json['semantic_rank'] != null ? (json['semantic_rank'] as num).toInt() : null,
      abstractSnippet: json['abstract_snippet'] as String?,
      source: json['source'] as String? ?? 'local',
      localPaperId: json['local_paper_id'] as int? ?? (json.containsKey('id') ? json['id'] as int? : null),
      openalexId: json['openalex_id'] as String?,
      citationCount: json['citation_count'] as int?,
    );
  }

  factory Paper.fromFederatedJson(Map<String, dynamic> json) {
    final localId = json['local_paper_id'] as int?;
    return Paper(
      id: localId ?? 0,
      title: json['title'] as String? ?? 'Untitled Paper',
      authors: json['authors'] as String?,
      abstractText: json['abstract'] as String?,
      publicationYear: json['publication_year'] as int?,
      venue: json['venue'] as String?,
      doi: json['doi'] as String?,
      url: json['source_url'] as String? ?? json['url'] as String?,
      keywords: json['keywords'] as String?,
      rerankerScore: json['reranker_score'] != null ? (json['reranker_score'] as num).toDouble() : null,
      abstractSnippet: json['abstract'] as String?,
      source: json['source'] as String? ?? 'local',
      localPaperId: localId,
      openalexId: json['openalex_id'] as String?,
      citationCount: json['citation_count'] as int?,
    );
  }

  bool get isLocal => source == 'local' || (localPaperId != null && source != 'openalex');
  bool get isOpenAlex => source == 'openalex';
  bool get isBoth => source == 'both';

  String get sourceDisplay {
    if (isBoth) return 'Local + OpenAlex';
    if (isOpenAlex) return 'OpenAlex Live';
    return 'Local Corpus';
  }

  List<String> get keywordList {
    if (keywords == null || keywords!.trim().isEmpty) return [];
    return keywords!.split(',').map((k) => k.trim()).where((k) => k.isNotEmpty).toList();
  }
}
