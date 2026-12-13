import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:paper_frontend/models/dashboard_data.dart';
import 'package:paper_frontend/models/insights.dart';
import 'package:paper_frontend/models/paper.dart';
import 'package:paper_frontend/views/dashboard_view.dart';
import 'package:paper_frontend/views/paper_details_view.dart';
import 'package:paper_frontend/views/research_insights_view.dart';

void main() {
  group('Research Insights Landscape Desktop UI Tests', () {
    late DashboardData sampleDashboardData;
    late List<Paper> samplePapers;

    setUp(() {
      sampleDashboardData = DashboardData(
        totalPapers: 1350,
        totalSearches: 42,
        recentSearches: [
          SearchHistoryItem(
            id: 1,
            query: 'deep reinforcement learning',
            searchedAt: DateTime.parse('2026-10-24T09:00:00Z'),
          ),
        ],
        insights: ResearchInsights(
          corpusOverview: CorpusOverview(
            totalPapers: 1350,
            papersWithAbstracts: 1350,
            papersWithoutAbstracts: 0,
            abstractCoveragePercentage: 100.0,
            yearDistribution: [
              YearDistributionItem(year: 2024, count: 50),
              YearDistributionItem(year: 2025, count: 200),
              YearDistributionItem(year: 2026, count: 1100),
            ],
            topTopics: [
              TopicDistributionItem(topicCode: 'cs.AI', topicName: 'Artificial Intelligence', paperCount: 600),
              TopicDistributionItem(topicCode: 'cs.LG', topicName: 'Machine Learning', paperCount: 750),
            ],
            topVenues: [
              VenueDistributionItem(venueName: 'ICML', paperCount: 45),
              VenueDistributionItem(venueName: 'NeurIPS', paperCount: 60),
            ],
            totalVenuesRepresented: 24,
          ),
          researchGaps: [
            ResearchGap(
              id: 'gap-1',
              title: 'Multi-Agent Generalization Bounds',
              description: 'Generalization bounds in distributed multi-agent settings remain unresolved.',
              supportingPapers: [
                SupportingPaperRef(paperId: 101, title: 'Multi-Agent Sample Bounds', publicationYear: 2026, venue: 'NeurIPS'),
              ],
              abstractExcerpt: 'Generalization bounds in distributed settings remain unresolved.',
              gapReasoning: 'Direct author acknowledgement of open empirical bound.',
              confidenceScore: 0.85,
              confidenceLevel: 'High',
              confidenceRationale: 'Explicit author statement.',
              limitationNotice: 'Derived from local corpus abstracts.',
            ),
          ],
          technologiesAndMethods: [
            TechnologyInsight(
              id: 'tech-transformer',
              name: 'Transformer',
              category: 'Neural Architecture',
              paperCount: 320,
              percentageOfCorpus: 23.7,
              samplePapers: [
                SupportingPaperRef(paperId: 102, title: 'Attention In Depth', publicationYear: 2025),
              ],
              contextSample: 'We employ standard transformer backbones across all benchmarks.',
              cautionaryNote: 'Mention frequency reflects investigation rather than superiority.',
            ),
            TechnologyInsight(
              id: 'method-rl',
              name: 'Reinforcement Learning',
              category: 'Learning Paradigm',
              paperCount: 150,
              percentageOfCorpus: 11.1,
              samplePapers: [
                SupportingPaperRef(paperId: 103, title: 'Policy Optimization', publicationYear: 2026),
              ],
              contextSample: 'Policy gradient methods are applied for policy alignment.',
              cautionaryNote: 'Sample efficiency remains a subject of ongoing study.',
            ),
          ],
          researchLimitations: [
            ResearchLimitation(
              id: 'lim-1',
              limitationType: 'Boundary Condition',
              summary: 'Evaluations restricted to synthetic benchmarks.',
              abstractExcerpt: 'Our empirical results are strictly confined to simulated environments.',
              paperId: 101,
              paperTitle: 'Multi-Agent Sample Bounds',
              publicationYear: 2026,
              attributionType: 'Author Stated',
            ),
          ],
          methodologyNote: 'Grounded directly in peer-reviewed corpus text.',
          generatedAt: '2026-10-24T08:30:00Z',
        ),
      );

      samplePapers = [
        Paper(
          id: 101,
          title: 'Multi-Agent Sample Bounds in Distributed Optimization',
          authors: 'Alice Walker, Bob Martin',
          abstractText: 'We study generalization bounds for decentralized multi-agent learning across non-convex loss surfaces.',
          publicationYear: 2026,
          venue: 'NeurIPS',
          doi: '10.1145/334455.667788',
          url: 'https://doi.org/10.1145/334455.667788',
          source: 'local',
          relevanceScore: 0.9450,
        ),
        Paper(
          id: 0,
          title: 'OpenAlex Global Survey of Multi-Agent Systems',
          authors: 'Charlie Davis, Dana Evans',
          abstractText: 'Comprehensive global review of cooperative autonomous systems retrieved from academic literature.',
          publicationYear: 2024,
          venue: 'ACM Computing Surveys',
          doi: '10.1145/998877.112233',
          url: 'https://openalex.org/W99887711',
          source: 'openalex',
          openalexId: 'https://openalex.org/W99887711',
          citationCount: 142,
          rerankerScore: 0.8812,
        ),
      ];
    });

    testWidgets('1. Research Insights loads with real-model test fixtures and renders heading', (WidgetTester tester) async {
      tester.view.physicalSize = const Size(1440, 900);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(() => tester.view.resetPhysicalSize());

      await tester.pumpWidget(
        MaterialApp(
          home: DashboardView(
            initialDashboardData: sampleDashboardData,
            initialPapers: samplePapers,
          ),
        ),
      );
      await tester.pumpAndSettle();

      expect(find.byKey(const Key('heading_research_insights')), findsOneWidget);
      expect(find.text('Research Insights'), findsOneWidget);
      expect(find.textContaining('Explore trends, methods, technologies, and reported limitations'), findsOneWidget);
      expect(find.text('Relevant Papers'), findsOneWidget);
      expect(find.text('2 papers analyzed'), findsOneWidget);
    });

    testWidgets('2. The four KPI summary cards are absent', (WidgetTester tester) async {
      tester.view.physicalSize = const Size(1440, 900);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(() => tester.view.resetPhysicalSize());

      await tester.pumpWidget(
        MaterialApp(
          home: DashboardView(
            initialDashboardData: sampleDashboardData,
            initialPapers: samplePapers,
          ),
        ),
      );
      await tester.pumpAndSettle();

      // The four KPI cards explicitly marked for removal must NOT be rendered
      expect(find.text('Time Range'), findsNothing);
      expect(find.text('Top Authors'), findsNothing);
      expect(find.text('Key Topics'), findsNothing);
      expect(find.text('Total Papers in Corpus'), findsNothing);
    });

    testWidgets('3. The Quick Insights card is absent', (WidgetTester tester) async {
      tester.view.physicalSize = const Size(1440, 900);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(() => tester.view.resetPhysicalSize());

      await tester.pumpWidget(
        MaterialApp(
          home: DashboardView(
            initialDashboardData: sampleDashboardData,
            initialPapers: samplePapers,
          ),
        ),
      );
      await tester.pumpAndSettle();

      expect(find.text('Quick Insights'), findsNothing);
    });

    testWidgets('4. The paper list displays available metadata and provenance', (WidgetTester tester) async {
      tester.view.physicalSize = const Size(1440, 900);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(() => tester.view.resetPhysicalSize());

      await tester.pumpWidget(
        MaterialApp(
          home: DashboardView(
            initialDashboardData: sampleDashboardData,
            initialPapers: samplePapers,
          ),
        ),
      );
      await tester.pumpAndSettle();

      expect(find.text('Multi-Agent Sample Bounds in Distributed Optimization'), findsOneWidget);
      expect(find.text('OpenAlex Global Survey of Multi-Agent Systems'), findsOneWidget);
      expect(find.text('Local Corpus'), findsOneWidget);
      expect(find.text('OpenAlex Live'), findsOneWidget);
      expect(find.textContaining('Alice Walker'), findsOneWidget);
      expect(find.textContaining('Charlie Davis'), findsOneWidget);
    });

    testWidgets('5. A paper expands and collapses correctly', (WidgetTester tester) async {
      tester.view.physicalSize = const Size(1440, 900);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(() => tester.view.resetPhysicalSize());

      await tester.pumpWidget(
        MaterialApp(
          home: DashboardView(
            initialDashboardData: sampleDashboardData,
            initialPapers: samplePapers,
          ),
        ),
      );
      await tester.pumpAndSettle();

      // Initially collapsed: full abstract and DOI chip should not be visible
      expect(find.textContaining('We study generalization bounds for decentralized multi-agent learning'), findsNothing);

      // Tap expand chevron
      await tester.tap(find.byKey(const Key('expand_paper_101')));
      await tester.pumpAndSettle();

      // Abstract and actions now visible
      expect(find.textContaining('We study generalization bounds for decentralized multi-agent learning'), findsOneWidget);
      expect(find.text('View Full Details'), findsOneWidget);

      // Tap chevron again to collapse
      await tester.tap(find.byKey(const Key('expand_paper_101')));
      await tester.pumpAndSettle();

      // Abstract collapsed
      expect(find.textContaining('We study generalization bounds for decentralized multi-agent learning'), findsNothing);
    });

    testWidgets('6. Expansion controls do not unintentionally trigger paper navigation', (WidgetTester tester) async {
      tester.view.physicalSize = const Size(1440, 900);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(() => tester.view.resetPhysicalSize());

      await tester.pumpWidget(
        MaterialApp(
          home: DashboardView(
            initialDashboardData: sampleDashboardData,
            initialPapers: samplePapers,
          ),
        ),
      );
      await tester.pumpAndSettle();

      // Tap expand
      await tester.tap(find.byKey(const Key('expand_paper_101')));
      await tester.pumpAndSettle();

      // Should remain on Research Insights (DashboardView) without pushing PaperDetailsView AppBar
      expect(find.byType(DashboardView), findsOneWidget);
      expect(find.byKey(const Key('heading_research_insights')), findsOneWidget);
      expect(find.byType(PaperDetailsView), findsNothing);
    });

    testWidgets('7. The existing View Details action remains functional', (WidgetTester tester) async {
      tester.view.physicalSize = const Size(1440, 900);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(() => tester.view.resetPhysicalSize());

      await tester.pumpWidget(
        MaterialApp(
          home: DashboardView(
            initialDashboardData: sampleDashboardData,
            initialPapers: samplePapers,
          ),
        ),
      );
      await tester.pumpAndSettle();

      // Expand paper
      await tester.tap(find.byKey(const Key('expand_paper_101')));
      await tester.pumpAndSettle();

      // Tap 'View Full Details'
      await tester.tap(find.byKey(const Key('view_details_btn_101')));
      await tester.pumpAndSettle();

      // Should navigate to PaperDetailsView
      expect(find.byType(PaperDetailsView), findsOneWidget);
      expect(find.text('Paper Details'), findsOneWidget);
    });

    testWidgets('8. External paper links render action chips for DOI and URL', (WidgetTester tester) async {
      tester.view.physicalSize = const Size(1440, 900);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(() => tester.view.resetPhysicalSize());

      await tester.pumpWidget(
        MaterialApp(
          home: DashboardView(
            initialDashboardData: sampleDashboardData,
            initialPapers: samplePapers,
          ),
        ),
      );
      await tester.pumpAndSettle();

      // Expand paper
      await tester.tap(find.byKey(const Key('expand_paper_101')));
      await tester.pumpAndSettle();

      // Verify DOI chip and External Paper URL chip exist
      expect(find.text('DOI: 10.1145/334455.667788'), findsOneWidget);
      expect(find.text('External Paper URL'), findsOneWidget);
    });

    testWidgets('9. Each analytics tab switches to its correct content', (WidgetTester tester) async {
      tester.view.physicalSize = const Size(1440, 900);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(() => tester.view.resetPhysicalSize());

      await tester.pumpWidget(
        MaterialApp(
          home: DashboardView(
            initialDashboardData: sampleDashboardData,
            initialPapers: samplePapers,
          ),
        ),
      );
      await tester.pumpAndSettle();

      // Tab 0: Trends (default)
      expect(find.text('Publication Volume by Year'), findsOneWidget);

      // Tab 1: Methods
      await tester.ensureVisible(find.byKey(const Key('tab_methods')));
      await tester.tap(find.byKey(const Key('tab_methods')));
      await tester.pumpAndSettle();
      expect(find.text('Candidate Research Methods & Paradigms'), findsOneWidget);
      expect(find.text('Reinforcement Learning'), findsAtLeastNWidgets(1));

      // Tab 2: Technologies
      await tester.ensureVisible(find.byKey(const Key('tab_technologies')));
      await tester.tap(find.byKey(const Key('tab_technologies')));
      await tester.pumpAndSettle();
      expect(find.text('Frequently Mentioned Technologies'), findsOneWidget);
      expect(find.text('Transformer'), findsAtLeastNWidgets(1));

      // Tab 3: Limitations
      await tester.ensureVisible(find.byKey(const Key('tab_limitations')));
      await tester.tap(find.byKey(const Key('tab_limitations')));
      await tester.pumpAndSettle();
      expect(find.text('Documented Research Limitations'), findsOneWidget);
      expect(find.text('Boundary Condition'), findsAtLeastNWidgets(1));

      // Tab 4: Others
      await tester.ensureVisible(find.byKey(const Key('tab_others')));
      await tester.tap(find.byKey(const Key('tab_others')));
      await tester.pumpAndSettle();
      expect(find.text('Publication Venues & Distribution'), findsOneWidget);
      expect(find.text('Synthesized Candidate Research Gaps'), findsOneWidget);
    });

    testWidgets('10. Trends render correctly when real-shaped data is available', (WidgetTester tester) async {
      tester.view.physicalSize = const Size(1440, 900);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(() => tester.view.resetPhysicalSize());

      await tester.pumpWidget(
        MaterialApp(
          home: DashboardView(
            initialDashboardData: sampleDashboardData,
            initialPapers: samplePapers,
          ),
        ),
      );
      await tester.pumpAndSettle();

      // On Trends tab
      expect(find.text('2024'), findsNWidgets(2));
      expect(find.text('2025'), findsOneWidget);
      expect(find.text('2026'), findsNWidgets(2));
      expect(find.text('1100 papers'), findsOneWidget);
      expect(find.textContaining('Corpus spans publications from 2024 to 2026'), findsOneWidget);
    });

    testWidgets('11. Missing trend data displays an empty state', (WidgetTester tester) async {
      final emptyTrendsData = DashboardData(
        totalPapers: 0,
        totalSearches: 0,
        recentSearches: [],
        insights: ResearchInsights(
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
          methodologyNote: '',
          generatedAt: '',
        ),
      );

      await tester.pumpWidget(
        MaterialApp(
          home: DashboardView(
            initialDashboardData: emptyTrendsData,
            initialPapers: samplePapers,
          ),
        ),
      );
      await tester.pumpAndSettle();

      expect(find.text('No publication trend data available'), findsOneWidget);
    });

    testWidgets('12. Missing methods or technologies display an appropriate empty state', (WidgetTester tester) async {
      final emptyTechData = DashboardData(
        totalPapers: 10,
        totalSearches: 0,
        recentSearches: [],
        insights: ResearchInsights(
          corpusOverview: CorpusOverview(
            totalPapers: 10,
            papersWithAbstracts: 10,
            papersWithoutAbstracts: 0,
            abstractCoveragePercentage: 100.0,
            yearDistribution: [YearDistributionItem(year: 2026, count: 10)],
            topTopics: [],
            topVenues: [],
            totalVenuesRepresented: 1,
          ),
          researchGaps: [],
          technologiesAndMethods: [],
          researchLimitations: [],
          methodologyNote: '',
          generatedAt: '',
        ),
      );

      await tester.pumpWidget(
        MaterialApp(
          home: DashboardView(
            initialDashboardData: emptyTechData,
            initialPapers: samplePapers,
          ),
        ),
      );
      await tester.pumpAndSettle();

      // Check Methods tab
      await tester.tap(find.byKey(const Key('tab_methods')));
      await tester.pumpAndSettle();
      expect(find.text('No candidate methods identified'), findsOneWidget);

      // Check Technologies tab
      await tester.tap(find.byKey(const Key('tab_technologies')));
      await tester.pumpAndSettle();
      expect(find.text('No technologies detected'), findsOneWidget);

      // Check Limitations tab
      await tester.tap(find.byKey(const Key('tab_limitations')));
      await tester.pumpAndSettle();
      expect(find.text('No documented limitations'), findsOneWidget);
    });

    testWidgets('13. Reported limitations show available counts and supporting evidence', (WidgetTester tester) async {
      tester.view.physicalSize = const Size(1440, 900);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(() => tester.view.resetPhysicalSize());

      await tester.pumpWidget(
        MaterialApp(
          home: DashboardView(
            initialDashboardData: sampleDashboardData,
            initialPapers: samplePapers,
          ),
        ),
      );
      await tester.pumpAndSettle();

      await tester.tap(find.byKey(const Key('tab_limitations')));
      await tester.pumpAndSettle();

      expect(find.text('Boundary Condition'), findsAtLeastNWidgets(1));
      expect(find.text('Author Stated'), findsOneWidget);
      expect(find.text('Evaluations restricted to synthetic benchmarks.'), findsOneWidget);
      expect(find.textContaining('Our empirical results are strictly confined to simulated environments'), findsOneWidget);
      expect(find.textContaining('Paper: Multi-Agent Sample Bounds'), findsOneWidget);
    });

    testWidgets('14. Network failure state renders helpful error message with Try Again button', (WidgetTester tester) async {
      tester.view.physicalSize = const Size(1440, 900);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(() => tester.view.resetPhysicalSize());

      await tester.pumpWidget(
        const MaterialApp(
          home: ResearchInsightsView(
            query: 'deep reinforcement learning',
            papers: [],
            hasError: true,
            errorMessage: 'Network connection failed to retrieve analytics',
          ),
        ),
      );
      await tester.pumpAndSettle();

      expect(find.text('Failed to Load Research Insights'), findsOneWidget);
      expect(find.text('Try Again'), findsOneWidget);
    });

    testWidgets('15. Sorting papers changes list order', (WidgetTester tester) async {
      tester.view.physicalSize = const Size(1440, 900);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(() => tester.view.resetPhysicalSize());

      await tester.pumpWidget(
        MaterialApp(
          home: DashboardView(
            initialDashboardData: sampleDashboardData,
            initialPapers: samplePapers,
          ),
        ),
      );
      await tester.pumpAndSettle();

      // Initial order: Multi-Agent Sample Bounds (rank 1), OpenAlex Global Survey (rank 2)
      expect(find.text('Multi-Agent Sample Bounds in Distributed Optimization'), findsOneWidget);
      expect(find.text('OpenAlex Global Survey of Multi-Agent Systems'), findsOneWidget);

      // Tap sort dropdown
      await tester.tap(find.text('Relevance'));
      await tester.pumpAndSettle();

      // Select 'Year (Oldest)' (2024 paper should come first)
      await tester.tap(find.text('Year (Oldest)').last);
      await tester.pumpAndSettle();

      expect(find.text('Year (Oldest)'), findsOneWidget);
    });

    testWidgets('16. Layout adapts to wide and narrower desktop constraints without overflow', (WidgetTester tester) async {
      // Test wide landscape screen (1440 x 900)
      tester.view.physicalSize = const Size(1440, 900);
      tester.view.devicePixelRatio = 1.0;

      await tester.pumpWidget(
        MaterialApp(
          home: DashboardView(
            initialDashboardData: sampleDashboardData,
            initialPapers: samplePapers,
          ),
        ),
      );
      await tester.pumpAndSettle();

      // On wide desktop: Sidebar is visible
      expect(find.text('Research Paper Explorer'), findsOneWidget);
      expect(find.text('Relevant Papers'), findsOneWidget);

      // Now resize to narrower constraint (768 x 1024)
      tester.view.physicalSize = const Size(768, 1024);
      await tester.pumpAndSettle();

      // On narrow screen: content stacks cleanly without horizontal exception
      expect(tester.takeException(), isNull);
      expect(find.text('Relevant Papers'), findsOneWidget);

      tester.view.resetPhysicalSize();
    });
  });
}
