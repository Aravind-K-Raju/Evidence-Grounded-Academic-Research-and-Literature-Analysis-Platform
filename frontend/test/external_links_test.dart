import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:paper_frontend/models/paper.dart';
import 'package:paper_frontend/models/search_result.dart';
import 'package:paper_frontend/utils/url_launcher_util.dart';
import 'package:paper_frontend/views/paper_details_view.dart';
import 'package:paper_frontend/views/results_view.dart';

void main() {
  setUp(() {
    UrlLauncherUtil.launcherOverride = null;
  });

  tearDown(() {
    UrlLauncherUtil.launcherOverride = null;
  });

  group('UrlLauncherUtil Unit Tests', () {
    test('1. Validates bare DOIs and normalizes to https://doi.org/...', () {
      expect(UrlLauncherUtil.isBareDoi('10.1145/3626772.3657890'), isTrue);
      expect(UrlLauncherUtil.isBareDoi('10.1007/978-3-031-05936-0_1'), isTrue);
      expect(UrlLauncherUtil.isBareDoi('https://doi.org/10.1145/3626772'), isFalse);
      expect(UrlLauncherUtil.isBareDoi('not-a-doi'), isFalse);

      final normalized1 = UrlLauncherUtil.normalizeDoi('10.1145/3626772.3657890');
      expect(normalized1, equals(Uri.parse('https://doi.org/10.1145/3626772.3657890')));

      final normalized2 = UrlLauncherUtil.normalizeDoi('doi:10.1016/j.jbi.2021.103984');
      expect(normalized2, equals(Uri.parse('https://doi.org/10.1016/j.jbi.2021.103984')));

      final normalized3 = UrlLauncherUtil.normalizeDoi('DOI: 10.1000/182');
      expect(normalized3, equals(Uri.parse('https://doi.org/10.1000/182')));
    });

    test('2. Handles existing DOI URLs without duplicating prefix', () {
      final doiUrl1 = UrlLauncherUtil.normalizeDoi('https://doi.org/10.1145/3626772.3657890');
      expect(doiUrl1, equals(Uri.parse('https://doi.org/10.1145/3626772.3657890')));

      final doiUrl2 = UrlLauncherUtil.normalizeDoi('doi.org/10.1145/3626772.3657890');
      expect(doiUrl2, equals(Uri.parse('https://doi.org/10.1145/3626772.3657890')));

      final doiUrl3 = UrlLauncherUtil.normalizeDoi('dx.doi.org/10.1145/3626772');
      expect(doiUrl3, equals(Uri.parse('https://doi.org/10.1145/3626772')));
    });

    test('3. Rejects unsupported URL schemes, malicious input, and malformed strings', () {
      expect(UrlLauncherUtil.normalizeUrl('javascript:alert(1)'), isNull);
      expect(UrlLauncherUtil.normalizeUrl('file:///etc/passwd'), isNull);
      expect(UrlLauncherUtil.normalizeUrl('data:text/html,<script>'), isNull);
      expect(UrlLauncherUtil.normalizeUrl('http://'), isNull);
      expect(UrlLauncherUtil.normalizeUrl('   '), isNull);
      expect(UrlLauncherUtil.normalizeUrl(null), isNull);

      // Rejects non-DOI URLs passed to normalizeDoi
      expect(UrlLauncherUtil.normalizeDoi('https://malicious.example.com/phish'), isNull);
      expect(UrlLauncherUtil.normalizeDoi('javascript:alert(1)'), isNull);
    });

    test('4. Prefers canonical paper URL when available and falls back to DOI', () {
      final preferred = UrlLauncherUtil.resolvePaperUrl(
        url: 'https://arxiv.org/abs/2301.00001',
        doi: '10.1145/3626772',
      );
      expect(preferred, equals(Uri.parse('https://arxiv.org/abs/2301.00001')));

      // When canonical URL is absent or invalid, falls back to bare DOI
      final fallback = UrlLauncherUtil.resolvePaperUrl(
        url: 'javascript:void(0)',
        doi: '10.1145/3626772',
      );
      expect(fallback, equals(Uri.parse('https://doi.org/10.1145/3626772')));

      // When both are missing or invalid
      final none = UrlLauncherUtil.resolvePaperUrl(url: null, doi: null);
      expect(none, isNull);
      expect(UrlLauncherUtil.hasClickableUrl(url: null, doi: null), isFalse);
    });

    testWidgets('5a. Handles browser launch success', (WidgetTester tester) async {
      Uri? recordedUri;
      UrlLauncherUtil.launcherOverride = (uri) async {
        recordedUri = uri;
        return true;
      };

      await tester.pumpWidget(
        MaterialApp(
          home: Scaffold(
            body: Builder(
              builder: (context) => ElevatedButton(
                onPressed: () => UrlLauncherUtil.launchExternalUri(
                  context,
                  Uri.parse('https://example.com/test-paper'),
                ),
                child: const Text('Launch Success'),
              ),
            ),
          ),
        ),
      );

      await tester.tap(find.text('Launch Success'));
      await tester.pumpAndSettle();
      expect(recordedUri, equals(Uri.parse('https://example.com/test-paper')));
    });

    testWidgets('5b. Handles browser launch failure reporting via SnackBar', (WidgetTester tester) async {
      UrlLauncherUtil.launcherOverride = (uri) async => false;

      await tester.pumpWidget(
        MaterialApp(
          home: Scaffold(
            body: Builder(
              builder: (context) => ElevatedButton(
                onPressed: () => UrlLauncherUtil.launchExternalUri(
                  context,
                  Uri.parse('https://example.com/failed-paper'),
                ),
                child: const Text('Launch Failure'),
              ),
            ),
          ),
        ),
      );

      await tester.tap(find.text('Launch Failure'));
      await tester.pumpAndSettle();
      expect(find.textContaining('Unable to open link in external browser'), findsOneWidget);
    });

    testWidgets('5c. Handles browser launch exceptions gracefully without crashing', (WidgetTester tester) async {
      UrlLauncherUtil.launcherOverride = (uri) async => throw Exception('Browser process crashed');

      await tester.pumpWidget(
        MaterialApp(
          home: Scaffold(
            body: Builder(
              builder: (context) => ElevatedButton(
                onPressed: () => UrlLauncherUtil.launchExternalUri(
                  context,
                  Uri.parse('https://example.com/exception-paper'),
                ),
                child: const Text('Launch Exception'),
              ),
            ),
          ),
        ),
      );

      await tester.tap(find.text('Launch Exception'));
      await tester.pumpAndSettle();
      expect(find.textContaining('Failed to launch browser: Exception: Browser process crashed'), findsOneWidget);
    });
  });

  group('PaperDetailsView External Link Widget Tests', () {
    testWidgets('6. Paper with valid HTTPS URL and bare DOI displays clickable URL card and clickable DOI chip', (WidgetTester tester) async {
      Uri? launchedUri;
      UrlLauncherUtil.launcherOverride = (uri) async {
        launchedUri = uri;
        return true;
      };

      final paper = Paper(
        id: 101,
        title: 'Deep Residual Learning for Image Recognition',
        abstractText: 'Residual networks are easier to optimize.',
        authors: 'Kaiming He, Xiangyu Zhang',
        venue: 'CVPR',
        publicationYear: 2016,
        url: 'https://arxiv.org/abs/1512.03385',
        doi: '10.1109/CVPR.2016.90',
        keywords: 'deep learning, resnet',
      );

      await tester.pumpWidget(
        MaterialApp(
          home: PaperDetailsView(paperId: 0, initialPaper: paper),
        ),
      );
      await tester.pumpAndSettle();

      // Check title and details
      expect(find.text('Deep Residual Learning for Image Recognition'), findsOneWidget);
      expect(find.text('Source URL'), findsOneWidget);
      expect(find.text('https://arxiv.org/abs/1512.03385'), findsOneWidget);
      expect(find.text('Tap to open in external browser'), findsOneWidget);
      expect(find.text('DOI: 10.1109/CVPR.2016.90'), findsOneWidget);

      // Tap Source URL card
      await tester.tap(find.text('https://arxiv.org/abs/1512.03385'));
      await tester.pumpAndSettle();
      expect(launchedUri, equals(Uri.parse('https://arxiv.org/abs/1512.03385')));

      // Tap DOI chip
      launchedUri = null;
      await tester.tap(find.text('DOI: 10.1109/CVPR.2016.90'));
      await tester.pumpAndSettle();
      expect(launchedUri, equals(Uri.parse('https://doi.org/10.1109/CVPR.2016.90')));
    });

    testWidgets('7. Paper with only a bare DOI displays clickable External DOI Link card and DOI chip', (WidgetTester tester) async {
      Uri? launchedUri;
      UrlLauncherUtil.launcherOverride = (uri) async {
        launchedUri = uri;
        return true;
      };

      final paper = Paper(
        id: 102,
        title: 'Attention Is All You Need',
        abstractText: 'We introduce the Transformer model.',
        authors: 'Vaswani et al.',
        doi: '10.5555/3295222.3295349',
      );

      await tester.pumpWidget(
        MaterialApp(
          home: PaperDetailsView(paperId: 0, initialPaper: paper),
        ),
      );
      await tester.pumpAndSettle();

      expect(find.text('External DOI Link'), findsOneWidget);
      expect(find.text('https://doi.org/10.5555/3295222.3295349'), findsOneWidget);

      await tester.tap(find.text('https://doi.org/10.5555/3295222.3295349'));
      await tester.pumpAndSettle();
      expect(launchedUri, equals(Uri.parse('https://doi.org/10.5555/3295222.3295349')));
    });

    testWidgets('8. Paper with neither URL nor DOI does NOT display external link card or broken controls', (WidgetTester tester) async {
      final paper = Paper(
        id: 103,
        title: 'Corpus Internal Note Without Links',
        abstractText: 'Internal report with no external links or identifiers.',
      );

      await tester.pumpWidget(
        MaterialApp(
          home: PaperDetailsView(paperId: 0, initialPaper: paper),
        ),
      );
      await tester.pumpAndSettle();

      expect(find.text('Source URL'), findsNothing);
      expect(find.text('External DOI Link'), findsNothing);
      expect(find.text('Tap to open in external browser'), findsNothing);
      expect(find.byIcon(Icons.fingerprint), findsNothing);
    });

    testWidgets('9. Paper with unsupported scheme (javascript:) does not render clickable link card', (WidgetTester tester) async {
      final paper = Paper(
        id: 104,
        title: 'Untrusted Paper with Script Scheme',
        abstractText: 'Testing defense against dangerous scheme execution.',
        url: 'javascript:alert(document.cookie)',
      );

      await tester.pumpWidget(
        MaterialApp(
          home: PaperDetailsView(paperId: 0, initialPaper: paper),
        ),
      );
      await tester.pumpAndSettle();

      expect(find.text('Source URL'), findsNothing);
      expect(find.text('Tap to open in external browser'), findsNothing);
    });
  });

  group('ResultsView External Link and Navigation Preservation Tests', () {
    testWidgets('10. ResultsView renders External Link button for local and OpenAlex papers with valid links', (WidgetTester tester) async {
      final localPaper = Paper(
        id: 1,
        title: 'Local Hybrid Paper',
        abstractText: 'Local paper abstract.',
        source: 'local',
        url: 'https://local-archive.edu/paper1',
      );

      final openAlexPaper = Paper(
        id: 0,
        title: 'OpenAlex Live Paper',
        abstractText: 'OpenAlex live paper abstract.',
        source: 'openalex',
        openalexId: 'W99887766',
        doi: '10.1038/s41586-020-2649-2',
      );

      final noLinkPaper = Paper(
        id: 3,
        title: 'Paper Without Links',
        abstractText: 'No link abstract.',
        source: 'local',
      );

      final response = SearchResultResponse(
        query: 'machine learning',
        inputType: 'single_line',
        resultCount: 3,
        topK: 5,
        papers: [localPaper, openAlexPaper, noLinkPaper],
        mode: 'federated',
      );

      await tester.pumpWidget(
        MaterialApp(
          home: ResultsView(searchResponse: response),
        ),
      );
      await tester.pumpAndSettle();

      // We should see two 'External Link' buttons and three 'View Details' buttons
      expect(find.text('External Link'), findsNWidgets(2));
      expect(find.text('View Details'), findsNWidgets(3));
      expect(find.text('Local Corpus'), findsNWidgets(2));
      expect(find.text('OpenAlex Live'), findsOneWidget);
    });

    testWidgets('11. Tapping External Link button launches browser without navigating to PaperDetailsView', (WidgetTester tester) async {
      Uri? launchedUri;
      UrlLauncherUtil.launcherOverride = (uri) async {
        launchedUri = uri;
        return true;
      };

      final paper = Paper(
        id: 1,
        title: 'Standalone Action Verification Paper',
        abstractText: 'Verifying click isolation between card row and external link button.',
        url: 'https://acm.org/papers/12345',
      );

      final response = SearchResultResponse(
        query: 'action isolation',
        inputType: 'single_line',
        resultCount: 1,
        topK: 5,
        papers: [paper],
        mode: 'lexical',
      );

      await tester.pumpWidget(
        MaterialApp(
          home: ResultsView(searchResponse: response),
        ),
      );
      await tester.pumpAndSettle();

      // Tap the External Link button
      await tester.tap(find.text('External Link'));
      await tester.pumpAndSettle();

      // Should have launched the external URL
      expect(launchedUri, equals(Uri.parse('https://acm.org/papers/12345')));

      // Should NOT have navigated to PaperDetailsView
      expect(find.byType(PaperDetailsView), findsNothing);
      expect(find.byType(ResultsView), findsOneWidget);

      // Now tap 'View Details' or the card row
      await tester.tap(find.text('View Details'));
      await tester.pumpAndSettle();

      // Now we ARE on PaperDetailsView
      expect(find.byType(PaperDetailsView), findsOneWidget);
    });
  });
}
