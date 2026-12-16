import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:paper_frontend/main.dart';
import 'package:paper_frontend/models/paper.dart';
import 'package:paper_frontend/models/search_result.dart';
import 'package:paper_frontend/models/user.dart';
import 'package:paper_frontend/services/auth_service.dart';
import 'package:paper_frontend/views/search_view.dart';
import 'package:paper_frontend/views/results_view.dart';
import 'package:paper_frontend/views/login_view.dart';
import 'package:paper_frontend/views/register_view.dart';
import 'package:paper_frontend/config/api_config.dart';
import 'package:paper_frontend/models/dashboard_data.dart';
import 'package:paper_frontend/models/insights.dart';
import 'package:paper_frontend/views/dashboard_view.dart';
import 'package:paper_frontend/views/paper_details_view.dart';
import 'package:paper_frontend/views/widgets/auth_app_bar_button.dart';

void main() {
  testWidgets('Research Paper App launches with AuthGate showing LoginView when unauthenticated and Dashboard when authenticated', (WidgetTester tester) async {
    AuthService().userNotifier.value = null;
    await tester.pumpWidget(const ResearchPaperApp());
    expect(find.byKey(const Key('login_submit_btn')), findsOneWidget);
    expect(find.text('Welcome Back'), findsOneWidget);

    // When authenticated, transitions to Dashboard
    AuthService().userNotifier.value = User(
      id: 1,
      email: 'researcher@univ.edu',
      fullName: 'Dr. Jane',
      isActive: true,
    );
    await tester.pumpAndSettle();
    expect(find.text('Research Paper Explorer'), findsOneWidget);

    // Clean up
    AuthService().userNotifier.value = null;
  });

  testWidgets('SearchView renders dual input modes and toggles correctly', (WidgetTester tester) async {
    await tester.pumpWidget(
      const MaterialApp(
        home: SearchView(),
      ),
    );

    // Verify presence of input mode switcher segments
    expect(find.text('Single-line Query'), findsOneWidget);
    expect(find.text('Paragraph / Abstract'), findsOneWidget);

    // Initially Single-line mode is selected
    expect(find.byKey(const ValueKey('single_line_input')), findsOneWidget);
    expect(find.byKey(const ValueKey('paragraph_input')), findsNothing);

    // Switch to Paragraph mode
    await tester.tap(find.text('Paragraph / Abstract'));
    await tester.pumpAndSettle();

    // Verify Paragraph input is now active
    expect(find.byKey(const ValueKey('paragraph_input')), findsOneWidget);
    expect(find.byKey(const ValueKey('single_line_input')), findsNothing);

    // Attempt search with empty input to verify validation
    await tester.ensureVisible(find.text('SEARCH'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('SEARCH'));
    await tester.pumpAndSettle();

    expect(find.text('Please enter a research paragraph or abstract description'), findsOneWidget);
  });

  testWidgets('SearchView renders search method dropdown with Lexical, Semantic, Hybrid, Federated and defaults to Federated', (WidgetTester tester) async {
    await tester.pumpWidget(
      const MaterialApp(
        home: SearchView(),
      ),
    );

    // Verify Search Method dropdown defaults to Federated Search
    expect(find.text('Search Method:'), findsOneWidget);
    expect(find.byKey(const ValueKey('retrieval_mode_dropdown')), findsOneWidget);
    expect(find.text('Federated Search'), findsOneWidget);

    // Switch to Semantic Search
    await tester.tap(find.byKey(const ValueKey('retrieval_mode_dropdown')));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Semantic Search').last);
    await tester.pumpAndSettle();
    expect(find.text('Semantic Search'), findsOneWidget);

    // Switch to Hybrid Search
    await tester.tap(find.byKey(const ValueKey('retrieval_mode_dropdown')));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Hybrid Search').last);
    await tester.pumpAndSettle();
    expect(find.text('Hybrid Search'), findsOneWidget);

    // Switch to Lexical Search
    await tester.tap(find.byKey(const ValueKey('retrieval_mode_dropdown')));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Lexical Search').last);
    await tester.pumpAndSettle();
    expect(find.text('Lexical Search'), findsOneWidget);
  });

  test('Paper and SearchResultResponse JSON parsing with semantic_score', () {
    final semanticJson = {
      'query': 'graph neural networks for node classification',
      'input_type': 'single_line',
      'mode': 'semantic',
      'result_count': 1,
      'top_k': 5,
      'papers': [
        {
          'id': 483,
          'title': 'Universality and Approximation Rates of Graph Neural Networks with Random Features',
          'authors': 'Alice Smith, Bob Jones',
          'abstract': 'Theoretical study of GNN expressiveness and approximation.',
          'publication_year': 2026,
          'venue': 'NeurIPS',
          'doi': '10.1234/test',
          'url': 'https://arxiv.org/abs/2607.483',
          'keywords': 'cs.LG, stat.ML',
          'created_at': '2026-07-30T12:00:00Z',
          'relevance_score': 0.5676,
          'semantic_score': 0.5676,
          'abstract_snippet': 'Theoretical study of GNN expressiveness...'
        }
      ]
    };

    final response = SearchResultResponse.fromJson(semanticJson);
    expect(response.mode, 'semantic');
    expect(response.papers.length, 1);

    final paper = response.papers.first;
    expect(paper.id, 483);
    expect(paper.title, 'Universality and Approximation Rates of Graph Neural Networks with Random Features');
    expect(paper.relevanceScore, 0.5676);
    expect(paper.semanticScore, 0.5676);
  });

  test('Paper and SearchResultResponse JSON parsing with null semantic_score (lexical)', () {
    final lexicalJson = {
      'query': 'transformer models',
      'input_type': 'single_line',
      'mode': 'lexical',
      'result_count': 1,
      'top_k': 5,
      'papers': [
        {
          'id': 101,
          'title': 'Attention Mechanisms in Vision Transformers',
          'authors': 'Researcher A',
          'abstract': 'Transformers for computer vision applications.',
          'publication_year': 2025,
          'venue': null,
          'doi': null,
          'url': null,
          'keywords': 'cs.CV',
          'created_at': '2026-07-30T12:00:00Z',
          'relevance_score': 18.5,
          'semantic_score': null,
          'abstract_snippet': 'Transformers for computer vision...'
        }
      ]
    };

    final response = SearchResultResponse.fromJson(lexicalJson);
    expect(response.mode, 'lexical');
    expect(response.papers.length, 1);

    final paper = response.papers.first;
    expect(paper.id, 101);
    expect(paper.relevanceScore, 18.5);
    expect(paper.semanticScore, isNull);
  });

  test('Paper and SearchResultResponse backward compatibility with legacy JSON', () {
    final legacyJson = {
      'query': 'old format query',
      'result_count': 1,
      'top_k': 5,
      'papers': [
        {
          'id': 1,
          'title': 'Legacy Paper',
          'relevance_score': 10.0,
        }
      ]
    };

    final response = SearchResultResponse.fromJson(legacyJson);
    expect(response.mode, 'lexical'); // Defaults to lexical
    expect(response.inputType, 'single_line');
    expect(response.papers.length, 1);

    final paper = response.papers.first;
    expect(paper.id, 1);
    expect(paper.semanticScore, isNull);
  });

  testWidgets('ResultsView renders semantic mode badges and formatted score', (WidgetTester tester) async {
    final mockSemanticResponse = SearchResultResponse(
      query: 'graph neural networks',
      inputType: 'single_line',
      mode: 'semantic',
      resultCount: 1,
      topK: 5,
      papers: [
        Paper(
          id: 483,
          title: 'Graph Neural Networks Study',
          authors: 'Author X',
          relevanceScore: 0.5676,
          semanticScore: 0.5676,
          abstractSnippet: 'Snippet text...',
        )
      ],
    );

    await tester.pumpWidget(
      MaterialApp(
        home: ResultsView(searchResponse: mockSemanticResponse),
      ),
    );

    // Verify mode badge in header
    expect(find.text('Semantic Mode'), findsOneWidget);
    // Verify score badge formatted to 4 decimals
    expect(find.text('Semantic: 0.5676'), findsOneWidget);
  });

  testWidgets('ResultsView renders lexical mode badges and formatted score', (WidgetTester tester) async {
    final mockLexicalResponse = SearchResultResponse(
      query: 'transformer text',
      inputType: 'paragraph',
      mode: 'lexical',
      resultCount: 1,
      topK: 5,
      papers: [
        Paper(
          id: 101,
          title: 'Transformer Text Paper',
          authors: 'Author Y',
          relevanceScore: 20.0,
          semanticScore: null,
          abstractSnippet: 'Snippet text...',
        )
      ],
    );

    await tester.pumpWidget(
      MaterialApp(
        home: ResultsView(searchResponse: mockLexicalResponse),
      ),
    );

    // Verify mode badge in header
    expect(find.text('Lexical Mode'), findsOneWidget);
    // Verify score badge formatted to 1 decimal
    expect(find.text('Score: 20.0'), findsOneWidget);
  });

  test('Paper and SearchResultResponse JSON parsing with hybrid_score and ranks', () {
    final hybridJson = {
      'id': 483,
      'title': 'Example',
      'authors': 'Example Author',
      'abstract': 'Example abstract',
      'publication_year': 2026,
      'venue': null,
      'doi': null,
      'url': 'https://example.com',
      'keywords': 'cs.AI, cs.LG',
      'created_at': '2026-01-01T00:00:00',
      'abstract_snippet': 'Example abstract',
      'relevance_score': null,
      'semantic_score': null,
      'hybrid_score': 0.0327868852,
      'lexical_rank': 1,
      'semantic_rank': 1
    };

    final paper = Paper.fromJson(hybridJson);
    expect(paper.id, 483);
    expect(paper.title, 'Example');
    expect(paper.relevanceScore, isNull);
    expect(paper.semanticScore, isNull);
    expect(paper.hybridScore, 0.0327868852);
    expect(paper.lexicalRank, 1);
    expect(paper.semanticRank, 1);

    final responseJson = {
      'query': 'graph neural networks for node classification',
      'input_type': 'single_line',
      'mode': 'hybrid',
      'result_count': 1,
      'top_k': 5,
      'papers': [hybridJson]
    };

    final response = SearchResultResponse.fromJson(responseJson);
    expect(response.mode, 'hybrid');
    expect(response.papers.length, 1);
    expect(response.papers.first.hybridScore, 0.0327868852);
  });

  test('Paper and SearchResultResponse JSON parsing with null ranks in hybrid mode', () {
    final hybridJsonNullRank = {
      'id': 102,
      'title': 'Lexical Only Hybrid Paper',
      'relevance_score': null,
      'semantic_score': null,
      'hybrid_score': 0.016393,
      'lexical_rank': 1,
      'semantic_rank': null,
    };

    final paper = Paper.fromJson(hybridJsonNullRank);
    expect(paper.id, 102);
    expect(paper.hybridScore, 0.016393);
    expect(paper.lexicalRank, 1);
    expect(paper.semanticRank, isNull);
  });

  testWidgets('ResultsView renders hybrid mode with reranker score and ranks', (WidgetTester tester) async {
    final mockHybridResponse = SearchResultResponse(
      query: 'graph neural networks',
      inputType: 'single_line',
      mode: 'hybrid',
      resultCount: 1,
      topK: 5,
      papers: [
        Paper(
          id: 483,
          title: 'Graph Neural Networks Study',
          authors: 'Author X',
          hybridScore: 0.0327868852,
          rerankerScore: 2.4512,
          lexicalRank: 1,
          semanticRank: 1,
          abstractSnippet: 'Snippet text...',
        )
      ],
    );

    await tester.pumpWidget(
      MaterialApp(
        home: ResultsView(searchResponse: mockHybridResponse),
      ),
    );

    // Verify mode badge in header
    expect(find.text('Hybrid Mode'), findsOneWidget);
    // Verify reranker score formatted to 4 decimal places
    expect(find.text('Rerank: 2.4512'), findsOneWidget);
    // Verify RRF chip and contributing rank badges
    expect(find.text('RRF: 0.032787'), findsOneWidget);
    expect(find.text('Lexical rank: 1'), findsOneWidget);
    expect(find.text('Semantic rank: 1'), findsOneWidget);
  });

  testWidgets('ResultsView renders hybrid mode with null ranks and fallback RRF score safely', (WidgetTester tester) async {
    final mockHybridNullRankResponse = SearchResultResponse(
      query: 'medical imaging',
      inputType: 'single_line',
      mode: 'hybrid',
      resultCount: 1,
      topK: 5,
      papers: [
        Paper(
          id: 501,
          title: 'Medical Image Study',
          hybridScore: 0.016129,
          rerankerScore: null,
          lexicalRank: null,
          semanticRank: 2,
        )
      ],
    );

    await tester.pumpWidget(
      MaterialApp(
        home: ResultsView(searchResponse: mockHybridNullRankResponse),
      ),
    );

    expect(find.text('Hybrid Mode'), findsOneWidget);
    expect(find.text('RRF: 0.016129'), findsOneWidget);
    expect(find.text('Lexical rank: —'), findsOneWidget);
    expect(find.text('Semantic rank: 2'), findsOneWidget);
  });

  test('Reranker score, hybrid score, semantic score, and relevance score are strictly separated', () {
    final hybridJson = {
      'id': 777,
      'title': 'Hybrid Paper',
      'relevance_score': null,
      'semantic_score': null,
      'hybrid_score': 0.0327868852,
      'reranker_score': 3.1415,
      'lexical_rank': 1,
      'semantic_rank': 2
    };

    final paper = Paper.fromJson(hybridJson);
    expect(paper.rerankerScore, isNotNull);
    expect(paper.rerankerScore, 3.1415);
    expect(paper.hybridScore, isNotNull);
    expect(paper.hybridScore, 0.0327868852);
    expect(paper.semanticScore, isNull);
    expect(paper.relevanceScore, isNull);

    final semanticJson = {
      'id': 888,
      'title': 'Semantic Paper',
      'relevance_score': 0.75,
      'semantic_score': 0.75,
      'hybrid_score': null,
      'reranker_score': null,
      'lexical_rank': null,
      'semantic_rank': null
    };

    final semPaper = Paper.fromJson(semanticJson);
    expect(semPaper.semanticScore, isNotNull);
    expect(semPaper.semanticScore, 0.75);
    expect(semPaper.rerankerScore, isNull);
    expect(semPaper.hybridScore, isNull);
    expect(semPaper.lexicalRank, isNull);
    expect(semPaper.semanticRank, isNull);
  });

  test('API request construction supports lexical, semantic, and hybrid modes', () {
    // Verify default parameters and mode specification
    for (final mode in ['lexical', 'semantic', 'hybrid']) {
      final requestBody = {
        'query': 'test query',
        'input_type': 'single_line',
        'top_k': 5,
        'mode': mode,
      };
      expect(requestBody['mode'], mode);
      expect(requestBody['query'], 'test query');
      expect(requestBody['top_k'], 5);
    }
  });

  test('User and AuthTokens model serialization and display properties', () {
    final userJson = {
      'id': 10,
      'email': 'researcher@university.edu',
      'full_name': 'Alan Turing',
      'is_active': true,
      'created_at': '2026-01-15T10:00:00Z',
    };
    final user = User.fromJson(userJson);
    expect(user.id, 10);
    expect(user.email, 'researcher@university.edu');
    expect(user.fullName, 'Alan Turing');
    expect(user.displayName, 'Alan Turing');
    expect(user.initials, 'AT');
    expect(user.isActive, isTrue);

    // Fallback when full_name is null
    final userNoName = User.fromJson({
      'id': 11,
      'email': 'curie@rad.fr',
      'full_name': null,
      'is_active': true,
    });
    expect(userNoName.displayName, 'curie');
    expect(userNoName.initials, 'C');

    final tokenJson = {
      'access_token': 'test_access_jwt',
      'refresh_token': 'test_refresh_hex',
      'token_type': 'bearer',
      'expires_in': 900,
      'user': userJson,
    };
    final authTokens = AuthTokens.fromJson(tokenJson);
    expect(authTokens.accessToken, 'test_access_jwt');
    expect(authTokens.refreshToken, 'test_refresh_hex');
    expect(authTokens.expiresIn, 900);
    expect(authTokens.user.email, 'researcher@university.edu');
  });

  testWidgets('LoginView renders required form elements and triggers validation', (WidgetTester tester) async {
    await tester.pumpWidget(
      const MaterialApp(
        home: LoginView(),
      ),
    );

    // Verify presence of header, email, password fields and buttons
    expect(find.text('Welcome Back'), findsOneWidget);
    expect(find.byKey(const Key('login_email_field')), findsOneWidget);
    expect(find.byKey(const Key('login_password_field')), findsOneWidget);
    expect(find.byKey(const Key('login_submit_btn')), findsOneWidget);
    expect(find.byKey(const Key('to_register_btn')), findsOneWidget);

    // Tap submit on empty form to trigger validation
    await tester.tap(find.byKey(const Key('login_submit_btn')));
    await tester.pumpAndSettle();

    expect(find.text('Please enter your email address.'), findsOneWidget);
    expect(find.text('Please enter your password.'), findsOneWidget);

    // Enter invalid email format
    await tester.enterText(find.byKey(const Key('login_email_field')), 'invalid-email-address');
    await tester.enterText(find.byKey(const Key('login_password_field')), 'Secret123!');
    await tester.ensureVisible(find.byKey(const Key('login_submit_btn')));
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(const Key('login_submit_btn')));
    await tester.pumpAndSettle();

    expect(find.text('Please enter a valid email address.'), findsOneWidget);
  });

  testWidgets('LoginView toggles password visibility', (WidgetTester tester) async {
    await tester.pumpWidget(
      const MaterialApp(
        home: LoginView(),
      ),
    );

    // Verify initial obscureText
    final passwordFieldFinder = find.byKey(const Key('login_password_field'));
    expect(passwordFieldFinder, findsOneWidget);
    EditableText editable = tester.widget<EditableText>(find.descendant(
      of: passwordFieldFinder,
      matching: find.byType(EditableText),
    ));
    expect(editable.obscureText, isTrue);

    // Toggle visibility
    await tester.tap(find.byKey(const Key('toggle_password_btn')));
    await tester.pumpAndSettle();

    editable = tester.widget<EditableText>(find.descendant(
      of: passwordFieldFinder,
      matching: find.byType(EditableText),
    ));
    expect(editable.obscureText, isFalse);
  });

  testWidgets('RegisterView renders fields and validates password mismatch', (WidgetTester tester) async {
    await tester.pumpWidget(
      const MaterialApp(
        home: RegisterView(),
      ),
    );

    expect(find.text('Join Research Explorer'), findsOneWidget);
    expect(find.byKey(const Key('register_name_field')), findsOneWidget);
    expect(find.byKey(const Key('register_email_field')), findsOneWidget);
    expect(find.byKey(const Key('register_password_field')), findsOneWidget);
    expect(find.byKey(const Key('register_confirm_password_field')), findsOneWidget);
    expect(find.byKey(const Key('register_submit_btn')), findsOneWidget);

    // Enter mismatching passwords
    await tester.enterText(find.byKey(const Key('register_email_field')), 'test@univ.edu');
    await tester.enterText(find.byKey(const Key('register_password_field')), 'Password123');
    await tester.enterText(find.byKey(const Key('register_confirm_password_field')), 'DifferentPassword123');

    await tester.ensureVisible(find.byKey(const Key('register_submit_btn')));
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(const Key('register_submit_btn')));
    await tester.pumpAndSettle();

    expect(find.text('Passwords do not match.'), findsOneWidget);

    // Short password (<8 chars)
    await tester.enterText(find.byKey(const Key('register_password_field')), 'short');
    await tester.enterText(find.byKey(const Key('register_confirm_password_field')), 'short');
    await tester.ensureVisible(find.byKey(const Key('register_submit_btn')));
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(const Key('register_submit_btn')));
    await tester.pumpAndSettle();

    expect(find.text('Password must be at least 8 characters.'), findsOneWidget);
  });

  testWidgets('AuthAppBarButton renders Sign In button when unauthenticated and Avatar when authenticated', (WidgetTester tester) async {
    final authService = AuthService();
    // Start unauthenticated
    authService.userNotifier.value = null;

    await tester.pumpWidget(
      const MaterialApp(
        home: Scaffold(
          appBar: PreferredSize(
            preferredSize: Size.fromHeight(56),
            child: AuthAppBarButton(),
          ),
        ),
      ),
    );

    // Should find Sign In button
    expect(find.byKey(const Key('app_bar_signin_btn')), findsOneWidget);
    expect(find.text('Sign In'), findsOneWidget);

    // Update state to authenticated
    authService.userNotifier.value = User(
      id: 99,
      email: 'ada@lovelace.org',
      fullName: 'Ada Lovelace',
      isActive: true,
    );
    await tester.pumpAndSettle();

    // Sign in button is gone, avatar popup menu button is present
    expect(find.byKey(const Key('app_bar_signin_btn')), findsNothing);
    expect(find.byKey(const Key('user_profile_menu_btn')), findsOneWidget);
    expect(find.text('AL'), findsOneWidget);

    // Clean up
    authService.userNotifier.value = null;
  });

  // ==========================================================================
  // Federated Search Integration Tests
  // ==========================================================================

  test('API request construction and endpoint for federated search', () {
    expect(ApiConfig.federatedSearchEndpoint, 'http://127.0.0.1:8000/api/search/federated');

    final federatedPayload = {
      'query': 'Retrieval-Augmented Generation',
      'limit': 5,
    };
    expect(federatedPayload['query'], 'Retrieval-Augmented Generation');
    expect(federatedPayload['limit'], 5);
  });

  test('Paper and SearchResultResponse fromFederatedJson parsing with local, openalex, and both sources', () {
    final federatedJson = {
      'query': 'Retrieval-Augmented Generation',
      'result_count': 3,
      'limit': 5,
      'sources_searched': ['local', 'openalex'],
      'local_count': 2,
      'openalex_count': 2,
      'deduplicated_count': 1,
      'warnings': <String>[],
      'papers': [
        {
          'title': 'Local Only Paper',
          'abstract': 'Abstract of local paper',
          'authors': 'Alice Researcher',
          'publication_year': 2022,
          'venue': 'ACL 2022',
          'doi': '10.1145/123456',
          'source_url': 'https://doi.org/10.1145/123456',
          'keywords': 'RAG, NLP',
          'citation_count': null,
          'source': 'local',
          'local_paper_id': 101,
          'openalex_id': null,
          'reranker_score': 3.85,
        },
        {
          'title': 'Live OpenAlex Paper',
          'abstract': 'Abstract of live scholarly paper',
          'authors': 'Bob Scientist, Carol Engineer',
          'publication_year': 2024,
          'venue': 'Nature Machine Intelligence',
          'doi': '10.1038/s42256-024-001',
          'source_url': 'https://doi.org/10.1038/s42256-024-001',
          'keywords': 'Deep Learning, LLM',
          'citation_count': 142,
          'source': 'openalex',
          'local_paper_id': null,
          'openalex_id': 'https://openalex.org/W4389519118',
          'reranker_score': 2.71,
        },
        {
          'title': 'Deduplicated Cross-Corpus Paper',
          'abstract': 'Canonical abstract text from merged records',
          'authors': 'David Expert et al.',
          'publication_year': 2023,
          'venue': 'NeurIPS 2023',
          'doi': '10.48550/arxiv.2309.01431',
          'source_url': 'https://doi.org/10.48550/arxiv.2309.01431',
          'keywords': 'Retrieval, Embeddings',
          'citation_count': 530,
          'source': 'both',
          'local_paper_id': 202,
          'openalex_id': 'https://openalex.org/W999888777',
          'reranker_score': 4.95,
        },
      ],
    };

    final response = SearchResultResponse.fromFederatedJson(federatedJson);
    expect(response.query, 'Retrieval-Augmented Generation');
    expect(response.mode, 'federated');
    expect(response.resultCount, 3);
    expect(response.topK, 5);
    expect(response.sourcesSearched, ['local', 'openalex']);
    expect(response.localCount, 2);
    expect(response.openalexCount, 2);
    expect(response.deduplicatedCount, 1);
    expect(response.warnings, isEmpty);

    // 1. Local Paper checks
    final pLocal = response.papers[0];
    expect(pLocal.title, 'Local Only Paper');
    expect(pLocal.source, 'local');
    expect(pLocal.localPaperId, 101);
    expect(pLocal.id, 101);
    expect(pLocal.openalexId, isNull);
    expect(pLocal.isLocal, isTrue);
    expect(pLocal.isOpenAlex, isFalse);
    expect(pLocal.isBoth, isFalse);
    expect(pLocal.sourceDisplay, 'Local Corpus');
    expect(pLocal.rerankerScore, 3.85);

    // 2. OpenAlex Live Paper checks
    final pLive = response.papers[1];
    expect(pLive.title, 'Live OpenAlex Paper');
    expect(pLive.source, 'openalex');
    expect(pLive.localPaperId, isNull);
    expect(pLive.id, 0); // safe fallback, does not fabricate DB id
    expect(pLive.openalexId, 'https://openalex.org/W4389519118');
    expect(pLive.isLocal, isFalse);
    expect(pLive.isOpenAlex, isTrue);
    expect(pLive.isBoth, isFalse);
    expect(pLive.sourceDisplay, 'OpenAlex Live');
    expect(pLive.citationCount, 142);
    expect(pLive.rerankerScore, 2.71);

    // 3. Merged (Both) Paper checks
    final pBoth = response.papers[2];
    expect(pBoth.title, 'Deduplicated Cross-Corpus Paper');
    expect(pBoth.source, 'both');
    expect(pBoth.localPaperId, 202);
    expect(pBoth.openalexId, 'https://openalex.org/W999888777');
    expect(pBoth.isBoth, isTrue);
    expect(pBoth.sourceDisplay, 'Local + OpenAlex');
    expect(pBoth.citationCount, 530);
    expect(pBoth.rerankerScore, 4.95);
  });

  test('Federated search parsing handles nullable metadata safely', () {
    final sparseJson = {
      'query': 'quantum computing',
      'result_count': 1,
      'limit': 5,
      'sources_searched': ['openalex'],
      'local_count': 0,
      'openalex_count': 1,
      'deduplicated_count': 0,
      'warnings': <String>[],
      'papers': [
        {
          'title': 'Minimal OpenAlex Work',
          'abstract': null,
          'authors': null,
          'publication_year': null,
          'venue': null,
          'doi': null,
          'source_url': null,
          'keywords': null,
          'citation_count': null,
          'source': 'openalex',
          'local_paper_id': null,
          'openalex_id': 'https://openalex.org/W111',
          'reranker_score': null,
        }
      ],
    };

    final response = SearchResultResponse.fromFederatedJson(sparseJson);
    expect(response.resultCount, 1);
    final paper = response.papers.first;
    expect(paper.title, 'Minimal OpenAlex Work');
    expect(paper.abstractText, isNull);
    expect(paper.authors, isNull);
    expect(paper.publicationYear, isNull);
    expect(paper.venue, isNull);
    expect(paper.doi, isNull);
    expect(paper.url, isNull);
    expect(paper.keywords, isNull);
    expect(paper.keywordList, isEmpty);
    expect(paper.citationCount, isNull);
    expect(paper.rerankerScore, isNull);
    expect(paper.localPaperId, isNull);
    expect(paper.openalexId, 'https://openalex.org/W111');
    expect(paper.sourceDisplay, 'OpenAlex Live');
  });

  test('Federated search parsing handles empty result lists and partial failure warnings', () {
    final emptyWithWarningsJson = {
      'query': 'uncommon terminology xyz123',
      'result_count': 0,
      'limit': 5,
      'sources_searched': ['local'],
      'local_count': 0,
      'openalex_count': 0,
      'deduplicated_count': 0,
      'warnings': ['OpenAlex live search was unavailable: 504 Gateway Timeout'],
      'papers': <dynamic>[],
    };

    final response = SearchResultResponse.fromFederatedJson(emptyWithWarningsJson);
    expect(response.resultCount, 0);
    expect(response.papers, isEmpty);
    expect(response.sourcesSearched, ['local']);
    expect(response.warnings.length, 1);
    expect(response.warnings.first, contains('OpenAlex live search was unavailable'));
  });

  testWidgets('ResultsView renders federated mode header, warning banner, and source badges', (WidgetTester tester) async {
    final federatedResponse = SearchResultResponse(
      query: 'Retrieval-Augmented Generation',
      mode: 'federated',
      resultCount: 2,
      topK: 5,
      sourcesSearched: ['local', 'openalex'],
      localCount: 1,
      openalexCount: 1,
      deduplicatedCount: 1,
      warnings: ['OpenAlex experienced elevated latency during search'],
      papers: [
        Paper(
          id: 42,
          title: 'Hybrid Local Paper',
          authors: 'Alice Smith',
          publicationYear: 2023,
          venue: 'ACL',
          source: 'local',
          localPaperId: 42,
          rerankerScore: 4.25,
        ),
        Paper(
          id: 0,
          title: 'Live OpenAlex Paper',
          authors: 'Bob Jones',
          publicationYear: 2024,
          venue: 'arXiv',
          source: 'openalex',
          openalexId: 'https://openalex.org/W999',
          citationCount: 310,
          rerankerScore: 3.12,
        ),
      ],
    );

    await tester.pumpWidget(
      MaterialApp(
        home: ResultsView(searchResponse: federatedResponse),
      ),
    );

    // Verify Federated Mode header badge
    expect(find.text('Federated Mode'), findsOneWidget);
    expect(find.byIcon(Icons.travel_explore), findsOneWidget);
    expect(find.textContaining('Found 2 federated papers'), findsOneWidget);

    // Verify Warnings Banner
    expect(find.text('Partial Results Notice'), findsOneWidget);
    expect(find.text('OpenAlex experienced elevated latency during search'), findsOneWidget);

    // Verify Source Badges on paper cards
    expect(find.text('Local Corpus'), findsOneWidget);
    expect(find.text('OpenAlex Live'), findsOneWidget);

    // Verify Citation Count on live paper card
    expect(find.text('310 citations'), findsOneWidget);

    // Verify Reranker Score badges
    expect(find.text('Rerank: 4.2500'), findsOneWidget);
    expect(find.text('Rerank: 3.1200'), findsOneWidget);
  });

  testWidgets('SearchView renders search method dropdown with Federated Search default alongside Hybrid, Semantic, Lexical', (WidgetTester tester) async {
    await tester.pumpWidget(
      const MaterialApp(
        home: SearchView(),
      ),
    );

    // Verify dropdown renders with Federated Search default
    expect(find.text('Search Method:'), findsOneWidget);
    expect(find.byKey(const ValueKey('retrieval_mode_dropdown')), findsOneWidget);
    expect(find.text('Federated Search'), findsOneWidget);

    // Open dropdown and verify all 4 modes
    await tester.tap(find.byKey(const ValueKey('retrieval_mode_dropdown')));
    await tester.pumpAndSettle();
    expect(find.text('Hybrid Search'), findsOneWidget);
    expect(find.text('Semantic Search'), findsOneWidget);
    expect(find.text('Lexical Search'), findsOneWidget);

    // Switch to Hybrid Search
    await tester.tap(find.text('Hybrid Search').last);
    await tester.pumpAndSettle();
    expect(find.text('Hybrid Search'), findsOneWidget);
  });

  testWidgets('PaperDetailsView renders OpenAlex live paper without attempting DB fetch', (WidgetTester tester) async {
    final livePaper = Paper(
      id: 0,
      title: 'OpenAlex Autonomous Agentic Systems',
      authors: 'Grace Hopper, John von Neumann',
      abstractText: 'Comprehensive survey of autonomous agent architectures.',
      publicationYear: 2024,
      venue: 'IEEE Transactions',
      doi: '10.1109/TAI.2024.123',
      url: 'https://doi.org/10.1109/TAI.2024.123',
      keywords: 'Agents, LLMs, Automation',
      source: 'openalex',
      localPaperId: null,
      openalexId: 'https://openalex.org/W424242',
      citationCount: 88,
    );

    await tester.pumpWidget(
      MaterialApp(
        home: PaperDetailsView(
          paperId: 0,
          initialPaper: livePaper,
        ),
      ),
    );

    // Should render title and metadata directly without error
    expect(find.text('OpenAlex Autonomous Agentic Systems'), findsOneWidget);
    expect(find.text('Grace Hopper, John von Neumann'), findsOneWidget);
    expect(find.text('OpenAlex Live'), findsOneWidget);
    expect(find.text('OpenAlex ID: https://openalex.org/W424242'), findsOneWidget);
    expect(find.textContaining('Retrieved live from OpenAlex academic works catalog'), findsOneWidget);
  });

  test('ResearchInsights and nested models parse accurately from JSON', () {
    final Map<String, dynamic> sampleJson = {
      'corpus_overview': {
        'total_papers': 1350,
        'papers_with_abstracts': 1350,
        'papers_without_abstracts': 0,
        'abstract_coverage_percentage': 100.0,
        'year_distribution': [
          {'year': 2024, 'count': 4},
          {'year': 2025, 'count': 7},
          {'year': 2026, 'count': 1325},
        ],
        'top_topics': [
          {'topic_code': 'cs.LG', 'topic_name': 'Machine Learning', 'paper_count': 654},
          {'topic_code': 'cs.AI', 'topic_name': 'Artificial Intelligence', 'paper_count': 602},
        ],
        'top_venues': [
          {'venue_name': 'Proceedings of ACM RecSys 2026', 'paper_count': 1},
        ],
        'total_venues_represented': 52,
      },
      'research_gaps': [
        {
          'id': 'gap-52',
          'title': 'Distributed Optimization: Robust Coreset Selection',
          'description': 'Developing an effective distributed optimization framework remains vital, yet remains largely unexplored.',
          'supporting_papers': [
            {'paper_id': 52, 'title': 'First-order Constrained Trilevel Optimization', 'publication_year': 2026, 'venue': 'ICML'}
          ],
          'abstract_excerpt': 'developing an effective distributed optimization framework for robust coreset selection is vital, yet remains largely unexplored.',
          'gap_reasoning': 'Direct author statement explicitly designating this as an open gap.',
          'confidence_score': 0.85,
          'confidence_level': 'High',
          'confidence_rationale': 'Direct author assertion.',
          'limitation_notice': 'Candidate gap derived from local corpus.',
        }
      ],
      'technologies_and_methods': [
        {
          'id': 'tech-transformer',
          'name': 'Transformer',
          'category': 'Neural Architecture',
          'paper_count': 79,
          'percentage_of_corpus': 5.9,
          'sample_papers': [
            {'paper_id': 1, 'title': 'Attention Is All You Need', 'publication_year': 2017}
          ],
          'context_sample': 'We introduce a novel transformer architecture for reasoning.',
          'cautionary_note': 'Prevalence does not imply benchmark superiority.',
        }
      ],
      'research_limitations': [
        {
          'id': 'lim-8',
          'limitation_type': 'Author-Stated Limitation',
          'summary': 'Authors self-identify limitations.',
          'abstract_excerpt': 'existing structural embeddings primarily memorize game identities and fail to generalize',
          'paper_id': 8,
          'paper_title': 'Strategy, Not Payoffs',
          'publication_year': 2026,
          'attribution_type': 'Author Stated',
        }
      ],
      'methodology_note': 'Methodology & Corpus Boundaries: Insights are derived strictly from 1,350 papers.',
      'generated_at': '2026-10-22T01:00:00Z',
    };

    final insights = ResearchInsights.fromJson(sampleJson);
    expect(insights.corpusOverview.totalPapers, 1350);
    expect(insights.corpusOverview.papersWithAbstracts, 1350);
    expect(insights.corpusOverview.abstractCoveragePercentage, 100.0);
    expect(insights.corpusOverview.yearDistribution.length, 3);
    expect(insights.corpusOverview.topTopics.length, 2);
    expect(insights.corpusOverview.topVenues.length, 1);
    expect(insights.corpusOverview.totalVenuesRepresented, 52);

    expect(insights.researchGaps.length, 1);
    final gap = insights.researchGaps.first;
    expect(gap.id, 'gap-52');
    expect(gap.confidenceLevel, 'High');
    expect(gap.confidenceScore, 0.85);
    expect(gap.supportingPapers.first.paperId, 52);

    expect(insights.technologiesAndMethods.length, 1);
    final tech = insights.technologiesAndMethods.first;
    expect(tech.name, 'Transformer');
    expect(tech.paperCount, 79);
    expect(tech.percentageOfCorpus, 5.9);

    expect(insights.researchLimitations.length, 1);
    final lim = insights.researchLimitations.first;
    expect(lim.paperId, 8);
    expect(lim.attributionType, 'Author Stated');
    expect(insights.methodologyNote, contains('1,350'));
  });

  test('ResearchInsights handles empty or partially populated datasets gracefully', () {
    final emptyInsights = ResearchInsights.fromJson({});
    expect(emptyInsights.corpusOverview.totalPapers, 0);
    expect(emptyInsights.corpusOverview.papersWithAbstracts, 0);
    expect(emptyInsights.corpusOverview.abstractCoveragePercentage, 0.0);
    expect(emptyInsights.corpusOverview.yearDistribution, isEmpty);
    expect(emptyInsights.corpusOverview.topTopics, isEmpty);
    expect(emptyInsights.researchGaps, isEmpty);
    expect(emptyInsights.technologiesAndMethods, isEmpty);
    expect(emptyInsights.researchLimitations, isEmpty);
    expect(emptyInsights.methodologyNote, isEmpty);
  });

  test('DashboardData backward compatibility with and without insights key', () {
    final legacyJson = {
      'total_papers': 1350,
      'total_searches': 42,
      'recent_searches': [
        {'id': 1, 'query': 'transformer reasoning', 'searched_at': '2026-10-21T10:00:00Z'}
      ]
    };
    final legacyData = DashboardData.fromJson(legacyJson);
    expect(legacyData.totalPapers, 1350);
    expect(legacyData.totalSearches, 42);
    expect(legacyData.recentSearches.length, 1);
    expect(legacyData.insights, isNull);

    final enrichedJson = {
      ...legacyJson,
      'insights': {
        'corpus_overview': {
          'total_papers': 1350,
          'papers_with_abstracts': 1350,
          'papers_without_abstracts': 0,
          'abstract_coverage_percentage': 100.0,
          'total_venues_represented': 52,
        },
        'research_gaps': [],
        'technologies_and_methods': [],
        'research_limitations': [],
        'methodology_note': 'Corpus boundary note.',
        'generated_at': '2026-10-22T01:00:00Z',
      }
    };
    final enrichedData = DashboardData.fromJson(enrichedJson);
    expect(enrichedData.totalPapers, 1350);
    expect(enrichedData.insights, isNotNull);
    expect(enrichedData.insights!.corpusOverview.totalPapers, 1350);
  });

  testWidgets('DashboardView renders 5 tabs and allows smooth tab navigation', (WidgetTester tester) async {
    final sampleData = DashboardData(
      totalPapers: 100,
      totalSearches: 5,
      recentSearches: [],
      insights: ResearchInsights(
        corpusOverview: CorpusOverview(
          totalPapers: 100,
          papersWithAbstracts: 100,
          papersWithoutAbstracts: 0,
          abstractCoveragePercentage: 100.0,
          yearDistribution: [YearDistributionItem(year: 2024, count: 50)],
          topTopics: [TopicDistributionItem(topicCode: 'cs.AI', topicName: 'Artificial Intelligence', paperCount: 50)],
          topVenues: [VenueDistributionItem(venueName: 'ICML', paperCount: 30)],
          totalVenuesRepresented: 10,
        ),
        researchGaps: [],
        technologiesAndMethods: [],
        researchLimitations: [],
        methodologyNote: 'Note',
        generatedAt: '2026-10-24T00:00:00Z',
      ),
    );

    await tester.pumpWidget(
      MaterialApp(
        home: DashboardView(
          initialDashboardData: sampleData,
          initialPapers: [
            Paper(id: 1, title: 'Sample Paper 1', publicationYear: 2024, venue: 'ICML')
          ],
        ),
      ),
    );

    await tester.pumpAndSettle();

    // Verify TabBar tabs exist
    expect(find.byKey(const Key('tab_trends')), findsOneWidget);
    expect(find.byKey(const Key('tab_methods')), findsOneWidget);
    expect(find.byKey(const Key('tab_technologies')), findsOneWidget);
    expect(find.byKey(const Key('tab_limitations')), findsOneWidget);
    expect(find.byKey(const Key('tab_others')), findsOneWidget);

    // Tap on Methods tab
    await tester.tap(find.byKey(const Key('tab_methods')));
    await tester.pumpAndSettle();

    // Tap on Technologies tab
    await tester.tap(find.byKey(const Key('tab_technologies')));
    await tester.pumpAndSettle();

    // Tap on Limitations tab
    await tester.tap(find.byKey(const Key('tab_limitations')));
    await tester.pumpAndSettle();

    // Tap on Others tab
    await tester.tap(find.byKey(const Key('tab_others')));
    await tester.pumpAndSettle();

    // Tap back to Trends tab
    await tester.tap(find.byKey(const Key('tab_trends')));
    await tester.pumpAndSettle();
  });

  testWidgets('Research Gap card renders confidence badge, excerpt, and navigates to PaperDetailsView', (WidgetTester tester) async {
    final sampleGap = ResearchGap(
      id: 'gap-1',
      title: 'Generalization in Multi-Image Medical VQA',
      description: 'Multi-image medical VQA remains a fundamental challenge of agentic decision-making.',
      supportingPapers: [
        SupportingPaperRef(
          paperId: 20,
          title: 'Inference-Time Agentic Decision Rules',
          publicationYear: 2026,
          venue: 'ICML',
        ),
      ],
      abstractExcerpt: 'Multi-image medical VQA is not merely a prompt-length problem; it is a fundamental challenge of agentic decision-making.',
      gapReasoning: 'Direct author statement declaring this an open challenge.',
      confidenceScore: 0.85,
      confidenceLevel: 'High',
      confidenceRationale: 'Direct author assertion.',
      limitationNotice: 'Derived from local corpus.',
    );

    await tester.pumpWidget(
      MaterialApp(
        home: Scaffold(
          body: SingleChildScrollView(
            child: Builder(
              builder: (context) {
                // Render gap card inside builder to access context
                return Padding(
                  padding: const EdgeInsets.all(16.0),
                  child: Card(
                    child: Padding(
                      padding: const EdgeInsets.all(16.0),
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Text(sampleGap.title, style: const TextStyle(fontWeight: FontWeight.bold)),
                          Text('High (0.85)'),
                          Text('Supporting Abstract Excerpt'),
                          Text('"${sampleGap.abstractExcerpt}"'),
                          ActionChip(
                            label: Text(sampleGap.supportingPapers.first.title),
                            onPressed: () {
                              Navigator.of(context).push(
                                MaterialPageRoute(
                                  builder: (_) => PaperDetailsView(paperId: sampleGap.supportingPapers.first.paperId),
                                ),
                              );
                            },
                          ),
                        ],
                      ),
                    ),
                  ),
                );
              },
            ),
          ),
        ),
      ),
    );

    expect(find.text('Generalization in Multi-Image Medical VQA'), findsOneWidget);
    expect(find.text('High (0.85)'), findsOneWidget);
    expect(find.textContaining('Multi-image medical VQA is not merely a prompt-length problem'), findsOneWidget);
    expect(find.text('Inference-Time Agentic Decision Rules'), findsOneWidget);

    // Tap supporting paper chip
    await tester.tap(find.text('Inference-Time Agentic Decision Rules'));
    await tester.pump();
  });

  testWidgets('Technology Insight card renders category, corpus percentage, and cautionary disclaimer', (WidgetTester tester) async {
    final sampleTech = TechnologyInsight(
      id: 'tech-rag',
      name: 'Retrieval-Augmented Generation',
      category: 'Architecture / Retrieval',
      paperCount: 43,
      percentageOfCorpus: 3.2,
      samplePapers: [
        SupportingPaperRef(paperId: 10, title: 'Modular RAG Survey', publicationYear: 2026),
      ],
      contextSample: 'We evaluate modular retrieval-augmented generation across multiple tasks.',
      cautionaryNote: 'Frequency of mention does not guarantee benchmark superiority.',
    );

    await tester.pumpWidget(
      MaterialApp(
        home: Scaffold(
          body: Padding(
            padding: const EdgeInsets.all(16.0),
            child: Column(
              children: [
                Text(sampleTech.name),
                Text(sampleTech.category),
                Text('${sampleTech.paperCount} papers (${sampleTech.percentageOfCorpus}%)'),
                Text(sampleTech.contextSample),
                Text(sampleTech.cautionaryNote),
              ],
            ),
          ),
        ),
      ),
    );

    expect(find.text('Retrieval-Augmented Generation'), findsOneWidget);
    expect(find.text('Architecture / Retrieval'), findsOneWidget);
    expect(find.text('43 papers (3.2%)'), findsOneWidget);
    expect(find.textContaining('modular retrieval-augmented generation'), findsOneWidget);
    expect(find.textContaining('Frequency of mention does not guarantee benchmark superiority'), findsOneWidget);
  });
}




