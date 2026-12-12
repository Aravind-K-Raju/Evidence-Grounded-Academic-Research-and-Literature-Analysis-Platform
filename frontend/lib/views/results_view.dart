import 'package:flutter/material.dart';
import '../models/paper.dart';
import '../models/search_result.dart';
import '../utils/url_launcher_util.dart';
import 'paper_details_view.dart';
import 'research_insights_view.dart';

class ResultsView extends StatelessWidget {
  final SearchResultResponse searchResponse;

  const ResultsView({super.key, required this.searchResponse});

  void _openPaperDetails(BuildContext context, Paper paper) {
    Navigator.of(context).push(
      MaterialPageRoute(
        builder: (context) => PaperDetailsView(paperId: paper.id, initialPaper: paper),
      ),
    );
  }

  void _navigateToAnalytics(BuildContext context) {
    Navigator.of(context).push(
      MaterialPageRoute(
        builder: (context) => ResearchInsightsView(
          query: searchResponse.query,
          mode: searchResponse.mode,
          papers: searchResponse.papers,
          resultCount: searchResponse.resultCount,
          topK: searchResponse.topK,
          inputType: searchResponse.inputType,
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final papers = searchResponse.papers;
    final isParagraph = searchResponse.inputType == 'paragraph';
    final isSemantic = searchResponse.mode == 'semantic';
    final isHybrid = searchResponse.mode == 'hybrid';
    final isFederated = searchResponse.mode == 'federated';

    return Scaffold(
      appBar: AppBar(
        title: const Text('Search Results'),
        actions: [
          Padding(
            padding: const EdgeInsets.only(right: 12.0),
            child: FilledButton.icon(
              key: const Key('btn_explore_analytics_appbar'),
              icon: const Icon(Icons.analytics_outlined, size: 16),
              label: const Text('Explore Analytics'),
              style: FilledButton.styleFrom(
                backgroundColor: const Color(0xFF1E3A8A),
                visualDensity: VisualDensity.compact,
              ),
              onPressed: () => _navigateToAnalytics(context),
            ),
          ),
        ],
      ),
      body: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          // Header summary container
          Container(
            width: double.infinity,
            padding: const EdgeInsets.symmetric(horizontal: 20, vertical: 16),
            decoration: BoxDecoration(
              color: theme.colorScheme.surfaceContainerHighest.withAlpha(50),
              border: Border(
                bottom: BorderSide(color: theme.dividerColor.withAlpha(50)),
              ),
            ),
            child: Row(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Row(
                        children: [
                          if (!isFederated) ...[
                            Container(
                              padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 2),
                              decoration: BoxDecoration(
                                color: isParagraph
                                    ? theme.colorScheme.tertiaryContainer
                                    : theme.colorScheme.secondaryContainer,
                                borderRadius: BorderRadius.circular(6),
                              ),
                              child: Row(
                                mainAxisSize: MainAxisSize.min,
                                children: [
                                  Icon(
                                    isParagraph ? Icons.notes : Icons.search,
                                    size: 12,
                                    color: isParagraph
                                        ? theme.colorScheme.onTertiaryContainer
                                        : theme.colorScheme.onSecondaryContainer,
                                  ),
                                  const SizedBox(width: 4),
                                  Text(
                                    isParagraph ? 'Paragraph' : 'Single-line',
                                    style: TextStyle(
                                      fontSize: 11,
                                      fontWeight: FontWeight.bold,
                                      color: isParagraph
                                          ? theme.colorScheme.onTertiaryContainer
                                          : theme.colorScheme.onSecondaryContainer,
                                    ),
                                  ),
                                ],
                              ),
                            ),
                            const SizedBox(width: 6),
                          ],
                          Container(
                            padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 2),
                            decoration: BoxDecoration(
                              color: isFederated
                                  ? theme.colorScheme.tertiaryContainer
                                  : isHybrid
                                      ? theme.colorScheme.secondaryContainer
                                      : isSemantic
                                          ? theme.colorScheme.primaryContainer
                                          : theme.colorScheme.surfaceContainerHighest,
                              borderRadius: BorderRadius.circular(6),
                            ),
                            child: Row(
                              mainAxisSize: MainAxisSize.min,
                              children: [
                                Icon(
                                  isFederated
                                      ? Icons.travel_explore
                                      : isHybrid
                                          ? Icons.hub_outlined
                                          : isSemantic
                                              ? Icons.psychology
                                              : Icons.spellcheck,
                                  size: 12,
                                  color: isFederated
                                      ? theme.colorScheme.onTertiaryContainer
                                      : isHybrid
                                          ? theme.colorScheme.onSecondaryContainer
                                          : isSemantic
                                              ? theme.colorScheme.onPrimaryContainer
                                              : theme.colorScheme.onSurfaceVariant,
                                ),
                                const SizedBox(width: 4),
                                Text(
                                  isFederated
                                      ? 'Federated Mode'
                                      : isHybrid
                                          ? 'Hybrid Mode'
                                          : isSemantic
                                              ? 'Semantic Mode'
                                              : 'Lexical Mode',
                                  style: TextStyle(
                                    fontSize: 11,
                                    fontWeight: FontWeight.bold,
                                    color: isFederated
                                        ? theme.colorScheme.onTertiaryContainer
                                        : isHybrid
                                            ? theme.colorScheme.onSecondaryContainer
                                            : isSemantic
                                                ? theme.colorScheme.onPrimaryContainer
                                                : theme.colorScheme.onSurfaceVariant,
                                  ),
                                ),
                              ],
                            ),
                          ),
                        ],
                      ),
                      const SizedBox(height: 6),
                      Text(
                        'Query: "${searchResponse.query}"',
                        style: theme.textTheme.titleMedium?.copyWith(
                          fontWeight: FontWeight.bold,
                        ),
                        maxLines: isParagraph ? 2 : 1,
                        overflow: TextOverflow.ellipsis,
                      ),
                      const SizedBox(height: 4),
                      Text(
                        isFederated
                            ? 'Found ${searchResponse.resultCount} federated papers • Sources: ${searchResponse.sourcesSearched.isNotEmpty ? searchResponse.sourcesSearched.join(", ") : "local, openalex"}'
                                '${searchResponse.deduplicatedCount > 0 ? " (${searchResponse.deduplicatedCount} merged)" : ""}'
                            : 'Found ${searchResponse.resultCount} matching papers (Top-${searchResponse.topK} ranked)',
                        style: theme.textTheme.bodySmall?.copyWith(
                          color: theme.colorScheme.outline,
                        ),
                      ),
                    ],
                  ),
                ),
                const SizedBox(width: 12),
                Column(
                  crossAxisAlignment: CrossAxisAlignment.end,
                  children: [
                    Container(
                      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 6),
                      decoration: BoxDecoration(
                        color: theme.colorScheme.primaryContainer,
                        borderRadius: BorderRadius.circular(20),
                      ),
                      child: Text(
                        '${searchResponse.resultCount} Results',
                        style: TextStyle(
                          color: theme.colorScheme.primary,
                          fontSize: 12,
                          fontWeight: FontWeight.bold,
                        ),
                      ),
                    ),
                    const SizedBox(height: 8),
                    FilledButton.icon(
                      key: const Key('btn_explore_analytics'),
                      icon: const Icon(Icons.analytics_outlined, size: 14),
                      label: const Text('Research Analytics', style: TextStyle(fontSize: 12)),
                      style: FilledButton.styleFrom(
                        backgroundColor: const Color(0xFF1E3A8A),
                        padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 6),
                        visualDensity: VisualDensity.compact,
                      ),
                      onPressed: () => _navigateToAnalytics(context),
                    ),
                  ],
                ),
              ],
            ),
          ),

          // Optional Warnings Banner (Partial Search Results)
          if (searchResponse.warnings.isNotEmpty)
            Container(
              margin: const EdgeInsets.fromLTRB(16, 12, 16, 0),
              padding: const EdgeInsets.all(12),
              decoration: BoxDecoration(
                color: Colors.amber.withAlpha(25),
                borderRadius: BorderRadius.circular(10),
                border: Border.all(color: Colors.amber.withAlpha(120)),
              ),
              child: Row(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  const Icon(Icons.info_outline, size: 18, color: Colors.orange),
                  const SizedBox(width: 8),
                  Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        const Text(
                          'Partial Results Notice',
                          style: TextStyle(fontWeight: FontWeight.bold, fontSize: 13, color: Colors.brown),
                        ),
                        const SizedBox(height: 2),
                        ...searchResponse.warnings.map(
                          (w) => Text(w, style: const TextStyle(fontSize: 12, color: Colors.brown)),
                        ),
                      ],
                    ),
                  ),
                ],
              ),
            ),

          // Results List
          Expanded(
            child: papers.isEmpty
                ? Center(
                    child: Padding(
                      padding: const EdgeInsets.all(32.0),
                      child: Column(
                        mainAxisAlignment: MainAxisAlignment.center,
                        children: [
                          Icon(Icons.search_off, size: 64, color: theme.colorScheme.outline),
                          const SizedBox(height: 16),
                          Text(
                            'No Matching Papers Found',
                            style: theme.textTheme.titleMedium?.copyWith(
                              fontWeight: FontWeight.bold,
                            ),
                          ),
                          const SizedBox(height: 8),
                          Text(
                            'Try modifying your search terms or using broader keywords.',
                            textAlign: TextAlign.center,
                            style: TextStyle(color: theme.colorScheme.outline),
                          ),
                        ],
                      ),
                    ),
                  )
                : ListView.separated(
                    padding: const EdgeInsets.all(16.0),
                    itemCount: papers.length,
                    separatorBuilder: (_, __) => const SizedBox(height: 14),
                    itemBuilder: (context, index) {
                      final paper = papers[index];
                      final score = paper.relevanceScore ?? 0.0;
                      final String scoreLabel;
                      if (isFederated) {
                        if (paper.rerankerScore != null) {
                          scoreLabel = 'Rerank: ${paper.rerankerScore!.toStringAsFixed(4)}';
                        } else {
                          scoreLabel = 'Federated #${index + 1}';
                        }
                      } else if (isHybrid) {
                        if (paper.rerankerScore != null) {
                          scoreLabel = 'Rerank: ${paper.rerankerScore!.toStringAsFixed(4)}';
                        } else {
                          scoreLabel = 'RRF: ${(paper.hybridScore ?? 0.0).toStringAsFixed(6)}';
                        }
                      } else if (isSemantic) {
                        scoreLabel = 'Semantic: ${(paper.semanticScore ?? score).toStringAsFixed(4)}';
                      } else {
                        scoreLabel = 'Score: ${score.toStringAsFixed(1)}';
                      }

                      return Card(
                        elevation: 0,
                        shape: RoundedRectangleBorder(
                          borderRadius: BorderRadius.circular(16),
                          side: BorderSide(color: theme.dividerColor.withAlpha(50)),
                        ),
                        child: InkWell(
                          borderRadius: BorderRadius.circular(16),
                          onTap: () => _openPaperDetails(context, paper),
                          child: Padding(
                            padding: const EdgeInsets.all(18.0),
                            child: Column(
                              crossAxisAlignment: CrossAxisAlignment.start,
                              children: [
                                // Top row: Rank, Source Badge & Score badge
                                Row(
                                  children: [
                                    Container(
                                      padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 4),
                                      decoration: BoxDecoration(
                                        color: theme.colorScheme.surfaceContainerHighest,
                                        borderRadius: BorderRadius.circular(6),
                                      ),
                                      child: Text(
                                        '#${index + 1}',
                                        style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 12),
                                      ),
                                    ),
                                    // Source badge for federated mode
                                    if (isFederated || paper.source != null) ...[
                                      const SizedBox(width: 8),
                                      Container(
                                        padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
                                        decoration: BoxDecoration(
                                          color: paper.isBoth
                                              ? Colors.deepPurple.withAlpha(25)
                                              : paper.isOpenAlex
                                                  ? Colors.indigo.withAlpha(25)
                                                  : Colors.teal.withAlpha(25),
                                          borderRadius: BorderRadius.circular(8),
                                          border: Border.all(
                                            color: paper.isBoth
                                                ? Colors.deepPurple.withAlpha(120)
                                                : paper.isOpenAlex
                                                    ? Colors.indigo.withAlpha(120)
                                                    : Colors.teal.withAlpha(120),
                                          ),
                                        ),
                                        child: Row(
                                          mainAxisSize: MainAxisSize.min,
                                          children: [
                                            Icon(
                                              paper.isBoth
                                                  ? Icons.verified
                                                  : paper.isOpenAlex
                                                      ? Icons.public
                                                      : Icons.storage,
                                              size: 13,
                                              color: paper.isBoth
                                                  ? Colors.deepPurple
                                                  : paper.isOpenAlex
                                                      ? Colors.indigo
                                                      : Colors.teal,
                                            ),
                                            const SizedBox(width: 4),
                                            Text(
                                              paper.sourceDisplay,
                                              style: TextStyle(
                                                fontWeight: FontWeight.bold,
                                                fontSize: 11,
                                                color: paper.isBoth
                                                    ? Colors.deepPurple
                                                    : paper.isOpenAlex
                                                        ? Colors.indigo
                                                        : Colors.teal,
                                              ),
                                            ),
                                          ],
                                        ),
                                      ),
                                    ],
                                    const Spacer(),
                                    Container(
                                      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
                                      decoration: BoxDecoration(
                                        color: isFederated
                                            ? theme.colorScheme.tertiaryContainer.withAlpha(120)
                                            : isHybrid
                                                ? theme.colorScheme.secondaryContainer.withAlpha(120)
                                                : isSemantic
                                                    ? theme.colorScheme.primaryContainer.withAlpha(120)
                                                    : Colors.amber.withAlpha(40),
                                        borderRadius: BorderRadius.circular(20),
                                        border: Border.all(
                                          color: isFederated
                                              ? theme.colorScheme.tertiary.withAlpha(100)
                                              : isHybrid
                                                  ? theme.colorScheme.secondary.withAlpha(100)
                                                  : isSemantic
                                                      ? theme.colorScheme.primary.withAlpha(100)
                                                      : Colors.amber.withAlpha(120),
                                        ),
                                      ),
                                      child: Row(
                                        mainAxisSize: MainAxisSize.min,
                                        children: [
                                          Icon(
                                            isFederated
                                                ? Icons.auto_awesome
                                                : isHybrid
                                                    ? Icons.hub_outlined
                                                    : isSemantic
                                                        ? Icons.psychology
                                                        : Icons.star,
                                            size: 14,
                                            color: isFederated
                                                ? theme.colorScheme.tertiary
                                                : isHybrid
                                                    ? theme.colorScheme.secondary
                                                    : isSemantic
                                                        ? theme.colorScheme.primary
                                                        : Colors.amber,
                                          ),
                                          const SizedBox(width: 4),
                                          Text(
                                            scoreLabel,
                                            style: TextStyle(
                                              fontWeight: FontWeight.bold,
                                              fontSize: 12,
                                              color: isFederated
                                                  ? theme.colorScheme.tertiary
                                                  : isHybrid
                                                      ? theme.colorScheme.secondary
                                                      : isSemantic
                                                          ? theme.colorScheme.primary
                                                          : Colors.brown,
                                            ),
                                          ),
                                        ],
                                      ),
                                    ),
                                  ],
                                ),

                                if (isHybrid) ...[
                                  const SizedBox(height: 8),
                                  Wrap(
                                    spacing: 8,
                                    runSpacing: 4,
                                    children: [
                                      if (paper.rerankerScore != null && paper.hybridScore != null)
                                        Container(
                                          padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 2),
                                          decoration: BoxDecoration(
                                            color: theme.colorScheme.surfaceContainerHighest.withAlpha(60),
                                            borderRadius: BorderRadius.circular(6),
                                          ),
                                          child: Text(
                                            'RRF: ${paper.hybridScore!.toStringAsFixed(6)}',
                                            style: theme.textTheme.labelSmall?.copyWith(
                                              color: theme.colorScheme.outline,
                                              fontWeight: FontWeight.w600,
                                            ),
                                          ),
                                        ),
                                      Container(
                                        padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 2),
                                        decoration: BoxDecoration(
                                          color: theme.colorScheme.surfaceContainerHighest.withAlpha(60),
                                          borderRadius: BorderRadius.circular(6),
                                        ),
                                        child: Text(
                                          'Lexical rank: ${paper.lexicalRank ?? '—'}',
                                          style: theme.textTheme.labelSmall?.copyWith(
                                            color: theme.colorScheme.outline,
                                            fontWeight: FontWeight.w600,
                                          ),
                                        ),
                                      ),
                                      Container(
                                        padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 2),
                                        decoration: BoxDecoration(
                                          color: theme.colorScheme.surfaceContainerHighest.withAlpha(60),
                                          borderRadius: BorderRadius.circular(6),
                                        ),
                                        child: Text(
                                          'Semantic rank: ${paper.semanticRank ?? '—'}',
                                          style: theme.textTheme.labelSmall?.copyWith(
                                            color: theme.colorScheme.outline,
                                            fontWeight: FontWeight.w600,
                                          ),
                                        ),
                                      ),
                                    ],
                                  ),
                                ],

                                const SizedBox(height: 12),

                                // Title
                                Text(
                                  paper.title,
                                  style: theme.textTheme.titleMedium?.copyWith(
                                    fontWeight: FontWeight.bold,
                                    height: 1.3,
                                  ),
                                ),

                                const SizedBox(height: 8),

                                // Authors & Meta
                                if (paper.authors != null)
                                  Row(
                                    crossAxisAlignment: CrossAxisAlignment.start,
                                    children: [
                                      Icon(Icons.person_outline, size: 16, color: theme.colorScheme.outline),
                                      const SizedBox(width: 6),
                                      Expanded(
                                        child: Text(
                                          paper.authors!,
                                          style: TextStyle(
                                            color: theme.colorScheme.outline,
                                            fontSize: 13,
                                          ),
                                          maxLines: 1,
                                          overflow: TextOverflow.ellipsis,
                                        ),
                                      ),
                                    ],
                                  ),

                                const SizedBox(height: 4),

                                // Venue and Year
                                Row(
                                  children: [
                                    if (paper.publicationYear != null) ...[
                                      Icon(Icons.calendar_today_outlined, size: 14, color: theme.colorScheme.outline),
                                      const SizedBox(width: 4),
                                      Text(
                                        '${paper.publicationYear}',
                                        style: TextStyle(fontSize: 12, color: theme.colorScheme.outline),
                                      ),
                                      const SizedBox(width: 12),
                                    ],
                                    if (paper.citationCount != null) ...[
                                      Icon(Icons.format_quote, size: 14, color: theme.colorScheme.outline),
                                      const SizedBox(width: 4),
                                      Text(
                                        '${paper.citationCount} citations',
                                        style: TextStyle(fontSize: 12, color: theme.colorScheme.outline),
                                      ),
                                      const SizedBox(width: 12),
                                    ],
                                    if (paper.venue != null) ...[
                                      Icon(Icons.apartment_outlined, size: 14, color: theme.colorScheme.outline),
                                      const SizedBox(width: 4),
                                      Expanded(
                                        child: Text(
                                          paper.venue!,
                                          style: TextStyle(fontSize: 12, color: theme.colorScheme.outline),
                                          maxLines: 1,
                                          overflow: TextOverflow.ellipsis,
                                        ),
                                      ),
                                    ],
                                  ],
                                ),

                                const SizedBox(height: 12),

                                // Abstract Snippet
                                if (paper.abstractSnippet != null && paper.abstractSnippet!.isNotEmpty)
                                  Container(
                                    padding: const EdgeInsets.all(12),
                                    decoration: BoxDecoration(
                                      color: theme.colorScheme.surfaceContainerHighest.withAlpha(40),
                                      borderRadius: BorderRadius.circular(10),
                                    ),
                                    child: Text(
                                      paper.abstractSnippet!,
                                      style: theme.textTheme.bodySmall?.copyWith(
                                        fontStyle: FontStyle.italic,
                                        height: 1.4,
                                      ),
                                      maxLines: 3,
                                      overflow: TextOverflow.ellipsis,
                                    ),
                                  ),

                                const SizedBox(height: 14),

                                // Action Buttons: External Link & View Details
                                Row(
                                  mainAxisAlignment: MainAxisAlignment.spaceBetween,
                                  children: [
                                    if (UrlLauncherUtil.hasClickableUrl(url: paper.url, doi: paper.doi))
                                      OutlinedButton.icon(
                                        onPressed: () => UrlLauncherUtil.launchPaper(
                                          context,
                                          url: paper.url,
                                          doi: paper.doi,
                                        ),
                                        icon: const Icon(Icons.open_in_new, size: 14),
                                        label: const Text('External Link'),
                                        style: OutlinedButton.styleFrom(
                                          visualDensity: VisualDensity.compact,
                                          shape: RoundedRectangleBorder(
                                            borderRadius: BorderRadius.circular(10),
                                          ),
                                        ),
                                      )
                                    else
                                      const SizedBox.shrink(),
                                    FilledButton.tonalIcon(
                                      onPressed: () => _openPaperDetails(context, paper),
                                      icon: const Icon(Icons.menu_book, size: 16),
                                      label: const Text('View Details'),
                                      style: FilledButton.styleFrom(
                                        visualDensity: VisualDensity.compact,
                                        shape: RoundedRectangleBorder(
                                          borderRadius: BorderRadius.circular(10),
                                        ),
                                      ),
                                    ),
                                  ],
                                ),
                              ],
                            ),
                          ),
                        ),
                      );
                    },
                  ),
          ),
        ],
      ),
    );
  }
}
