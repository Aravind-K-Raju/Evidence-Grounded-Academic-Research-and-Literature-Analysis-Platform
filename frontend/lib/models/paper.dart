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
  });

  factory Paper.fromJson(Map<String, dynamic> json) {
    return Paper(
      id: json['id'] as int,
      title: json['title'] as String? ?? 'Untitled Paper',
      authors: json['authors'] as String?,
      abstractText: json['abstract'] as String?,
      publicationYear: json['publication_year'] as int?,
      venue: json['venue'] as String?,
      doi: json['doi'] as String?,
      url: json['url'] as String?,
      keywords: json['keywords'] as String?,
      createdAt: json['created_at'] != null ? DateTime.tryParse(json['created_at'].toString()) : null,
      relevanceScore: json['relevance_score'] != null ? (json['relevance_score'] as num).toDouble() : null,
      semanticScore: json['semantic_score'] != null ? (json['semantic_score'] as num).toDouble() : null,
      hybridScore: json['hybrid_score'] != null ? (json['hybrid_score'] as num).toDouble() : null,
      rerankerScore: json['reranker_score'] != null ? (json['reranker_score'] as num).toDouble() : null,
      lexicalRank: json['lexical_rank'] != null ? (json['lexical_rank'] as num).toInt() : null,
      semanticRank: json['semantic_rank'] != null ? (json['semantic_rank'] as num).toInt() : null,
      abstractSnippet: json['abstract_snippet'] as String?,
    );
  }

  List<String> get keywordList {
    if (keywords == null || keywords!.trim().isEmpty) return [];
    return keywords!.split(',').map((k) => k.trim()).where((k) => k.isNotEmpty).toList();
  }
}
