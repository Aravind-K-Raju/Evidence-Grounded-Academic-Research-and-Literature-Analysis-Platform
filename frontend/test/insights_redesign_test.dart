import 'dart:async';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:paper_frontend/models/insights.dart';
import 'package:paper_frontend/models/paper.dart';
import 'package:paper_frontend/services/api_service.dart';
import 'package:paper_frontend/services/insight_extractor.dart';
import 'package:paper_frontend/views/paper_details_view.dart';
import 'package:paper_frontend/views/research_insights_view.dart';

class _MockSupportingPapersApiService extends ApiService {
  Completer<List<SupportingPaperRef>> nextFetchCompleter =
      Completer<List<SupportingPaperRef>>();
  int fetchCalls = 0;

  @override
  Future<List<SupportingPaperRef>> fetchTechnologySupportingPapers(String techId) {
    fetchCalls++;
    return nextFetchCompleter.future;
  }

  @override
  Future<Paper> fetchPaperDetails(int paperId) async {
    return Paper(
      id: paperId,
      title: 'Corpus Paper #$paperId',
      abstractText: 'Full abstract loaded for paper $paperId.',
      publicationYear: 2024,
      venue: 'NeurIPS',
      source: 'local',
    );
  }
}

void main() {
  group('Research Insights Redesigned Sections Tests', () {
    late List<Paper> multiYearPapers;

    setUp(() {
      multiYearPapers = [
        Paper(
          id: 1,
          title: 'Transformers and RL for Planning',
          authors: 'Alice Smith',
          abstractText:
              'We combine transformer networks with transformer decoders and reinforcement learning. '
              'Our framework fails to scale beyond 50 agents in real-world deployments.',
          publicationYear: 2023,
          venue: 'NeurIPS',
          source: 'local',
        ),
        Paper(
          id: 2,
          title: 'LoRA Fine-Tuning for LLM Retrieval',
          authors: 'Bob Lee',
          abstractText:
              'This study evaluates LoRA and supervised fine-tuning on large language models using RAG and attention mechanisms. '
              'Existing methods rely on large curated corpora and lack robustness.',
          publicationYear: 2024,
          venue: 'ACL',
          source: 'local',
        ),
        Paper(
          id: 3,
          title: 'Contrastive Vision-Language Diffusion',
          authors: 'Carol Kim',
          abstractText:
              'We use contrastive learning, self-supervised learning, diffusion models, knowledge distillation, '
              'convolutional neural networks, graph neural networks, monte carlo tree search, and vision-language models.',
          publicationYear: 2025,
          venue: 'CVPR',
          source: 'local',
        ),
        Paper(
          id: 4,
          title: 'Transformer Without Year Metadata',
          authors: 'Dan Patel',
          abstractText: 'Transformer encoders for clinical classification.',
          publicationYear: null,
          venue: null,
          source: 'local',
        ),
      ];
    });

    test('1. InsightExtractor counts unique papers (not repeated mentions) and tracks years honestly', () {
      // Duplicate paper id=1 in input + multiple "transformer" mentions in id=1 abstract
      final withDup = [...multiYearPapers, multiYearPapers.first];
      final insights = InsightExtractor.extract(withDup);

      final transformer = insights.technologiesAndMethods
          .firstWhere((t) => t.name == 'Transformer');
      // Paper 1 (twice in input) and Paper 4 = 2 unique papers
      expect(transformer.paperCount, 2);
      expect(transformer.samplePapers.length, 2);
      // Only Paper 1 has publicationYear (2023); Paper 4 has null year and is NOT fabricated
      expect(transformer.resolvedYearDistribution.length, 1);
      expect(transformer.resolvedYearDistribution.first.year, 2023);
      expect(transformer.resolvedYearDistribution.first.count, 1);

      // Verify distinct limitation categorization & attribution
      expect(insights.researchLimitations.length, 2);
      expect(
        insights.researchLimitations
            .any((l) => l.limitationType == 'Boundary Condition / Limitation' && l.attributionType == 'Author-Reported (Heuristic)'),
        isTrue,
      );
      expect(
        insights.researchLimitations
            .any((l) => l.limitationType == 'Empirical Scope Boundary' && l.attributionType == 'Inferred Scope (Heuristic)'),
        isTrue,
      );
    });

    testWidgets('2. Methodologies section shows charts, top methods, selection supporting papers, and opens PaperDetailsView',
        (WidgetTester tester) async {
      tester.view.physicalSize = const Size(1440, 900);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(() => tester.view.resetPhysicalSize());

      await tester.pumpWidget(
        MaterialApp(
          home: ResearchInsightsView(
            query: 'transformer planning',
            mode: 'hybrid',
            papers: multiYearPapers,
          ),
        ),
      );
      await tester.pumpAndSettle();

      await tester.tap(find.byKey(const Key('tab_methods')));
      await tester.pumpAndSettle();

      // Core A1-A4 headings & charts visible
      expect(find.text('Candidate Research Methods & Paradigms'), findsOneWidget);
      expect(find.text('Most Frequently Used Methodologies'), findsOneWidget);
      expect(find.text('Methodology Frequency (Unique Papers)'), findsOneWidget);
      expect(find.text('Methodologies Across Publication Years'), findsOneWidget);
      expect(find.textContaining('2 unique papers'), findsAtLeastNWidgets(1));

      // A5: Click Transformer frequency bar -> supporting papers panel appears
      await tester.ensureVisible(find.byKey(const Key('freq_bar_tech_2')));
      await tester.tap(find.byKey(const Key('freq_bar_tech_2')));
      await tester.pumpAndSettle();

      expect(find.byKey(const Key('supporting_papers_panel_tech_2')), findsOneWidget);
      expect(find.text('Selected Methodology: Transformer'), findsOneWidget);
      expect(find.text('Transformers and RL for Planning'), findsAtLeastNWidgets(1));
      expect(find.text('Venue not recorded'), findsOneWidget); // Paper 4 has null venue

      // Click supporting paper card -> navigates to PaperDetailsView
      await tester.ensureVisible(find.byKey(const Key('supporting_paper_card_tech_2_1_0')));
      await tester.tap(find.byKey(const Key('supporting_paper_card_tech_2_1_0')));
      await tester.pumpAndSettle();

      expect(find.byType(PaperDetailsView), findsOneWidget);
      expect(find.text('Paper Details'), findsOneWidget);
    });

    testWidgets('3. Technologies section supports top-N toggle, year inspection, selection clear, and has NO category filter',
        (WidgetTester tester) async {
      tester.view.physicalSize = const Size(1440, 900);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(() => tester.view.resetPhysicalSize());

      await tester.pumpWidget(
        MaterialApp(
          home: ResearchInsightsView(
            query: 'deep learning architectures',
            mode: 'hybrid',
            papers: multiYearPapers,
          ),
        ),
      );
      await tester.pumpAndSettle();

      await tester.ensureVisible(find.byKey(const Key('tab_technologies')));
      await tester.tap(find.byKey(const Key('tab_technologies')));
      await tester.pumpAndSettle();

      // B1 & B2 charts present; NO category filter UI present
      expect(find.text('Technology Frequency (Unique Papers)'), findsOneWidget);
      expect(find.text('Technology Adoption Over Time'), findsOneWidget);
      expect(find.text('All Categories'), findsNothing);
      expect(find.text('Filter by Category'), findsNothing);

      // With > 8 technologies detected, "Show all" toggle is visible and works
      expect(find.byKey(const Key('btn_toggle_bar_limit')), findsOneWidget);
      await tester.ensureVisible(find.byKey(const Key('btn_toggle_bar_limit')));
      await tester.tap(find.byKey(const Key('btn_toggle_bar_limit')));
      await tester.pumpAndSettle();
      expect(find.text('Show top 8'), findsOneWidget);

      // Inspect year tooltip readout works
      await tester.ensureVisible(find.byKey(const Key('inspect_year_2024')));
      await tester.tap(find.byKey(const Key('inspect_year_2024')));
      await tester.pumpAndSettle();
      expect(find.text('Year 2024:'), findsOneWidget);

      // Select a technology bar -> supporting papers revealed, then Clear selection hides panel
      await tester.ensureVisible(find.byKey(const Key('freq_bar_tech_2')));
      await tester.tap(find.byKey(const Key('freq_bar_tech_2')));
      await tester.pumpAndSettle();
      expect(find.text('Selected Technology: Transformer'), findsOneWidget);

      await tester.ensureVisible(find.byKey(const Key('btn_clear_insight_selection')));
      await tester.tap(find.byKey(const Key('btn_clear_insight_selection')));
      await tester.pumpAndSettle();
      expect(find.text('Selected Technology: Transformer'), findsNothing);
    });

    testWidgets('4. Limitations section renders category chart, recurring counts, paper links, and NO limitation trend chart',
        (WidgetTester tester) async {
      tester.view.physicalSize = const Size(1440, 900);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(() => tester.view.resetPhysicalSize());

      await tester.pumpWidget(
        MaterialApp(
          home: ResearchInsightsView(
            query: 'limitations study',
            mode: 'hybrid',
            papers: multiYearPapers,
          ),
        ),
      );
      await tester.pumpAndSettle();

      await tester.tap(find.byKey(const Key('tab_limitations')));
      await tester.pumpAndSettle();

      expect(find.text('Documented Research Limitations'), findsOneWidget);
      expect(find.text('Limitations by Category'), findsOneWidget);
      expect(find.text('Recurring Limitation Category Counts'), findsOneWidget);
      // Explicitly excluded limitation trends over time
      expect(find.textContaining('Limitations Over Time'), findsNothing);

      // Attribution distinction preserved
      expect(find.text('Author-Reported (Heuristic)'), findsOneWidget);
      expect(find.text('Inferred Scope (Heuristic)'), findsOneWidget);

      // Clicking category legend filters records
      await tester.ensureVisible(find.byKey(const Key('lim_cat_0')));
      await tester.tap(find.byKey(const Key('lim_cat_0')));
      await tester.pumpAndSettle();
      expect(find.text('Show all'), findsOneWidget);

      // Clicking supporting paper opens PaperDetailsView
      await tester.ensureVisible(find.byKey(const Key('lim_paper_chip_lim_1')));
      await tester.tap(find.byKey(const Key('lim_paper_chip_lim_1')));
      await tester.pumpAndSettle();
      expect(find.byType(PaperDetailsView), findsOneWidget);
    });

    testWidgets('5. Redesigned sections adapt cleanly across desktop, tablet, and mobile without overflow',
        (WidgetTester tester) async {
      final sizes = [
        const Size(1440, 900),
        const Size(768, 1024),
        const Size(390, 844),
      ];

      for (final size in sizes) {
        tester.view.physicalSize = size;
        tester.view.devicePixelRatio = 1.0;

        await tester.pumpWidget(
          MaterialApp(
            home: ResearchInsightsView(
              key: ValueKey('insights_${size.width}'),
              query: 'responsive layout test',
              mode: 'hybrid',
              papers: multiYearPapers,
            ),
          ),
        );
        await tester.pumpAndSettle();

        for (final key in [
          const Key('tab_trends'),
          const Key('tab_methods'),
          const Key('tab_technologies'),
          const Key('tab_limitations'),
          const Key('tab_others'),
        ]) {
          await tester.ensureVisible(find.byKey(key));
          await tester.tap(find.byKey(key));
          await tester.pumpAndSettle();
        }
      }
      tester.view.resetPhysicalSize();
    });

    testWidgets('6. Truncated corpus sample_papers fetches full matching papers with loading, error/retry, and paper-detail navigation',
        (WidgetTester tester) async {
      tester.view.physicalSize = const Size(1440, 900);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(() => tester.view.resetPhysicalSize());

      final mockApi = _MockSupportingPapersApiService();
      final corpusInsights = ResearchInsights(
        corpusOverview: CorpusOverview(
          totalPapers: 100,
          papersWithAbstracts: 100,
          papersWithoutAbstracts: 0,
          abstractCoveragePercentage: 100.0,
          yearDistribution: [
            YearDistributionItem(year: 2023, count: 40),
            YearDistributionItem(year: 2024, count: 60),
          ],
          topTopics: [],
          topVenues: [],
          totalVenuesRepresented: 2,
        ),
        researchGaps: [],
        technologiesAndMethods: [
          TechnologyInsight(
            id: 'tech-transformer',
            name: 'Transformer',
            category: 'Neural Architecture',
            paperCount: 8,
            percentageOfCorpus: 8.0,
            samplePapers: [
              SupportingPaperRef(paperId: 101, title: 'Sample Paper 101', publicationYear: 2024, venue: 'ICLR'),
              SupportingPaperRef(paperId: 102, title: 'Sample Paper 102', publicationYear: 2023, venue: 'NeurIPS'),
            ],
            yearDistribution: [
              YearDistributionItem(year: 2023, count: 3),
              YearDistributionItem(year: 2024, count: 5),
            ],
            contextSample: 'Transformers scale cleanly.',
            cautionaryNote: 'Prevalence of mention only.',
          ),
        ],
        researchLimitations: [],
        methodologyNote: 'Corpus test fixture.',
        generatedAt: '2026-01-01T00:00:00Z',
      );

      await tester.pumpWidget(
        MaterialApp(
          home: ResearchInsightsView(
            query: 'transformer',
            mode: 'hybrid',
            papers: multiYearPapers,
            initialInsights: corpusInsights,
            apiService: mockApi,
          ),
        ),
      );
      await tester.pumpAndSettle();

      await tester.ensureVisible(find.byKey(const Key('tab_technologies')));
      await tester.tap(find.byKey(const Key('tab_technologies')));
      await tester.pumpAndSettle();

      // Hint reflects full unique paperCount (8), not truncated sample length (2)
      expect(find.textContaining('8 unique supporting papers'), findsAtLeastNWidgets(1));

      // Tap bar -> triggers backend supporting-paper fetch and shows loading state
      await tester.ensureVisible(find.byKey(const Key('freq_bar_tech-transformer')));
      await tester.tap(find.byKey(const Key('freq_bar_tech-transformer')));
      await tester.pump();
      expect(mockApi.fetchCalls, 1);
      expect(find.text('Retrieving all 8 matching papers from corpus...'), findsOneWidget);

      // Fail first fetch -> error banner + retry + sample fallback shown
      mockApi.nextFetchCompleter.completeError(Exception('Network offline'));
      await tester.pumpAndSettle();
      expect(find.byKey(const Key('btn_retry_supporting_papers')), findsOneWidget);
      expect(find.textContaining('Showing 2 available sample references of 8'), findsOneWidget);

      // Prepare retry response with all 8 unique matching papers
      mockApi.nextFetchCompleter = Completer<List<SupportingPaperRef>>();
      await tester.ensureVisible(find.byKey(const Key('btn_retry_supporting_papers')));
      await tester.tap(find.byKey(const Key('btn_retry_supporting_papers')));
      await tester.pump();
      expect(mockApi.fetchCalls, 2);

      final allEight = List.generate(
        8,
        (i) => SupportingPaperRef(
          paperId: 200 + i,
          title: 'Corpus Paper #${200 + i}',
          publicationYear: 2024,
          venue: 'NeurIPS',
        ),
      );
      mockApi.nextFetchCompleter.complete(allEight);
      await tester.pumpAndSettle();

      expect(find.text('(8 of 8)'), findsOneWidget);
      expect(find.text('Corpus Paper #200'), findsOneWidget);

      // Open paper details via SupportingPapersPanel -> uses injected mock ApiService
      await tester.ensureVisible(find.byKey(const Key('supporting_paper_card_tech-transformer_200_0')));
      await tester.tap(find.byKey(const Key('supporting_paper_card_tech-transformer_200_0')));
      await tester.pumpAndSettle();

      expect(find.byType(PaperDetailsView), findsOneWidget);
      expect(find.text('Full abstract loaded for paper 200.'), findsOneWidget);
    });

    testWidgets('7. Overview/Others remain intact, empty states render safely, and supporting-paper panel scrolls cleanly on mobile/tablet/desktop',
        (WidgetTester tester) async {
      // Check completely empty search results state
      await tester.pumpWidget(
        const MaterialApp(
          home: ResearchInsightsView(
            query: 'empty query',
            mode: 'lexical',
            papers: [],
          ),
        ),
      );
      await tester.pumpAndSettle();
      expect(find.text('No retrieved papers available for analysis'), findsOneWidget);

      // Check papers with zero matching methods/technologies/limitations
      final minimalPaper = [
        Paper(
          id: 99,
          title: 'Classical Finite Automata Notes',
          abstractText: 'Regular expressions and deterministic finite automata properties.',
          publicationYear: 2022,
          venue: 'TCS',
          source: 'local',
        ),
      ];
      await tester.pumpWidget(
        MaterialApp(
          home: ResearchInsightsView(
            query: 'automata',
            mode: 'lexical',
            papers: minimalPaper,
          ),
        ),
      );
      await tester.pumpAndSettle();

      // Overview (Trends) & Others remain intact
      expect(find.text('Publication Volume by Year'), findsOneWidget);
      await tester.tap(find.byKey(const Key('tab_methods')));
      await tester.pumpAndSettle();
      expect(find.text('No candidate methods identified'), findsOneWidget);
      await tester.ensureVisible(find.byKey(const Key('tab_technologies')));
      await tester.tap(find.byKey(const Key('tab_technologies')));
      await tester.pumpAndSettle();
      expect(find.text('No technologies detected'), findsOneWidget);
      await tester.tap(find.byKey(const Key('tab_limitations')));
      await tester.pumpAndSettle();
      expect(find.text('No documented limitations'), findsOneWidget);
      await tester.tap(find.byKey(const Key('tab_others')));
      await tester.pumpAndSettle();
      expect(find.text('Publication Venues & Distribution'), findsOneWidget);
      expect(find.text('Synthesized Candidate Research Gaps'), findsOneWidget);

      // Mobile (390x844) with selected >6 supporting papers panel open -> no overflow
      tester.view.physicalSize = const Size(390, 844);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(() => tester.view.resetPhysicalSize());

      final eightPapers = List.generate(
        8,
        (i) => Paper(
          id: 500 + i,
          title: 'Transformer Study #$i Across Long Document Benchmarks',
          abstractText: 'We evaluate transformer scaling across benchmarks.',
          publicationYear: 2023 + (i % 3),
          venue: 'ICLR',
          source: 'local',
        ),
      );

      await tester.pumpWidget(
        MaterialApp(
          home: ResearchInsightsView(
            query: 'transformer benchmarks',
            mode: 'hybrid',
            papers: eightPapers,
          ),
        ),
      );
      await tester.pumpAndSettle();

      await tester.ensureVisible(find.byKey(const Key('tab_technologies')));
      await tester.tap(find.byKey(const Key('tab_technologies')));
      await tester.pumpAndSettle();
      await tester.ensureVisible(find.byKey(const Key('freq_bar_tech_1')));
      await tester.tap(find.byKey(const Key('freq_bar_tech_1')));
      await tester.pumpAndSettle();

      expect(find.text('(8 of 8)'), findsOneWidget);
      expect(find.byKey(const Key('btn_clear_insight_selection')), findsOneWidget);
    });
  });
}
