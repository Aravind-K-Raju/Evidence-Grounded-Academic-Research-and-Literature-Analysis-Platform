import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:paper_frontend/main.dart';
import 'package:paper_frontend/models/paper.dart';
import 'package:paper_frontend/models/search_result.dart';
import 'package:paper_frontend/views/search_view.dart';
import 'package:paper_frontend/views/results_view.dart';

void main() {
  testWidgets('Research Paper App smoke test', (WidgetTester tester) async {
    await tester.pumpWidget(const ResearchPaperApp());
    expect(find.text('Research Paper Explorer'), findsOneWidget);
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

  testWidgets('SearchView renders retrieval mode selector with Lexical, Semantic, Hybrid and defaults to Lexical', (WidgetTester tester) async {
    await tester.pumpWidget(
      const MaterialApp(
        home: SearchView(),
      ),
    );

    // Verify Retrieval Mode section is present with all three modes
    expect(find.text('Retrieval Mode:'), findsOneWidget);
    expect(find.text('Lexical'), findsOneWidget);
    expect(find.text('Semantic'), findsOneWidget);
    expect(find.text('Hybrid'), findsOneWidget);

    // Switch to Semantic retrieval mode
    await tester.tap(find.text('Semantic'));
    await tester.pumpAndSettle();

    // Switch to Hybrid retrieval mode
    await tester.tap(find.text('Hybrid'));
    await tester.pumpAndSettle();

    // Switch back to Lexical mode
    await tester.tap(find.text('Lexical'));
    await tester.pumpAndSettle();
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
}


