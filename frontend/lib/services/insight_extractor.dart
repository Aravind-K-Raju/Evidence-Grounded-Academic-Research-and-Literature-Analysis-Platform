import '../models/insights.dart';
import '../models/paper.dart';

/// Computes query-specific research analytics exclusively from the top-K papers
/// returned for the user's active search query and retrieval mode.
///
/// Guaranteed zero corpus-wide aggregation and zero synthetic data fabrication.
class InsightExtractor {
  static const List<Map<String, dynamic>> _techCatalog = [
    {
      'name': 'Reinforcement Learning',
      'category': 'Learning Paradigm',
      'pattern': r'\breinforcement learning\b',
    },
    {
      'name': 'Transformer',
      'category': 'Neural Architecture',
      'pattern': r'\btransformers?\b',
    },
    {
      'name': 'Large Language Model',
      'category': 'Foundation Model',
      'pattern': r'\b(?:large language models?|llms?)\b',
    },
    {
      'name': 'Retrieval-Augmented Generation',
      'category': 'Architecture / Retrieval',
      'pattern': r'\b(?:retrieval-augmented generation|rag)\b',
    },
    {
      'name': 'LoRA & PEFT',
      'category': 'Fine-Tuning Method',
      'pattern': r'\b(?:lora|parameter-efficient(?: fine-tuning)?|peft)\b',
    },
    {
      'name': 'Supervised Fine-Tuning',
      'category': 'Training Methodology',
      'pattern': r'\bsupervised fine-tuning\b',
    },
    {
      'name': 'Diffusion Models',
      'category': 'Generative Model',
      'pattern': r'\bdiffusion models?\b',
    },
    {
      'name': 'Graph Neural Networks',
      'category': 'Neural Architecture',
      'pattern': r'\b(?:graph neural networks?|gnns?)\b',
    },
    {
      'name': 'Contrastive Learning',
      'category': 'Learning Paradigm',
      'pattern': r'\bcontrastive learning\b',
    },
    {
      'name': 'Vision-Language Models',
      'category': 'Multimodal Model',
      'pattern': r'\b(?:vision-language models?|vlms?)\b',
    },
    {
      'name': 'Convolutional Neural Networks',
      'category': 'Neural Architecture',
      'pattern': r'\b(?:convolutional neural networks?|cnns?)\b',
    },
    {
      'name': 'Knowledge Distillation',
      'category': 'Model Compression',
      'pattern': r'\bknowledge distillation\b',
    },
    {
      'name': 'Attention Mechanisms',
      'category': 'Deep Learning Mechanism',
      'pattern': r'\battention mechanisms?\b',
    },
    {
      'name': 'Monte Carlo Tree Search',
      'category': 'Search Algorithm',
      'pattern': r'\bmonte carlo tree search\b',
    },
    {
      'name': 'Self-Supervised Learning',
      'category': 'Learning Paradigm',
      'pattern': r'\bself-supervised learning\b',
    },
  ];

  static String _paperKey(Paper p) {
    if (p.id > 0) return 'id:${p.id}';
    if (p.openalexId != null && p.openalexId!.trim().isNotEmpty) {
      return 'oa:${p.openalexId!.trim()}';
    }
    return 'title:${p.title.trim().toLowerCase()}|${p.publicationYear ?? ''}';
  }

  static ResearchInsights extract(List<Paper> rawPapers) {
    // Deduplicate input papers by unique paper key so paper counts, year counts,
    // and limitation records never double-count duplicate paper entries.
    final List<Paper> papers = [];
    final Set<String> seenInputKeys = {};
    for (final p in rawPapers) {
      if (seenInputKeys.add(_paperKey(p))) {
        papers.add(p);
      }
    }

    if (papers.isEmpty) {
      return ResearchInsights(
        corpusOverview: CorpusOverview(
          totalPapers: 0,
          papersWithAbstracts: 0,
          papersWithoutAbstracts: 0,
          abstractCoveragePercentage: 0.0,
          yearDistribution: [],
          topTopics: [],
          topVenues: [],
          totalVenuesRepresented: 0,
        ),
        researchGaps: [],
        technologiesAndMethods: [],
        researchLimitations: [],
        methodologyNote: 'No papers returned for this search query.',
        generatedAt: DateTime.now().toUtc().toIso8601String(),
      );
    }

    // 1. Year distribution derived strictly from retrieved papers
    final Map<int, int> yearCounts = {};
    for (final p in papers) {
      if (p.publicationYear != null && p.publicationYear! > 1900) {
        yearCounts[p.publicationYear!] = (yearCounts[p.publicationYear!] ?? 0) + 1;
      }
    }
    final sortedYears = yearCounts.keys.toList()..sort();
    final yearDistribution = sortedYears
        .map((y) => YearDistributionItem(year: y, count: yearCounts[y]!))
        .toList();

    // 2. Topics derived strictly from retrieved paper keywords
    final Map<String, int> topicCounts = {};
    for (final p in papers) {
      if (p.keywords != null && p.keywords!.trim().isNotEmpty) {
        final tags = p.keywords!.split(RegExp(r'[,;]'));
        for (final tag in tags) {
          final trimmed = tag.trim();
          if (trimmed.isNotEmpty) {
            topicCounts[trimmed] = (topicCounts[trimmed] ?? 0) + 1;
          }
        }
      }
    }
    final sortedTopics = topicCounts.entries.toList()
      ..sort((a, b) => b.value.compareTo(a.value));
    final topTopics = sortedTopics.take(10).map((e) {
      return TopicDistributionItem(
        topicCode: e.key,
        topicName: e.key,
        paperCount: e.value,
      );
    }).toList();

    // 3. Venues derived strictly from retrieved paper venues
    final Map<String, int> venueCounts = {};
    for (final p in papers) {
      if (p.venue != null && p.venue!.trim().isNotEmpty) {
        final v = p.venue!.trim();
        venueCounts[v] = (venueCounts[v] ?? 0) + 1;
      }
    }
    final sortedVenues = venueCounts.entries.toList()
      ..sort((a, b) => b.value.compareTo(a.value));
    final topVenues = sortedVenues.take(10).map((e) {
      return VenueDistributionItem(venueName: e.key, paperCount: e.value);
    }).toList();

    // 4. Abstract coverage of the retrieved result set
    int withAbstract = 0;
    for (final p in papers) {
      if (p.abstractText != null && p.abstractText!.trim().isNotEmpty) {
        withAbstract++;
      }
    }
    final coveragePct = (withAbstract / papers.length) * 100.0;

    final overview = CorpusOverview(
      totalPapers: papers.length,
      papersWithAbstracts: withAbstract,
      papersWithoutAbstracts: papers.length - withAbstract,
      abstractCoveragePercentage: double.parse(coveragePct.toStringAsFixed(1)),
      yearDistribution: yearDistribution,
      topTopics: topTopics,
      topVenues: topVenues,
      totalVenuesRepresented: venueCounts.length,
    );

    // 5. Technologies & Methods extracted from retrieved titles and abstracts
    // Deduplicate input papers by unique paper key when counting paper prevalence.
    final List<TechnologyInsight> technologies = [];
    int techIdCounter = 0;
    for (final tech in _techCatalog) {
      final name = tech['name'] as String;
      final category = tech['category'] as String;
      final regex = RegExp(tech['pattern'] as String, caseSensitive: false);

      final List<SupportingPaperRef> matchingPapers = [];
      final Set<String> seenPaperKeys = {};
      final Map<int, int> techYearCounts = {};
      String sampleExcerpt = '';

      for (final p in papers) {
        final paperKey = _paperKey(p);
        if (seenPaperKeys.contains(paperKey)) continue;

        final textToSearch = '${p.title} ${p.abstractText ?? ''}';
        final match = regex.firstMatch(textToSearch);
        if (match != null) {
          seenPaperKeys.add(paperKey);
          matchingPapers.add(
            SupportingPaperRef(
              paperId: p.id,
              title: p.title,
              publicationYear: p.publicationYear,
              venue: p.venue,
            ),
          );
          if (p.publicationYear != null && p.publicationYear! > 1900) {
            techYearCounts[p.publicationYear!] =
                (techYearCounts[p.publicationYear!] ?? 0) + 1;
          }
          if (sampleExcerpt.isEmpty && p.abstractText != null) {
            final sentences = p.abstractText!.split(RegExp(r'(?<=[.!?])\s+'));
            for (final s in sentences) {
              if (regex.hasMatch(s)) {
                sampleExcerpt = s.trim();
                break;
              }
            }
          }
        }
      }

      if (matchingPapers.isNotEmpty) {
        final pct = (matchingPapers.length / papers.length) * 100.0;
        final sortedTechYears = techYearCounts.keys.toList()..sort();
        final techYearDist = sortedTechYears
            .map((y) => YearDistributionItem(year: y, count: techYearCounts[y]!))
            .toList();

        technologies.add(
          TechnologyInsight(
            id: 'tech_${++techIdCounter}',
            name: name,
            category: category,
            paperCount: matchingPapers.length,
            percentageOfCorpus: double.parse(pct.toStringAsFixed(1)),
            samplePapers: matchingPapers,
            yearDistribution: techYearDist,
            contextSample: sampleExcerpt.isNotEmpty
                ? sampleExcerpt
                : 'Identified in ${matchingPapers.length} retrieved papers.',
            cautionaryNote:
                'Counts represent unique retrieved papers matching abstract/title vocabulary, not mention volume or empirical superiority.',
          ),
        );
      }
    }
    technologies.sort((a, b) => b.paperCount.compareTo(a.paperCount));

    // 6. Limitations extraction from retrieved abstracts
    final List<ResearchLimitation> limitations = [];
    final boundaryRegex = RegExp(
      r'\b(limitation|limitations|constrained|constraints|confined|boundary|fails?\s+to|struggles?)\b',
      caseSensitive: false,
    );
    final dependencyRegex = RegExp(
      r'\b(rely on|relies on|lack of|lacks|challenging|bottleneck|future work)\b',
      caseSensitive: false,
    );
    final firstPersonRegex = RegExp(
      r'\b(our|we|this work|this study|this paper)\b',
      caseSensitive: false,
    );
    int limCounter = 0;
    for (final p in papers) {
      final abs = p.abstractText;
      if (abs != null && abs.trim().isNotEmpty) {
        final sentences = abs.split(RegExp(r'(?<=[.!?])\s+'));
        for (final s in sentences) {
          final isBoundary = boundaryRegex.hasMatch(s);
          final isDependency = dependencyRegex.hasMatch(s);
          if ((isBoundary || isDependency) && s.length > 20) {
            final isAuthorStated = firstPersonRegex.hasMatch(s);
            limitations.add(
              ResearchLimitation(
                id: 'lim_${++limCounter}',
                limitationType: isBoundary
                    ? 'Boundary Condition / Limitation'
                    : 'Empirical Scope Boundary',
                summary: s.trim(),
                abstractExcerpt: s.trim(),
                paperId: p.id,
                paperTitle: p.title,
                publicationYear: p.publicationYear,
                attributionType: isAuthorStated
                    ? 'Author-Reported (Heuristic)'
                    : 'Inferred Scope (Heuristic)',
              ),
            );
            break;
          }
        }
      }
    }

    // 7. Candidate research gaps extraction from retrieved abstracts
    final List<ResearchGap> gaps = [];
    final gapRegex = RegExp(
      r'\b(open question|remains unclear|unexplored|future research|promising direction|further investigation)\b',
      caseSensitive: false,
    );
    int gapCounter = 0;
    for (final p in papers) {
      final abs = p.abstractText;
      if (abs != null && abs.trim().isNotEmpty) {
        final sentences = abs.split(RegExp(r'(?<=[.!?])\s+'));
        for (final s in sentences) {
          if (gapRegex.hasMatch(s) && s.length > 20) {
            gaps.add(
              ResearchGap(
                id: 'gap_${++gapCounter}',
                title: 'Candidate Open Question',
                description: s.trim(),
                supportingPapers: [
                  SupportingPaperRef(
                    paperId: p.id,
                    title: p.title,
                    publicationYear: p.publicationYear,
                    venue: p.venue,
                  ),
                ],
                abstractExcerpt: s.trim(),
                gapReasoning: 'Author notes future open question in abstract.',
                confidenceScore: 0.80,
                confidenceLevel: 'Heuristic',
                confidenceRationale: 'Derived directly from peer-reviewed abstract statement.',
                limitationNotice: 'Derived exclusively from current retrieved result set.',
              ),
            );
            break;
          }
        }
      }
    }

    return ResearchInsights(
      corpusOverview: overview,
      researchGaps: gaps,
      technologiesAndMethods: technologies,
      researchLimitations: limitations,
      methodologyNote: 'All metrics, trends, candidate methods, and limitations are extracted exclusively from the ${papers.length} retrieved papers for this search query.',
      generatedAt: DateTime.now().toUtc().toIso8601String(),
    );
  }
}
