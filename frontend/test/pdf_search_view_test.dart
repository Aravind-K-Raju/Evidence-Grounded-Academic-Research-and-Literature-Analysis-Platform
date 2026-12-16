import 'dart:typed_data';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:paper_frontend/models/dashboard_data.dart';
import 'package:paper_frontend/models/paper.dart';
import 'package:paper_frontend/models/search_result.dart';
import 'package:paper_frontend/services/api_service.dart';
import 'package:paper_frontend/views/dashboard_view.dart';
import 'package:paper_frontend/views/research_insights_view.dart';
import 'package:paper_frontend/views/search_view.dart';

class _MockPdfSearchApiService extends ApiService {
  bool searchFederatedCalled = false;
  bool searchPapersCalled = false;
  bool searchByPdfCalled = false;
  String? lastMode;
  int? lastTopK;
  String? lastQuery;
  String? lastPdfFilename;
  bool shouldThrow = false;
  String errorMessage = 'This PDF contains insufficient extractable text. Please upload a text-based PDF.';

  @override
  Future<SearchResultResponse> searchFederated(
    String query, {
    int limit = 15,
  }) async {
    if (shouldThrow) throw ApiException(errorMessage, 500);
    searchFederatedCalled = true;
    lastQuery = query;
    lastMode = 'federated';
    lastTopK = limit;
    return SearchResultResponse(
      query: query,
      mode: 'federated',
      resultCount: 1,
      topK: limit,
      papers: [
        Paper(
          id: 0,
          title: 'OpenAlex Federated Topic Result',
          abstractText: 'Addresses the target clinical prediction problem.',
          source: 'openalex',
        ),
      ],
    );
  }

  @override
  Future<SearchResultResponse> searchPapers(
    String query, {
    String inputType = 'single_line',
    int topK = 15,
    String mode = 'hybrid',
  }) async {
    if (shouldThrow) throw ApiException(errorMessage, 500);
    searchPapersCalled = true;
    lastQuery = query;
    lastMode = mode;
    lastTopK = topK;
    return SearchResultResponse(
      query: query,
      inputType: inputType,
      mode: mode,
      resultCount: 1,
      topK: topK,
      papers: [
        Paper(
          id: 42,
          title: 'Local Mode Paper',
          abstractText: 'Relevant local study.',
          source: 'local',
        ),
      ],
    );
  }

  @override
  Future<SearchResultResponse> searchByPdf({
    required Uint8List pdfBytes,
    required String filename,
    String mode = 'federated',
    int topK = 15,
  }) async {
    if (shouldThrow) throw ApiException(errorMessage, 422);
    searchByPdfCalled = true;
    lastPdfFilename = filename;
    lastMode = mode;
    lastTopK = topK;
    return SearchResultResponse(
      query: 'early clinical sepsis detection from patient vitals',
      inputType: 'pdf',
      mode: mode,
      resultCount: 2,
      topK: topK,
      sourceFilename: filename,
      extractedPageCount: 5,
      preparationMethod: 'fallback_extractive',
      papers: [
        Paper(
          id: 12,
          title: 'Logistic Regression for Early Sepsis Risk',
          abstractText: 'Uses regression on hospital vitals.',
          publicationYear: 2024,
          venue: 'AMIA',
          source: 'local',
        ),
        Paper(
          id: 0,
          title: 'Cross-Corpus Sepsis Surveillance Study',
          abstractText: 'Evaluates continuous monitoring.',
          publicationYear: 2025,
          source: 'openalex',
        ),
      ],
    );
  }
}

void main() {
  group('PDF Research Search & Updated SearchView Tests', () {
    testWidgets('1. SearchView defaults to Federated Search dropdown and Top-K 15', (WidgetTester tester) async {
      tester.view.physicalSize = const Size(1440, 900);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(() => tester.view.resetPhysicalSize());

      final mockApi = _MockPdfSearchApiService();
      await tester.pumpWidget(MaterialApp(home: SearchView(apiService: mockApi)));
      await tester.pumpAndSettle();

      // Default dropdown shows Federated Search
      expect(find.byKey(const ValueKey('retrieval_mode_dropdown')), findsOneWidget);
      expect(find.text('Federated Search'), findsOneWidget);

      // Default Top-K chip 15 is selected
      final chip15 = tester.widget<ChoiceChip>(
        find.ancestor(of: find.text('15'), matching: find.byType(ChoiceChip)),
      );
      expect(chip15.selected, isTrue);

      await tester.enterText(find.byKey(const ValueKey('single_line_input')), 'clinical sepsis risk');
      await tester.tap(find.text('SEARCH'));
      await tester.pumpAndSettle();

      expect(mockApi.searchFederatedCalled, isTrue);
      expect(mockApi.lastTopK, 15);
      expect(find.byType(ResearchInsightsView), findsOneWidget);
    });

    testWidgets('2. Dropdown selection supports Federated, Hybrid, Semantic, and Lexical methods', (WidgetTester tester) async {
      tester.view.physicalSize = const Size(1440, 900);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(() => tester.view.resetPhysicalSize());

      for (final entry in <String, String>{
        'Hybrid Search': 'hybrid',
        'Semantic Search': 'semantic',
        'Lexical Search': 'lexical',
      }.entries) {
        final mockApi = _MockPdfSearchApiService();
        await tester.pumpWidget(
          MaterialApp(
            key: ValueKey('app_${entry.value}'),
            home: SearchView(apiService: mockApi),
          ),
        );
        await tester.pumpAndSettle();

        await tester.tap(find.byKey(const ValueKey('retrieval_mode_dropdown')));
        await tester.pumpAndSettle();
        await tester.tap(find.text(entry.key).last);
        await tester.pumpAndSettle();

        await tester.enterText(find.byKey(const ValueKey('single_line_input')), 'topic query');
        await tester.tap(find.text('SEARCH'));
        await tester.pumpAndSettle();

        expect(mockApi.searchPapersCalled, isTrue);
        expect(mockApi.lastMode, entry.value);
        expect(mockApi.lastTopK, 15);
      }
    });

    testWidgets('3. PDF selection, replacement, removal, validation, and successful PDF-based search', (WidgetTester tester) async {
      tester.view.physicalSize = const Size(1440, 900);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(() => tester.view.resetPhysicalSize());

      int pickCount = 0;
      final mockApi = _MockPdfSearchApiService();

      await tester.pumpWidget(
        MaterialApp(
          home: SearchView(
            apiService: mockApi,
            onPickPdf: () async {
              pickCount++;
              if (pickCount == 1) {
                return SelectedPdfFile(
                  name: 'first_paper.pdf',
                  sizeBytes: 2048,
                  bytes: Uint8List.fromList([0x25, 0x50, 0x44, 0x46, 0x2d]),
                );
              }
              return SelectedPdfFile(
                name: 'replacement_paper.pdf',
                sizeBytes: 4096,
                bytes: Uint8List.fromList([0x25, 0x50, 0x44, 0x46, 0x2d]),
              );
            },
          ),
        ),
      );
      await tester.pumpAndSettle();

      // Switch input mode to PDF Paper
      await tester.tap(find.text('PDF Paper'));
      await tester.pumpAndSettle();

      // Submitting without PDF displays validation error
      await tester.tap(find.text('SEARCH'));
      await tester.pumpAndSettle();
      expect(find.textContaining('Please select a PDF research paper'), findsOneWidget);

      // Select first PDF
      await tester.tap(find.byKey(const Key('btn_select_pdf')));
      await tester.pumpAndSettle();
      expect(find.text('first_paper.pdf'), findsOneWidget);

      // Remove PDF
      await tester.tap(find.byKey(const Key('btn_remove_pdf')));
      await tester.pumpAndSettle();
      expect(find.text('first_paper.pdf'), findsNothing);
      expect(find.byKey(const Key('btn_select_pdf')), findsOneWidget);

      // Select then replace PDF
      await tester.tap(find.byKey(const Key('btn_select_pdf')));
      await tester.pumpAndSettle();
      expect(find.text('replacement_paper.pdf'), findsOneWidget);

      // Submit PDF search -> invokes searchByPdf in default Federated mode with Top-K 15
      await tester.tap(find.text('SEARCH'));
      await tester.pumpAndSettle();

      expect(mockApi.searchByPdfCalled, isTrue);
      expect(mockApi.lastPdfFilename, 'replacement_paper.pdf');
      expect(mockApi.lastMode, 'federated');
      expect(mockApi.lastTopK, 15);
      expect(find.byType(ResearchInsightsView), findsOneWidget);
      expect(find.text('Logistic Regression for Early Sepsis Risk'), findsOneWidget);
      expect(find.text('Query: "early clinical sepsis detection from patient vitals"'), findsOneWidget);
    });

    testWidgets('4. Failed PDF search displays server error and stays on SearchView', (WidgetTester tester) async {
      tester.view.physicalSize = const Size(1440, 900);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(() => tester.view.resetPhysicalSize());

      final mockApi = _MockPdfSearchApiService()
        ..shouldThrow = true
        ..errorMessage =
            'This PDF contains insufficient extractable text. Please upload a text-based PDF.';

      await tester.pumpWidget(
        MaterialApp(
          home: SearchView(
            apiService: mockApi,
            onPickPdf: () async => SelectedPdfFile(
              name: 'scanned.pdf',
              sizeBytes: 1024,
              bytes: Uint8List.fromList([0x25, 0x50, 0x44, 0x46, 0x2d]),
            ),
          ),
        ),
      );
      await tester.pumpAndSettle();

      await tester.tap(find.text('PDF Paper'));
      await tester.pumpAndSettle();
      await tester.tap(find.byKey(const Key('btn_select_pdf')));
      await tester.pumpAndSettle();
      await tester.tap(find.text('SEARCH'));
      await tester.pumpAndSettle();

      expect(find.byType(SearchView), findsOneWidget);
      expect(find.byType(ResearchInsightsView), findsNothing);
      expect(
        find.text('This PDF contains insufficient extractable text. Please upload a text-based PDF.'),
        findsOneWidget,
      );
    });

    testWidgets('5. Recent PDF search history replays generated topic/problem query cleanly', (WidgetTester tester) async {
      tester.view.physicalSize = const Size(1440, 900);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(() => tester.view.resetPhysicalSize());

      final mockApi = _MockPdfSearchApiService();
      final pdfHistoryItem = SearchHistoryItem(
        id: 202,
        query: 'early clinical sepsis detection from patient vitals',
        searchedAt: DateTime.now(),
        mode: 'federated',
        topK: 15,
        inputType: 'pdf',
      );
      final homeData = DashboardData(
        totalPapers: 100,
        totalSearches: 1,
        recentSearches: [pdfHistoryItem],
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

      await tester.tap(find.text('early clinical sepsis detection from patient vitals'));
      await tester.pumpAndSettle();

      // Replays generated query with preserved Federated mode and Top-15 without needing original PDF
      expect(mockApi.searchFederatedCalled, isTrue);
      expect(mockApi.lastQuery, 'early clinical sepsis detection from patient vitals');
      expect(mockApi.lastTopK, 15);
    });
  });
}
