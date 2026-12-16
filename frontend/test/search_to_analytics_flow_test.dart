import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:paper_frontend/models/dashboard_data.dart';
import 'package:paper_frontend/models/paper.dart';
import 'package:paper_frontend/models/search_result.dart';
import 'package:paper_frontend/models/user.dart';
import 'package:paper_frontend/services/api_service.dart';
import 'package:paper_frontend/services/auth_service.dart';
import 'package:paper_frontend/services/insight_extractor.dart';
import 'package:paper_frontend/views/dashboard_view.dart';
import 'package:paper_frontend/views/profile_view.dart';
import 'package:paper_frontend/views/research_insights_view.dart';
import 'package:paper_frontend/views/results_view.dart';
import 'package:paper_frontend/views/search_view.dart';

class MockTrackingApiService extends ApiService {
  bool searchFederatedCalled = false;
  bool searchPapersCalled = false;
  String? lastQuery;
  int? lastLimit;
  int? lastTopK;
  String? lastMode;
  String? lastInputType;
  bool shouldThrow = false;
  String errorMessage = 'Search retrieval failed';
  List<Paper>? overridePapers;

  @override
  Future<SearchResultResponse> searchFederated(
    String query, {
    int limit = 5,
  }) async {
    if (shouldThrow) throw Exception(errorMessage);
    searchFederatedCalled = true;
    lastQuery = query;
    lastLimit = limit;
    final papers = overridePapers ?? [
      Paper(
        id: 999,
        title: 'Federated Search Result Paper',
        authors: 'OpenAlex Author',
        abstractText: 'Federated search returned this paper.',
        publicationYear: 2026,
        venue: 'Federated Venue',
        source: 'openalex',
        rerankerScore: 0.99,
      ),
    ];
    return SearchResultResponse(
      query: query,
      mode: 'federated',
      resultCount: papers.length,
      topK: limit,
      sourcesSearched: const ['local', 'openalex'],
      localCount: 0,
      openalexCount: papers.length,
      papers: papers,
    );
  }

  @override
  Future<SearchResultResponse> searchPapers(
    String query, {
    String inputType = 'single_line',
    int topK = 10,
    String mode = 'hybrid',
  }) async {
    if (shouldThrow) throw Exception(errorMessage);
    searchPapersCalled = true;
    lastQuery = query;
    lastTopK = topK;
    lastMode = mode;
    lastInputType = inputType;
    final papers = overridePapers ?? [
      Paper(
        id: 888,
        title: 'Hybrid Search Result Paper',
        authors: 'Local Author',
        abstractText: 'Hybrid search returned this paper.',
        publicationYear: 2025,
        venue: 'Local Venue',
        source: 'local',
        relevanceScore: 0.95,
      ),
    ];
    return SearchResultResponse(
      query: query,
      inputType: inputType,
      mode: mode,
      resultCount: papers.length,
      topK: topK,
      papers: papers,
    );
  }
}

void main() {
  group('Search-to-Analytics Data Flow and Navigation Tests', () {
    late List<Paper> query1Papers;
    late List<Paper> query2Papers;

    setUp(() {
      query1Papers = [
        Paper(
          id: 201,
          title: 'Deep Q-Learning for Autonomous Navigation',
          authors: 'Alice Johnson, Bob Smith',
          abstractText: 'We study reinforcement learning with deep neural networks for robotics. Standard transformer architectures are adapted for state representation.',
          publicationYear: 2024,
          venue: 'ICRA',
          doi: '10.1109/ICRA.2024.123456',
          url: 'https://doi.org/10.1109/ICRA.2024.123456',
          source: 'local',
          relevanceScore: 0.952,
        ),
        Paper(
          id: 202,
          title: 'Multi-Agent Policy Optimization',
          authors: 'Carol Williams',
          abstractText: 'Our empirical results are strictly confined to simulated environments due to hardware safety constraints. Attention mechanisms are utilized.',
          publicationYear: 2025,
          venue: 'NeurIPS',
          doi: '10.5555/neurips.2025.789',
          url: 'https://neurips.cc/paper/2025/789',
          source: 'openalex',
          citationCount: 45,
          rerankerScore: 0.887,
        ),
      ];

      query2Papers = [
        Paper(
          id: 301,
          title: 'Quantum Key Distribution Networks',
          authors: 'David Chen',
          abstractText: 'We deploy quantum repeaters across metropolitan fiber testbeds.',
          publicationYear: 2026,
          venue: 'IEEE QCE',
          source: 'local',
          relevanceScore: 0.981,
        ),
      ];
    });

    test('1. InsightExtractor computes analytics exclusively from retrieved papers', () {
      final insights = InsightExtractor.extract(query1Papers);

      // Verify year distribution strictly reflects query1 papers (2024: 1, 2025: 1)
      expect(insights.corpusOverview.yearDistribution.length, 2);
      expect(insights.corpusOverview.yearDistribution.any((y) => y.year == 2024 && y.count == 1), isTrue);
      expect(insights.corpusOverview.yearDistribution.any((y) => y.year == 2025 && y.count == 1), isTrue);
      expect(insights.corpusOverview.totalPapers, 2);

      // Verify methods/technologies extracted from query1 abstracts
      final techNames = insights.technologiesAndMethods.map((t) => t.name.toLowerCase()).toList();
      expect(techNames.any((n) => n.contains('reinforcement learning')), isTrue);
      expect(techNames.any((n) => n.contains('transformer') || n.contains('attention')), isTrue);

      // Verify author limitation extracted from simulated environments abstract
      expect(insights.researchLimitations.length, greaterThanOrEqualTo(1));
      expect(insights.researchLimitations.first.limitationType, 'Boundary Condition / Limitation');
      expect(insights.researchLimitations.first.summary, contains('simulated environments'));
    });

    test('2. InsightExtractor returns clean empty structures for zero papers without corpus stats', () {
      final emptyInsights = InsightExtractor.extract([]);

      expect(emptyInsights.corpusOverview.totalPapers, 0);
      expect(emptyInsights.corpusOverview.yearDistribution, isEmpty);
      expect(emptyInsights.corpusOverview.topVenues, isEmpty);
      expect(emptyInsights.technologiesAndMethods, isEmpty);
      expect(emptyInsights.researchLimitations, isEmpty);
      expect(emptyInsights.researchGaps, isEmpty);
    });

    testWidgets('3. ResultsView provides Explore Analytics button that opens ResearchInsightsView', (WidgetTester tester) async {
      tester.view.physicalSize = const Size(1440, 900);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(() => tester.view.resetPhysicalSize());

      final searchResponse = SearchResultResponse(
        query: 'reinforcement learning',
        mode: 'hybrid',
        resultCount: 2,
        topK: 10,
        papers: query1Papers,
      );

      await tester.pumpWidget(
        MaterialApp(
          home: ResultsView(searchResponse: searchResponse),
        ),
      );
      await tester.pumpAndSettle();

      // Verify Explore Analytics action exists in both AppBar and summary banner
      expect(find.byKey(const Key('btn_explore_analytics_appbar')), findsOneWidget);
      expect(find.byKey(const Key('btn_explore_analytics')), findsOneWidget);

      // Tap Explore Analytics
      await tester.tap(find.byKey(const Key('btn_explore_analytics')));
      await tester.pumpAndSettle();

      // Navigates to ResearchInsightsView
      expect(find.byType(ResearchInsightsView), findsOneWidget);
      expect(find.text('Research Insights'), findsOneWidget);
      expect(find.text('Query: "reinforcement learning"'), findsOneWidget);
    });

    testWidgets('4. ResearchInsightsView displays exact query, mode, and paper count', (WidgetTester tester) async {
      tester.view.physicalSize = const Size(1440, 900);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(() => tester.view.resetPhysicalSize());

      await tester.pumpWidget(
        MaterialApp(
          home: ResearchInsightsView(
            query: 'autonomous navigation',
            mode: 'hybrid',
            papers: query1Papers,
            resultCount: 2,
            topK: 10,
          ),
        ),
      );
      await tester.pumpAndSettle();

      // Query strip shows exact query and mode
      expect(find.text('Hybrid Mode'), findsOneWidget);
      expect(find.text('Query: "autonomous navigation"'), findsOneWidget);
      expect(find.text('2 papers analyzed'), findsOneWidget);

      // Exactly the 2 papers are rendered
      expect(find.text('Deep Q-Learning for Autonomous Navigation'), findsOneWidget);
      expect(find.text('Multi-Agent Policy Optimization'), findsOneWidget);
      expect(find.text('Quantum Key Distribution Networks'), findsNothing);
    });

    testWidgets('5. Switching query replaces previous analytics dataset completely', (WidgetTester tester) async {
      tester.view.physicalSize = const Size(1440, 900);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(() => tester.view.resetPhysicalSize());

      // Start with Query 1
      await tester.pumpWidget(
        MaterialApp(
          home: ResearchInsightsView(
            query: 'autonomous navigation',
            mode: 'hybrid',
            papers: query1Papers,
          ),
        ),
      );
      await tester.pumpAndSettle();

      expect(find.text('Deep Q-Learning for Autonomous Navigation'), findsOneWidget);
      expect(find.text('Quantum Key Distribution Networks'), findsNothing);

      // Re-pump with Query 2
      await tester.pumpWidget(
        MaterialApp(
          home: ResearchInsightsView(
            query: 'quantum networks',
            mode: 'semantic',
            papers: query2Papers,
          ),
        ),
      );
      await tester.pumpAndSettle();

      // Query 1 papers must be completely replaced by Query 2 paper
      expect(find.text('Deep Q-Learning for Autonomous Navigation'), findsNothing);
      expect(find.text('Quantum Key Distribution Networks'), findsOneWidget);
      expect(find.text('Semantic Mode'), findsOneWidget);
      expect(find.text('Query: "quantum networks"'), findsOneWidget);
      expect(find.text('1 papers analyzed'), findsOneWidget);
    });

    testWidgets('6. Empty search results display empty state without corpus statistics', (WidgetTester tester) async {
      tester.view.physicalSize = const Size(1440, 900);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(() => tester.view.resetPhysicalSize());

      await tester.pumpWidget(
        const MaterialApp(
          home: ResearchInsightsView(
            query: 'nonexistent topic xyz',
            mode: 'lexical',
            papers: [],
          ),
        ),
      );
      await tester.pumpAndSettle();

      // Must display clean empty results state
      expect(find.text('No retrieved papers available for analysis'), findsOneWidget);
      expect(find.textContaining('returned 0 papers'), findsOneWidget);
      expect(find.text('Back to Search'), findsOneWidget);

      // Must NOT display any tabs or corpus statistics
      expect(find.byKey(const Key('tab_trends')), findsNothing);
      expect(find.byKey(const Key('tab_methods')), findsNothing);
    });

    testWidgets('7. Home page displays recent search queries with one-click search', (WidgetTester tester) async {
      tester.view.physicalSize = const Size(1440, 900);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(() => tester.view.resetPhysicalSize());

      final homeData = DashboardData(
        totalPapers: 100,
        totalSearches: 5,
        recentSearches: [
          SearchHistoryItem(
            id: 1,
            query: 'deep reinforcement learning',
            searchedAt: DateTime.parse('2026-10-24T10:00:00Z'),
          ),
          SearchHistoryItem(
            id: 2,
            query: 'graph neural networks',
            searchedAt: DateTime.parse('2026-10-24T09:30:00Z'),
          ),
        ],
      );

      await tester.pumpWidget(
        MaterialApp(
          home: DashboardView(initialDashboardData: homeData),
        ),
      );
      await tester.pumpAndSettle();

      // Home heading and search metrics
      expect(find.text('Welcome to Research Paper Explorer'), findsOneWidget);
      expect(find.text('Recent Searches'), findsOneWidget);
      expect(find.text('deep reinforcement learning'), findsOneWidget);
      expect(find.text('graph neural networks'), findsOneWidget);

      // Verify corpus-wide analytics tabs are absent from Home page
      expect(find.byKey(const Key('tab_trends')), findsNothing);
      expect(find.byKey(const Key('tab_methods')), findsNothing);
      expect(find.byKey(const Key('tab_technologies')), findsNothing);
    });

    testWidgets('8. Home page displays clean empty state when no recent searches exist', (WidgetTester tester) async {
      tester.view.physicalSize = const Size(1440, 900);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(() => tester.view.resetPhysicalSize());

      final emptyHomeData = DashboardData(
        totalPapers: 100,
        totalSearches: 0,
        recentSearches: [],
      );

      await tester.pumpWidget(
        MaterialApp(
          home: DashboardView(initialDashboardData: emptyHomeData),
        ),
      );
      await tester.pumpAndSettle();

      expect(find.text('No searches conducted yet'), findsOneWidget);
      expect(find.text('Start your first search'), findsOneWidget);
    });

    testWidgets('9. Sidebar contains Home, Search, Saved (muted), Profile, and NOT Research Insights', (WidgetTester tester) async {
      tester.view.physicalSize = const Size(1440, 900);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(() => tester.view.resetPhysicalSize());

      final homeData = DashboardData(totalPapers: 10, totalSearches: 1, recentSearches: []);

      await tester.pumpWidget(
        MaterialApp(
          home: DashboardView(initialDashboardData: homeData),
        ),
      );
      await tester.pumpAndSettle();

      // Verify sidebar items
      expect(find.byKey(const Key('nav_home')), findsOneWidget);
      expect(find.byKey(const Key('nav_search_papers')), findsOneWidget);
      expect(find.byKey(const Key('nav_saved_papers')), findsOneWidget);
      expect(find.byKey(const Key('nav_profile')), findsOneWidget);

      // Research Insights must NOT be in the sidebar
      expect(find.byKey(const Key('nav_research_insights')), findsNothing);
      expect(find.text('Research Insights'), findsNothing);

      // Saved Papers has 'Later' muted badge
      expect(find.text('Later'), findsOneWidget);
    });

    testWidgets('10. Clicking Saved Papers informs user of planned future release', (WidgetTester tester) async {
      tester.view.physicalSize = const Size(1440, 900);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(() => tester.view.resetPhysicalSize());

      final homeData = DashboardData(totalPapers: 10, totalSearches: 1, recentSearches: []);

      await tester.pumpWidget(
        MaterialApp(
          home: DashboardView(initialDashboardData: homeData),
        ),
      );
      await tester.pumpAndSettle();

      // Tap Saved Papers
      await tester.tap(find.byKey(const Key('nav_saved_papers')));
      await tester.pumpAndSettle();

      // Shows informative dialog
      expect(find.text('Saved Papers • Planned for Phase 2'), findsOneWidget);
      expect(find.textContaining('custom collections is scheduled'), findsOneWidget);
      expect(find.text('Got It'), findsOneWidget);

      // Close dialog
      await tester.tap(find.text('Got It'));
      await tester.pumpAndSettle();
      expect(find.text('Saved Papers • Planned for Phase 2'), findsNothing);
    });

    testWidgets('11. ProfileView displays authenticated user details and sign out action', (WidgetTester tester) async {
      tester.view.physicalSize = const Size(1440, 900);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(() => tester.view.resetPhysicalSize());

      // Set sample user in AuthService
      final sampleUser = User(
        id: 77,
        email: 'researcher@academic.edu',
        fullName: 'Dr. Researcher',
        isActive: true,
        createdAt: DateTime.parse('2025-01-15T08:00:00Z'),
      );
      AuthService().userNotifier.value = sampleUser;

      await tester.pumpWidget(
        MaterialApp(
          home: ProfileView(user: sampleUser),
        ),
      );
      await tester.pumpAndSettle();

      // Header and user information
      expect(find.text('User Profile'), findsOneWidget);
      expect(find.text('Dr. Researcher'), findsOneWidget);
      expect(find.text('researcher@academic.edu'), findsOneWidget);
      expect(find.text('ID: #77'), findsOneWidget);
      expect(find.text('Active'), findsOneWidget);
      expect(find.textContaining('Jan 15, 2025'), findsOneWidget);

      // Security cards and sign out button
      expect(find.text('Session & Security'), findsOneWidget);
      expect(find.text('Sign Out of Account'), findsOneWidget);

      // Tap sign out button
      await tester.tap(find.text('Sign Out of Account'));
      await tester.pumpAndSettle();

      // Confirms sign out dialog
      expect(find.text('Sign Out Confirmation'), findsOneWidget);
      expect(find.text('Cancel'), findsOneWidget);
      expect(find.text('Sign Out'), findsOneWidget);
    });

    testWidgets('12. Inline search from ResearchInsightsView in Federated mode invokes searchFederated and updates displayed analytics', (WidgetTester tester) async {
      tester.view.physicalSize = const Size(1440, 900);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(() => tester.view.resetPhysicalSize());

      final mockApi = MockTrackingApiService();
      await tester.pumpWidget(
        MaterialApp(
          home: ResearchInsightsView(
            query: 'prior federated query',
            mode: 'federated',
            papers: query1Papers,
            topK: 10,
            apiService: mockApi,
          ),
        ),
      );
      await tester.pumpAndSettle();

      await tester.enterText(find.byType(TextField), 'quantum federated search');
      await tester.tap(find.byKey(const Key('btn_insights_search')));
      await tester.pumpAndSettle();

      expect(mockApi.searchFederatedCalled, isTrue);
      expect(mockApi.searchPapersCalled, isFalse);
      expect(mockApi.lastQuery, 'quantum federated search');
      expect(mockApi.lastLimit, 10);
      // Stays on ResearchInsightsView and updates query, mode, and papers in place
      expect(find.byType(ResearchInsightsView), findsOneWidget);
      expect(find.text('Federated Search Result Paper'), findsOneWidget);
      expect(find.text('Query: "quantum federated search"'), findsOneWidget);
      expect(find.text('Federated Mode'), findsOneWidget);
    });

    testWidgets('13. Inline search from ResearchInsightsView in Hybrid mode preserves searchPapers and updates displayed analytics', (WidgetTester tester) async {
      tester.view.physicalSize = const Size(1440, 900);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(() => tester.view.resetPhysicalSize());

      final mockApi = MockTrackingApiService();
      await tester.pumpWidget(
        MaterialApp(
          home: ResearchInsightsView(
            query: 'prior hybrid query',
            mode: 'hybrid',
            papers: query1Papers,
            topK: 10,
            apiService: mockApi,
          ),
        ),
      );
      await tester.pumpAndSettle();

      await tester.enterText(find.byType(TextField), 'reinforcement learning hybrid');
      await tester.tap(find.byKey(const Key('btn_insights_search')));
      await tester.pumpAndSettle();

      expect(mockApi.searchFederatedCalled, isFalse);
      expect(mockApi.searchPapersCalled, isTrue);
      expect(mockApi.lastQuery, 'reinforcement learning hybrid');
      expect(mockApi.lastMode, 'hybrid');
      expect(mockApi.lastTopK, 10);
      // Stays on ResearchInsightsView and updates in place
      expect(find.byType(ResearchInsightsView), findsOneWidget);
      expect(find.text('Hybrid Search Result Paper'), findsOneWidget);
      expect(find.text('Query: "reinforcement learning hybrid"'), findsOneWidget);
      expect(find.text('Hybrid Mode'), findsOneWidget);
    });

    testWidgets('14. Successful Lexical search from SearchView navigates directly to ResearchInsightsView', (WidgetTester tester) async {
      tester.view.physicalSize = const Size(1440, 900);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(() => tester.view.resetPhysicalSize());

      final mockApi = MockTrackingApiService();
      await tester.pumpWidget(
        MaterialApp(
          home: SearchView(apiService: mockApi),
        ),
      );
      await tester.pumpAndSettle();

      await tester.tap(find.byKey(const ValueKey('retrieval_mode_dropdown')));
      await tester.pumpAndSettle();
      await tester.tap(find.text('Lexical Search').last);
      await tester.pumpAndSettle();

      await tester.enterText(find.byKey(const ValueKey('single_line_input')), 'graph neural networks');
      await tester.ensureVisible(find.text('SEARCH'));
      await tester.tap(find.text('SEARCH'));
      await tester.pumpAndSettle();

      expect(mockApi.searchPapersCalled, isTrue);
      expect(mockApi.lastQuery, 'graph neural networks');
      expect(mockApi.lastMode, 'lexical');
      expect(mockApi.lastTopK, 15);
      expect(mockApi.lastInputType, 'single_line');
      // Navigates directly to ResearchInsightsView, not ResultsView
      expect(find.byType(ResultsView), findsNothing);
      expect(find.byType(ResearchInsightsView), findsOneWidget);
      expect(find.text('Lexical Mode'), findsOneWidget);
      expect(find.text('Query: "graph neural networks"'), findsOneWidget);
      expect(find.text('Hybrid Search Result Paper'), findsOneWidget);
    });

    testWidgets('15. Successful Semantic search from SearchView navigates directly to ResearchInsightsView', (WidgetTester tester) async {
      tester.view.physicalSize = const Size(1440, 900);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(() => tester.view.resetPhysicalSize());

      final mockApi = MockTrackingApiService();
      await tester.pumpWidget(
        MaterialApp(
          home: SearchView(apiService: mockApi),
        ),
      );
      await tester.pumpAndSettle();

      await tester.tap(find.byKey(const ValueKey('retrieval_mode_dropdown')));
      await tester.pumpAndSettle();
      await tester.tap(find.text('Semantic Search').last);
      await tester.pumpAndSettle();

      await tester.enterText(find.byKey(const ValueKey('single_line_input')), 'transformer attention');
      await tester.ensureVisible(find.text('SEARCH'));
      await tester.tap(find.text('SEARCH'));
      await tester.pumpAndSettle();

      expect(mockApi.searchPapersCalled, isTrue);
      expect(mockApi.lastQuery, 'transformer attention');
      expect(mockApi.lastMode, 'semantic');
      expect(find.byType(ResultsView), findsNothing);
      expect(find.byType(ResearchInsightsView), findsOneWidget);
      expect(find.text('Semantic Mode'), findsOneWidget);
      expect(find.text('Query: "transformer attention"'), findsOneWidget);
    });

    testWidgets('16. Successful Hybrid search from SearchView navigates directly to ResearchInsightsView', (WidgetTester tester) async {
      tester.view.physicalSize = const Size(1440, 900);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(() => tester.view.resetPhysicalSize());

      final mockApi = MockTrackingApiService();
      await tester.pumpWidget(
        MaterialApp(
          home: SearchView(apiService: mockApi),
        ),
      );
      await tester.pumpAndSettle();

      await tester.tap(find.byKey(const ValueKey('retrieval_mode_dropdown')));
      await tester.pumpAndSettle();
      await tester.tap(find.text('Hybrid Search').last);
      await tester.pumpAndSettle();

      await tester.enterText(find.byKey(const ValueKey('single_line_input')), 'hybrid policy search');
      await tester.ensureVisible(find.text('SEARCH'));
      await tester.tap(find.text('SEARCH'));
      await tester.pumpAndSettle();

      expect(mockApi.searchPapersCalled, isTrue);
      expect(mockApi.lastQuery, 'hybrid policy search');
      expect(mockApi.lastMode, 'hybrid');
      expect(find.byType(ResultsView), findsNothing);
      expect(find.byType(ResearchInsightsView), findsOneWidget);
      expect(find.text('Hybrid Mode'), findsOneWidget);
      expect(find.text('Query: "hybrid policy search"'), findsOneWidget);
    });

    testWidgets('17. Successful Federated search from SearchView navigates directly to ResearchInsightsView', (WidgetTester tester) async {
      tester.view.physicalSize = const Size(1440, 900);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(() => tester.view.resetPhysicalSize());

      final mockApi = MockTrackingApiService();
      await tester.pumpWidget(
        MaterialApp(
          home: SearchView(apiService: mockApi),
        ),
      );
      await tester.pumpAndSettle();

      // Federated Search is the default method in the dropdown
      expect(find.text('Federated Search'), findsOneWidget);

      await tester.enterText(find.byKey(const ValueKey('single_line_input')), 'quantum entanglement live');
      await tester.ensureVisible(find.text('SEARCH'));
      await tester.tap(find.text('SEARCH'));
      await tester.pumpAndSettle();

      expect(mockApi.searchFederatedCalled, isTrue);
      expect(mockApi.searchPapersCalled, isFalse);
      expect(mockApi.lastQuery, 'quantum entanglement live');
      expect(mockApi.lastLimit, 15);
      expect(find.byType(ResultsView), findsNothing);
      expect(find.byType(ResearchInsightsView), findsOneWidget);
      expect(find.text('Federated Mode'), findsOneWidget);
      expect(find.text('Query: "quantum entanglement live"'), findsOneWidget);
      expect(find.text('Federated Search Result Paper'), findsOneWidget);
    });

    testWidgets('18. Failed search from SearchView displays error and does NOT navigate to analytics', (WidgetTester tester) async {
      tester.view.physicalSize = const Size(1440, 900);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(() => tester.view.resetPhysicalSize());

      final mockApi = MockTrackingApiService()..shouldThrow = true..errorMessage = 'Server connection timed out';
      await tester.pumpWidget(
        MaterialApp(
          home: SearchView(apiService: mockApi),
        ),
      );
      await tester.pumpAndSettle();

      await tester.enterText(find.byKey(const ValueKey('single_line_input')), 'query triggering error');
      await tester.ensureVisible(find.text('SEARCH'));
      await tester.tap(find.text('SEARCH'));
      await tester.pumpAndSettle();

      expect(find.byType(ResearchInsightsView), findsNothing);
      expect(find.byType(SearchView), findsOneWidget);
      expect(find.textContaining('Server connection timed out'), findsOneWidget);
    });

    testWidgets('19. Empty search result from SearchView navigates to ResearchInsightsView with empty state', (WidgetTester tester) async {
      tester.view.physicalSize = const Size(1440, 900);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(() => tester.view.resetPhysicalSize());

      final mockApi = MockTrackingApiService()..overridePapers = [];
      await tester.pumpWidget(
        MaterialApp(
          home: SearchView(apiService: mockApi),
        ),
      );
      await tester.pumpAndSettle();

      await tester.enterText(find.byKey(const ValueKey('single_line_input')), 'completely unknown term 999');
      await tester.ensureVisible(find.text('SEARCH'));
      await tester.tap(find.text('SEARCH'));
      await tester.pumpAndSettle();

      expect(find.byType(ResearchInsightsView), findsOneWidget);
      expect(find.text('No retrieved papers available for analysis'), findsOneWidget);
      expect(find.textContaining('returned 0 papers'), findsOneWidget);
      expect(find.text('Back to Search'), findsOneWidget);
      expect(find.byKey(const Key('tab_trends')), findsNothing);
    });

    testWidgets('20. Collapsible desktop sidebar toggles between expanded and collapsed modes', (WidgetTester tester) async {
      tester.view.physicalSize = const Size(1440, 900);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(() => tester.view.resetPhysicalSize());

      final homeData = DashboardData(totalPapers: 10, totalSearches: 1, recentSearches: []);

      await tester.pumpWidget(
        MaterialApp(
          home: DashboardView(initialDashboardData: homeData),
        ),
      );
      await tester.pumpAndSettle();

      // Starts expanded: shows labels
      expect(find.text('Home'), findsOneWidget);
      expect(find.text('Search Papers'), findsOneWidget);
      expect(find.byKey(const Key('btn_toggle_sidebar')), findsOneWidget);

      // Tap toggle button to collapse
      await tester.tap(find.byKey(const Key('btn_toggle_sidebar')));
      await tester.pumpAndSettle();

      // Collapsed mode: labels hidden, icons preserved with keys
      expect(find.text('Search Papers'), findsNothing);
      expect(find.byKey(const Key('nav_home')), findsOneWidget);
      expect(find.byKey(const Key('nav_search_papers')), findsOneWidget);
      expect(find.byKey(const Key('nav_saved_papers')), findsOneWidget);
      expect(find.byKey(const Key('nav_profile')), findsOneWidget);

      // Tap toggle button to expand again
      await tester.tap(find.byKey(const Key('btn_toggle_sidebar')));
      await tester.pumpAndSettle();

      // Expanded mode restored
      expect(find.text('Search Papers'), findsOneWidget);
    });

    testWidgets('21. Narrow screen displays mobile AppBar and Drawer instead of desktop sidebar', (WidgetTester tester) async {
      tester.view.physicalSize = const Size(400, 800);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(() => tester.view.resetPhysicalSize());

      final homeData = DashboardData(totalPapers: 10, totalSearches: 1, recentSearches: []);

      await tester.pumpWidget(
        MaterialApp(
          home: DashboardView(initialDashboardData: homeData),
        ),
      );
      await tester.pumpAndSettle();

      // Mobile appbar is visible
      expect(find.text('Research Paper Explorer'), findsOneWidget);

      // Desktop toggle button is not present
      expect(find.byKey(const Key('btn_toggle_sidebar')), findsNothing);

      // Open mobile drawer
      final ScaffoldState state = tester.firstState(find.byType(Scaffold));
      state.openDrawer();
      await tester.pumpAndSettle();

      // Drawer navigation items visible
      expect(find.text('Search Papers'), findsOneWidget);
      expect(find.text('Saved Papers'), findsOneWidget);
    });

    testWidgets('22. Clicking recent search with Top-20 and Federated mode restores exact parameters without resetting to 5', (WidgetTester tester) async {
      tester.view.physicalSize = const Size(1440, 900);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(() => tester.view.resetPhysicalSize());

      final mockApi = MockTrackingApiService();
      final recentItem = SearchHistoryItem(
        id: 101,
        query: 'quantum deep learning',
        searchedAt: DateTime.now().subtract(const Duration(minutes: 15)),
        mode: 'federated',
        topK: 20,
        inputType: 'single_line',
      );

      final homeData = DashboardData(
        totalPapers: 50,
        totalSearches: 5,
        recentSearches: [recentItem],
      );

      await tester.pumpWidget(
        MaterialApp(
          home: DashboardView(
            initialDashboardData: homeData,
            apiService: mockApi,
          ),
        ),
      );
      await tester.pumpAndSettle();

      // Verify badge displays FEDERATED • Top-20
      expect(find.text('FEDERATED • Top-20'), findsOneWidget);
      expect(find.text('quantum deep learning'), findsOneWidget);

      // Tap on recent search item
      await tester.tap(find.text('quantum deep learning'));
      await tester.pumpAndSettle();

      // Navigated to SearchView which auto-triggered search with restored parameters
      expect(mockApi.searchFederatedCalled, isTrue);
      expect(mockApi.lastQuery, 'quantum deep learning');
      expect(mockApi.lastLimit, 20); // Preserved Top-K 20, NOT reset to 5!
    });

    testWidgets('23. Analytics tab bar switches across all 5 tabs and preserves state', (WidgetTester tester) async {
      tester.view.physicalSize = const Size(1000, 800);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(() => tester.view.resetPhysicalSize());

      final testPapers = [
        Paper(
          id: 1,
          title: 'Deep Transformer Architectures for NLP',
          authors: 'Alice Smith',
          abstractText: 'We propose a transformer model using PyTorch and CUDA. However, a major limitation is GPU memory constraint.',
          publicationYear: 2024,
          venue: 'NeurIPS',
          source: 'local',
        ),
      ];

      await tester.pumpWidget(
        MaterialApp(
          home: ResearchInsightsView(
            query: 'transformer',
            mode: 'hybrid',
            papers: testPapers,
          ),
        ),
      );
      await tester.pumpAndSettle();

      // Default is Trends tab
      expect(find.byKey(const Key('tab_trends')), findsOneWidget);
      expect(find.text('Publication Volume by Year'), findsOneWidget);

      // Switch to Methods
      await tester.ensureVisible(find.byKey(const Key('tab_methods')));
      await tester.tap(find.byKey(const Key('tab_methods')));
      await tester.pumpAndSettle();
      expect(find.text('Candidate Research Methods & Paradigms'), findsOneWidget);

      // Switch to Technologies
      await tester.ensureVisible(find.byKey(const Key('tab_technologies')));
      await tester.tap(find.byKey(const Key('tab_technologies')));
      await tester.pumpAndSettle();
      expect(find.text('Frequently Mentioned Technologies'), findsOneWidget);

      // Switch to Limitations
      await tester.ensureVisible(find.byKey(const Key('tab_limitations')));
      await tester.tap(find.byKey(const Key('tab_limitations')));
      await tester.pumpAndSettle();
      expect(find.text('Documented Research Limitations'), findsOneWidget);

      // Switch to Others
      await tester.ensureVisible(find.byKey(const Key('tab_others')));
      await tester.tap(find.byKey(const Key('tab_others')));
      await tester.pumpAndSettle();
      expect(find.text('Publication Venues & Distribution'), findsOneWidget);
    });

    testWidgets('24. InsightExtractor extracts metrics accurately and handles edge cases safely', (WidgetTester tester) async {
      // Test with empty papers list
      final emptyInsights = InsightExtractor.extract([]);
      expect(emptyInsights.corpusOverview.totalPapers, 0);
      expect(emptyInsights.corpusOverview.yearDistribution, isEmpty);
      expect(emptyInsights.technologiesAndMethods, isEmpty);
      expect(emptyInsights.researchLimitations, isEmpty);

      // Test with papers having null abstract and missing year
      final edgePapers = [
        Paper(id: 1, title: 'No Abstract Paper', authors: 'Bob', abstractText: null, publicationYear: null),
        Paper(
          id: 2,
          title: 'Future Work and Constraints',
          authors: 'Charlie',
          abstractText: 'We use reinforcement learning and CNN. The primary limitation is the lack of clinical trials and hardware constraints.',
          publicationYear: 2023,
          venue: 'ICLR',
        ),
      ];
      final insights = InsightExtractor.extract(edgePapers);
      expect(insights.corpusOverview.totalPapers, 2);
      expect(insights.corpusOverview.yearDistribution.length, 1);
      expect(insights.corpusOverview.yearDistribution.first.year, 2023);
      expect(insights.corpusOverview.yearDistribution.first.count, 1);

      // Methods and Technologies detection
      final methodNames = insights.technologiesAndMethods.map((m) => m.name.toLowerCase()).toList();
      expect(methodNames.any((m) => m.contains('reinforcement') || m.contains('cnn')), isTrue);

      // Limitations detection
      expect(insights.researchLimitations.isNotEmpty, isTrue);
      expect(insights.researchLimitations.any((l) => l.paperId == 2), isTrue);
    });
  });
}
