class YearDistributionItem {
  final int year;
  final int count;

  YearDistributionItem({
    required this.year,
    required this.count,
  });

  factory YearDistributionItem.fromJson(Map<String, dynamic> json) {
    return YearDistributionItem(
      year: json['year'] as int? ?? 0,
      count: json['count'] as int? ?? 0,
    );
  }
}

class TopicDistributionItem {
  final String topicCode;
  final String topicName;
  final int paperCount;

  TopicDistributionItem({
    required this.topicCode,
    required this.topicName,
    required this.paperCount,
  });

  factory TopicDistributionItem.fromJson(Map<String, dynamic> json) {
    return TopicDistributionItem(
      topicCode: json['topic_code'] as String? ?? '',
      topicName: json['topic_name'] as String? ?? '',
      paperCount: json['paper_count'] as int? ?? 0,
    );
  }
}

class VenueDistributionItem {
  final String venueName;
  final int paperCount;

  VenueDistributionItem({
    required this.venueName,
    required this.paperCount,
  });

  factory VenueDistributionItem.fromJson(Map<String, dynamic> json) {
    return VenueDistributionItem(
      venueName: json['venue_name'] as String? ?? '',
      paperCount: json['paper_count'] as int? ?? 0,
    );
  }
}

class CorpusOverview {
  final int totalPapers;
  final int papersWithAbstracts;
  final int papersWithoutAbstracts;
  final double abstractCoveragePercentage;
  final List<YearDistributionItem> yearDistribution;
  final List<TopicDistributionItem> topTopics;
  final List<VenueDistributionItem> topVenues;
  final int totalVenuesRepresented;

  CorpusOverview({
    required this.totalPapers,
    required this.papersWithAbstracts,
    required this.papersWithoutAbstracts,
    required this.abstractCoveragePercentage,
    required this.yearDistribution,
    required this.topTopics,
    required this.topVenues,
    required this.totalVenuesRepresented,
  });

  factory CorpusOverview.fromJson(Map<String, dynamic> json) {
    final rawYears = json['year_distribution'] as List<dynamic>? ?? [];
    final rawTopics = json['top_topics'] as List<dynamic>? ?? [];
    final rawVenues = json['top_venues'] as List<dynamic>? ?? [];

    return CorpusOverview(
      totalPapers: json['total_papers'] as int? ?? 0,
      papersWithAbstracts: json['papers_with_abstracts'] as int? ?? 0,
      papersWithoutAbstracts: json['papers_without_abstracts'] as int? ?? 0,
      abstractCoveragePercentage: (json['abstract_coverage_percentage'] as num?)?.toDouble() ?? 0.0,
      yearDistribution: rawYears
          .map((y) => YearDistributionItem.fromJson(y as Map<String, dynamic>))
          .toList(),
      topTopics: rawTopics
          .map((t) => TopicDistributionItem.fromJson(t as Map<String, dynamic>))
          .toList(),
      topVenues: rawVenues
          .map((v) => VenueDistributionItem.fromJson(v as Map<String, dynamic>))
          .toList(),
      totalVenuesRepresented: json['total_venues_represented'] as int? ?? 0,
    );
  }
}

class SupportingPaperRef {
  final int paperId;
  final String title;
  final int? publicationYear;
  final String? venue;

  SupportingPaperRef({
    required this.paperId,
    required this.title,
    this.publicationYear,
    this.venue,
  });

  factory SupportingPaperRef.fromJson(Map<String, dynamic> json) {
    return SupportingPaperRef(
      paperId: json['paper_id'] as int? ?? 0,
      title: json['title'] as String? ?? 'Untitled Paper',
      publicationYear: json['publication_year'] as int?,
      venue: json['venue'] as String?,
    );
  }
}

class ResearchGap {
  final String id;
  final String title;
  final String description;
  final List<SupportingPaperRef> supportingPapers;
  final String abstractExcerpt;
  final String gapReasoning;
  final double confidenceScore;
  final String confidenceLevel;
  final String confidenceRationale;
  final String limitationNotice;

  ResearchGap({
    required this.id,
    required this.title,
    required this.description,
    required this.supportingPapers,
    required this.abstractExcerpt,
    required this.gapReasoning,
    required this.confidenceScore,
    required this.confidenceLevel,
    required this.confidenceRationale,
    required this.limitationNotice,
  });

  factory ResearchGap.fromJson(Map<String, dynamic> json) {
    final rawPapers = json['supporting_papers'] as List<dynamic>? ?? [];
    return ResearchGap(
      id: json['id'] as String? ?? '',
      title: json['title'] as String? ?? 'Identified Gap',
      description: json['description'] as String? ?? '',
      supportingPapers: rawPapers
          .map((p) => SupportingPaperRef.fromJson(p as Map<String, dynamic>))
          .toList(),
      abstractExcerpt: json['abstract_excerpt'] as String? ?? '',
      gapReasoning: json['gap_reasoning'] as String? ?? '',
      confidenceScore: (json['confidence_score'] as num?)?.toDouble() ?? 0.0,
      confidenceLevel: json['confidence_level'] as String? ?? 'Moderate',
      confidenceRationale: json['confidence_rationale'] as String? ?? '',
      limitationNotice: json['limitation_notice'] as String? ?? '',
    );
  }
}

class TechnologyInsight {
  final String id;
  final String name;
  final String category;
  final int paperCount;
  final double percentageOfCorpus;
  final List<SupportingPaperRef> samplePapers;
  final List<YearDistributionItem> yearDistribution;
  final String contextSample;
  final String cautionaryNote;

  TechnologyInsight({
    required this.id,
    required this.name,
    required this.category,
    required this.paperCount,
    required this.percentageOfCorpus,
    required this.samplePapers,
    this.yearDistribution = const [],
    required this.contextSample,
    required this.cautionaryNote,
  });

  /// Returns explicit year distribution when provided, or aggregates available
  /// publication years strictly from [samplePapers] without inventing missing years.
  List<YearDistributionItem> get resolvedYearDistribution {
    if (yearDistribution.isNotEmpty) return yearDistribution;
    final Map<int, int> counts = {};
    final Set<String> seenKeys = {};
    for (final sp in samplePapers) {
      final key = sp.paperId > 0 ? 'id:${sp.paperId}' : 'title:${sp.title.toLowerCase()}';
      if (!seenKeys.add(key)) continue;
      final yr = sp.publicationYear;
      if (yr != null && yr > 1900) {
        counts[yr] = (counts[yr] ?? 0) + 1;
      }
    }
    final years = counts.keys.toList()..sort();
    return years.map((y) => YearDistributionItem(year: y, count: counts[y]!)).toList();
  }

  factory TechnologyInsight.fromJson(Map<String, dynamic> json) {
    final rawSamples = json['sample_papers'] as List<dynamic>? ?? [];
    final rawYears = json['year_distribution'] as List<dynamic>? ?? [];
    return TechnologyInsight(
      id: json['id'] as String? ?? '',
      name: json['name'] as String? ?? '',
      category: json['category'] as String? ?? '',
      paperCount: json['paper_count'] as int? ?? 0,
      percentageOfCorpus: (json['percentage_of_corpus'] as num?)?.toDouble() ?? 0.0,
      samplePapers: rawSamples
          .map((p) => SupportingPaperRef.fromJson(p as Map<String, dynamic>))
          .toList(),
      yearDistribution: rawYears
          .map((y) => YearDistributionItem.fromJson(y as Map<String, dynamic>))
          .toList(),
      contextSample: json['context_sample'] as String? ?? '',
      cautionaryNote: json['cautionary_note'] as String? ?? '',
    );
  }
}

class ResearchLimitation {
  final String id;
  final String limitationType;
  final String summary;
  final String abstractExcerpt;
  final int paperId;
  final String paperTitle;
  final int? publicationYear;
  final String attributionType;

  ResearchLimitation({
    required this.id,
    required this.limitationType,
    required this.summary,
    required this.abstractExcerpt,
    required this.paperId,
    required this.paperTitle,
    this.publicationYear,
    required this.attributionType,
  });

  factory ResearchLimitation.fromJson(Map<String, dynamic> json) {
    return ResearchLimitation(
      id: json['id'] as String? ?? '',
      limitationType: json['limitation_type'] as String? ?? 'Limitation',
      summary: json['summary'] as String? ?? '',
      abstractExcerpt: json['abstract_excerpt'] as String? ?? '',
      paperId: json['paper_id'] as int? ?? 0,
      paperTitle: json['paper_title'] as String? ?? 'Untitled Paper',
      publicationYear: json['publication_year'] as int?,
      attributionType: json['attribution_type'] as String? ?? 'Author Stated',
    );
  }
}

class ResearchInsights {
  final CorpusOverview corpusOverview;
  final List<ResearchGap> researchGaps;
  final List<TechnologyInsight> technologiesAndMethods;
  final List<ResearchLimitation> researchLimitations;
  final String methodologyNote;
  final String generatedAt;

  ResearchInsights({
    required this.corpusOverview,
    required this.researchGaps,
    required this.technologiesAndMethods,
    required this.researchLimitations,
    required this.methodologyNote,
    required this.generatedAt,
  });

  factory ResearchInsights.fromJson(Map<String, dynamic> json) {
    final rawGaps = json['research_gaps'] as List<dynamic>? ?? [];
    final rawTechs = json['technologies_and_methods'] as List<dynamic>? ?? [];
    final rawLims = json['research_limitations'] as List<dynamic>? ?? [];

    return ResearchInsights(
      corpusOverview: CorpusOverview.fromJson(
        json['corpus_overview'] as Map<String, dynamic>? ?? {},
      ),
      researchGaps: rawGaps
          .map((g) => ResearchGap.fromJson(g as Map<String, dynamic>))
          .toList(),
      technologiesAndMethods: rawTechs
          .map((t) => TechnologyInsight.fromJson(t as Map<String, dynamic>))
          .toList(),
      researchLimitations: rawLims
          .map((l) => ResearchLimitation.fromJson(l as Map<String, dynamic>))
          .toList(),
      methodologyNote: json['methodology_note'] as String? ?? '',
      generatedAt: json['generated_at'] as String? ?? '',
    );
  }
}
