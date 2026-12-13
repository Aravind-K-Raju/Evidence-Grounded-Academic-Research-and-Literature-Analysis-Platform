import 'package:flutter/material.dart';
import '../../models/insights.dart';

/// Displays supporting research papers for a selected methodology or technology,
/// reusing the existing paper-detail navigation callback.
class SupportingPapersPanel extends StatefulWidget {
  final TechnologyInsight item;
  final String kindLabel; // 'Methodology' or 'Technology'
  final List<SupportingPaperRef>? papersOverride;
  final bool isLoading;
  final String? errorMessage;
  final VoidCallback? onRetry;
  final VoidCallback onClearSelection;
  final void Function(SupportingPaperRef paperRef) onOpenPaper;

  const SupportingPapersPanel({
    super.key,
    required this.item,
    required this.kindLabel,
    this.papersOverride,
    this.isLoading = false,
    this.errorMessage,
    this.onRetry,
    required this.onClearSelection,
    required this.onOpenPaper,
  });

  @override
  State<SupportingPapersPanel> createState() => _SupportingPapersPanelState();
}

class _SupportingPapersPanelState extends State<SupportingPapersPanel> {
  final ScrollController _scrollController = ScrollController();

  @override
  void dispose() {
    _scrollController.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final item = widget.item;
    final kindLabel = widget.kindLabel;
    final isLoading = widget.isLoading;
    final errorMessage = widget.errorMessage;
    final papers = widget.papersOverride ?? item.samplePapers;
    final isPartialSample = item.paperCount > papers.length;

    return Container(
      key: Key('supporting_papers_panel_${item.id}'),
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(
        color: const Color(0xFFEFF6FF),
        borderRadius: BorderRadius.circular(10),
        border: Border.all(color: const Color(0xFF93C5FD)),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Wrap(
            alignment: WrapAlignment.spaceBetween,
            crossAxisAlignment: WrapCrossAlignment.center,
            spacing: 10,
            runSpacing: 8,
            children: [
              Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    'Selected $kindLabel: ${item.name}',
                    style: const TextStyle(
                      fontSize: 14,
                      fontWeight: FontWeight.bold,
                      color: Color(0xFF1E3A8A),
                    ),
                  ),
                  const SizedBox(height: 2),
                  Text(
                    '${item.category} • ${item.paperCount} unique ${item.paperCount == 1 ? 'paper' : 'papers'} (${item.percentageOfCorpus}%)',
                    style: const TextStyle(fontSize: 11.5, color: Color(0xFF334155)),
                  ),
                ],
              ),
              OutlinedButton.icon(
                key: const Key('btn_clear_insight_selection'),
                onPressed: widget.onClearSelection,
                icon: const Icon(Icons.close, size: 15),
                label: const Text('Clear selection', style: TextStyle(fontSize: 12)),
                style: OutlinedButton.styleFrom(
                  foregroundColor: const Color(0xFF1E3A8A),
                  side: const BorderSide(color: Color(0xFF93C5FD)),
                  backgroundColor: Colors.white,
                  visualDensity: VisualDensity.compact,
                ),
              ),
            ],
          ),
          if (item.contextSample.isNotEmpty) ...[
            const SizedBox(height: 10),
            Container(
              width: double.infinity,
              padding: const EdgeInsets.all(10),
              decoration: BoxDecoration(
                color: Colors.white,
                borderRadius: BorderRadius.circular(8),
                border: Border.all(color: const Color(0xFFDBEAFE)),
              ),
              child: Text(
                '"${item.contextSample}"',
                style: const TextStyle(
                  fontSize: 11.5,
                  fontStyle: FontStyle.italic,
                  color: Color(0xFF334155),
                ),
              ),
            ),
          ],
          const SizedBox(height: 12),
          Row(
            children: [
              const Text(
                'Supporting Papers',
                style: TextStyle(
                  fontSize: 12.5,
                  fontWeight: FontWeight.bold,
                  color: Color(0xFF0F172A),
                ),
              ),
              if (!isLoading && papers.isNotEmpty) ...[
                const SizedBox(width: 8),
                Flexible(
                  child: Text(
                    isPartialSample
                        ? '(Showing ${papers.length} available sample references of ${item.paperCount})'
                        : '(${papers.length} of ${item.paperCount})',
                    style: const TextStyle(fontSize: 11, color: Color(0xFF64748B)),
                    overflow: TextOverflow.ellipsis,
                  ),
                ),
              ],
            ],
          ),
          const SizedBox(height: 8),
          if (isLoading)
            Padding(
              padding: const EdgeInsets.symmetric(vertical: 12),
              child: Row(
                children: [
                  const SizedBox(
                    width: 16,
                    height: 16,
                    child: CircularProgressIndicator(strokeWidth: 2),
                  ),
                  const SizedBox(width: 10),
                  Expanded(
                    child: Text(
                      'Retrieving all ${item.paperCount} matching papers from corpus...',
                      style: const TextStyle(fontSize: 12, color: Color(0xFF475569)),
                    ),
                  ),
                ],
              ),
            )
          else if (errorMessage != null) ...[
            Container(
              width: double.infinity,
              margin: const EdgeInsets.only(bottom: 10),
              padding: const EdgeInsets.all(10),
              decoration: BoxDecoration(
                color: const Color(0xFFFEF2F2),
                borderRadius: BorderRadius.circular(8),
                border: Border.all(color: const Color(0xFFFECACA)),
              ),
              child: Row(
                children: [
                  const Icon(Icons.error_outline, size: 16, color: Color(0xFFDC2626)),
                  const SizedBox(width: 8),
                  Expanded(
                    child: Text(
                      errorMessage,
                      style: const TextStyle(fontSize: 11.5, color: Color(0xFF991B1B)),
                    ),
                  ),
                  if (widget.onRetry != null)
                    TextButton(
                      key: const Key('btn_retry_supporting_papers'),
                      onPressed: widget.onRetry,
                      style: TextButton.styleFrom(visualDensity: VisualDensity.compact),
                      child: const Text('Retry', style: TextStyle(fontSize: 11.5)),
                    ),
                ],
              ),
            ),
          ],
          if (!isLoading && papers.isEmpty)
            const Text(
              'No supporting paper references available for this entry.',
              style: TextStyle(fontSize: 12, color: Color(0xFF64748B)),
            )
          else if (!isLoading && papers.isNotEmpty)
            _buildPaperList(papers),
        ],
      ),
    );
  }

  Widget _buildPaperList(List<SupportingPaperRef> papers) {
    final item = widget.item;
    final listView = ListView.separated(
      controller: papers.length <= 6 ? null : _scrollController,
      shrinkWrap: papers.length <= 6,
      physics: papers.length <= 6
          ? const NeverScrollableScrollPhysics()
          : const AlwaysScrollableScrollPhysics(),
      itemCount: papers.length,
      separatorBuilder: (_, __) => const SizedBox(height: 8),
      itemBuilder: (context, index) {
        final sp = papers[index];
        final yearText = sp.publicationYear != null
            ? '${sp.publicationYear}'
            : 'Year N/A';
        final venueText =
            (sp.venue != null && sp.venue!.trim().isNotEmpty)
                ? sp.venue!.trim()
                : 'Venue not recorded';

        return InkWell(
          key: Key('supporting_paper_card_${item.id}_${sp.paperId}_$index'),
          onTap: () => widget.onOpenPaper(sp),
          borderRadius: BorderRadius.circular(8),
          child: Container(
            padding: const EdgeInsets.all(12),
            decoration: BoxDecoration(
              color: Colors.white,
              borderRadius: BorderRadius.circular(8),
              border: Border.all(color: const Color(0xFFBFDBFE)),
            ),
            child: Row(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                const Padding(
                  padding: EdgeInsets.only(top: 2),
                  child: Icon(
                    Icons.article_outlined,
                    size: 17,
                    color: Color(0xFF1E3A8A),
                  ),
                ),
                const SizedBox(width: 10),
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        sp.title,
                        style: const TextStyle(
                          fontSize: 12.5,
                          fontWeight: FontWeight.w600,
                          color: Color(0xFF0F172A),
                        ),
                      ),
                      const SizedBox(height: 4),
                      Wrap(
                        spacing: 8,
                        runSpacing: 4,
                        children: [
                          Text(
                            yearText,
                            style: const TextStyle(
                              fontSize: 11,
                              fontWeight: FontWeight.w600,
                              color: Color(0xFF1E3A8A),
                            ),
                          ),
                          const Text(
                            '•',
                            style: TextStyle(color: Color(0xFFCBD5E1)),
                          ),
                          Text(
                            venueText,
                            style: const TextStyle(
                              fontSize: 11,
                              color: Color(0xFF64748B),
                            ),
                          ),
                        ],
                      ),
                    ],
                  ),
                ),
                const SizedBox(width: 8),
                const Icon(
                  Icons.arrow_forward_ios,
                  size: 13,
                  color: Color(0xFF64748B),
                ),
              ],
            ),
          ),
        );
      },
    );

    if (papers.length <= 6) {
      return listView;
    }

    return ConstrainedBox(
      constraints: const BoxConstraints(maxHeight: 420),
      child: Scrollbar(
        controller: _scrollController,
        thumbVisibility: true,
        child: listView,
      ),
    );
  }
}
