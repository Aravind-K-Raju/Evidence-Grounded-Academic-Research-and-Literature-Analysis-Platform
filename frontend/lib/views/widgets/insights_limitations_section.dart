import 'package:flutter/material.dart';
import '../../models/insights.dart';
import 'insights_charts.dart';

/// Limitations section widget implementing:
/// - C1: Categorized limitation distribution chart
/// - C2: Frequency of recurring limitation categories/attributions (without unimplemented clustering)
/// - C3: Supporting paper references with attribution distinction
/// - C4: Clickable navigation to PaperDetailsView
/// Explicitly excludes limitation trends over time per Phase 1 specification.
class InsightsLimitationsSection extends StatefulWidget {
  final List<ResearchLimitation> limitations;
  final void Function(int paperId, String paperTitle, int? year) onOpenPaper;

  const InsightsLimitationsSection({
    super.key,
    required this.limitations,
    required this.onOpenPaper,
  });

  @override
  State<InsightsLimitationsSection> createState() =>
      _InsightsLimitationsSectionState();
}

class _InsightsLimitationsSectionState
    extends State<InsightsLimitationsSection> {
  String? _selectedCategory;

  @override
  void didUpdateWidget(covariant InsightsLimitationsSection oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (oldWidget.limitations != widget.limitations) {
      _selectedCategory = null;
    }
  }

  @override
  Widget build(BuildContext context) {
    final lims = widget.limitations;

    if (lims.isEmpty) {
      return const Padding(
        padding: EdgeInsets.symmetric(vertical: 36, horizontal: 16),
        child: Center(
          child: Column(
            children: [
              Icon(Icons.warning_amber_rounded, size: 36, color: Color(0xFF94A3B8)),
              SizedBox(height: 10),
              Text(
                'No documented limitations',
                style: TextStyle(fontWeight: FontWeight.bold, fontSize: 14, color: Color(0xFF334155)),
              ),
              SizedBox(height: 4),
              Text(
                'No author-stated limitations detected in the retrieved paper set.',
                textAlign: TextAlign.center,
                style: TextStyle(fontSize: 12, color: Color(0xFF64748B)),
              ),
            ],
          ),
        ),
      );
    }

    // C1: Group strictly by actual backend/extractor limitationType categories
    final Map<String, int> categoryCounts = {};
    // C2: Group strictly by exact (limitationType, attributionType) without claiming semantic clustering
    final Map<String, ({String type, String attr, int count})> themeGroups = {};

    for (final l in lims) {
      final cat = l.limitationType.trim().isNotEmpty ? l.limitationType.trim() : 'Uncategorized';
      categoryCounts[cat] = (categoryCounts[cat] ?? 0) + 1;

      final attr = l.attributionType.trim().isNotEmpty ? l.attributionType.trim() : 'Heuristic';
      final groupKey = '$cat|$attr';
      final existing = themeGroups[groupKey];
      themeGroups[groupKey] = (
        type: cat,
        attr: attr,
        count: (existing?.count ?? 0) + 1,
      );
    }

    final sortedGroups = themeGroups.values.toList()
      ..sort((a, b) => b.count.compareTo(a.count));

    final filtered = _selectedCategory == null
        ? lims
        : lims.where((l) => l.limitationType.trim() == _selectedCategory).toList();

    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        const Text(
          'Documented Research Limitations',
          style: TextStyle(fontSize: 15, fontWeight: FontWeight.bold, color: Color(0xFF0F172A)),
        ),
        const SizedBox(height: 4),
        const Text(
          'Constraints and boundary conditions extracted from retrieved abstracts using rule-based matching. Attribution tags distinguish author-stated claims from inferred scope boundaries.',
          style: TextStyle(fontSize: 12, color: Color(0xFF64748B)),
        ),
        const SizedBox(height: 14),

        // C1: Categorized Limitation Distribution Chart
        LimitationCategoryChart(
          categoryCounts: categoryCounts,
          selectedCategory: _selectedCategory,
          onSelectCategory: (cat) => setState(() => _selectedCategory = cat),
        ),
        const SizedBox(height: 14),

        // C2: Frequency of Recurring Limitation Themes / Categories
        Container(
          width: double.infinity,
          padding: const EdgeInsets.all(14),
          decoration: BoxDecoration(
            color: const Color(0xFFF8FAFC),
            borderRadius: BorderRadius.circular(10),
            border: Border.all(color: const Color(0xFFE2E8F0)),
          ),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              const Text(
                'Recurring Limitation Category Counts',
                style: TextStyle(fontSize: 13, fontWeight: FontWeight.bold, color: Color(0xFF0F172A)),
              ),
              const SizedBox(height: 2),
              const Text(
                'Grouped strictly by rule-assigned category and attribution (individual statements are not semantically clustered).',
                style: TextStyle(fontSize: 11, color: Color(0xFF64748B)),
              ),
              const SizedBox(height: 10),
              Wrap(
                spacing: 8,
                runSpacing: 8,
                children: sortedGroups.map((g) {
                  return Container(
                    padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 6),
                    decoration: BoxDecoration(
                      color: Colors.white,
                      borderRadius: BorderRadius.circular(8),
                      border: Border.all(color: const Color(0xFFE2E8F0)),
                    ),
                    child: Text(
                      '${g.type} (${g.attr}): ${g.count}',
                      style: const TextStyle(fontSize: 11.5, fontWeight: FontWeight.w600, color: Color(0xFF334155)),
                    ),
                  );
                }).toList(),
              ),
            ],
          ),
        ),
        const SizedBox(height: 14),

        // C3 & C4: Individual Limitation Records with Supporting Paper Links
        Row(
          mainAxisAlignment: MainAxisAlignment.spaceBetween,
          children: [
            Expanded(
              child: Text(
                _selectedCategory == null
                    ? 'Extracted Limitation Records (${filtered.length})'
                    : '$_selectedCategory (${filtered.length})',
                style: const TextStyle(fontSize: 13.5, fontWeight: FontWeight.bold, color: Color(0xFF0F172A)),
                overflow: TextOverflow.ellipsis,
              ),
            ),
            if (_selectedCategory != null)
              TextButton(
                onPressed: () => setState(() => _selectedCategory = null),
                child: const Text('Clear filter', style: TextStyle(fontSize: 11.5)),
              ),
          ],
        ),
        const SizedBox(height: 8),
        ListView.separated(
          shrinkWrap: true,
          physics: const NeverScrollableScrollPhysics(),
          itemCount: filtered.length,
          separatorBuilder: (_, __) => const SizedBox(height: 12),
          itemBuilder: (context, index) {
            final lim = filtered[index];
            final isInferred = lim.attributionType.toLowerCase().contains('inferred') ||
                lim.attributionType.toLowerCase().contains('empirical');
            final badgeBg = isInferred ? const Color(0xFFEFF6FF) : const Color(0xFFFEF3C7);
            final badgeFg = isInferred ? const Color(0xFF1E3A8A) : const Color(0xFF92400E);
            final yearLabel = lim.publicationYear != null ? ' (${lim.publicationYear})' : '';

            return Container(
              padding: const EdgeInsets.all(14),
              decoration: BoxDecoration(
                color: const Color(0xFFF8FAFC),
                borderRadius: BorderRadius.circular(10),
                border: Border.all(color: const Color(0xFFE2E8F0)),
              ),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  SizedBox(
                    width: double.infinity,
                    child: Wrap(
                      alignment: WrapAlignment.spaceBetween,
                      crossAxisAlignment: WrapCrossAlignment.center,
                      spacing: 8,
                      runSpacing: 4,
                      children: [
                        Text(
                          lim.limitationType,
                          style: const TextStyle(fontSize: 13, fontWeight: FontWeight.bold, color: Color(0xFF92400E)),
                        ),
                        Container(
                          padding: const EdgeInsets.symmetric(horizontal: 7, vertical: 2),
                          decoration: BoxDecoration(
                            color: badgeBg,
                            borderRadius: BorderRadius.circular(6),
                          ),
                          child: Text(
                            lim.attributionType,
                            style: TextStyle(fontSize: 10, fontWeight: FontWeight.bold, color: badgeFg),
                          ),
                        ),
                      ],
                    ),
                  ),
                  const SizedBox(height: 6),
                  Text(
                    lim.summary,
                    style: const TextStyle(fontSize: 12.5, fontWeight: FontWeight.w500, color: Color(0xFF1E293B)),
                  ),
                  if (lim.abstractExcerpt.isNotEmpty) ...[
                    const SizedBox(height: 8),
                    Container(
                      width: double.infinity,
                      padding: const EdgeInsets.all(10),
                      decoration: BoxDecoration(
                        color: Colors.white,
                        borderRadius: BorderRadius.circular(6),
                        border: const Border(left: BorderSide(color: Color(0xFFD97706), width: 3)),
                      ),
                      child: Text(
                        '"${lim.abstractExcerpt}"',
                        style: const TextStyle(fontStyle: FontStyle.italic, fontSize: 11.5, color: Color(0xFF334155)),
                      ),
                    ),
                  ],
                  const SizedBox(height: 10),
                  ActionChip(
                    key: Key('lim_paper_chip_${lim.id}'),
                    avatar: const Icon(Icons.menu_book, size: 13, color: Color(0xFF1E3A8A)),
                    label: Text(
                      'Paper: ${lim.paperTitle.length > 35 ? '${lim.paperTitle.substring(0, 32)}...' : lim.paperTitle}$yearLabel',
                      overflow: TextOverflow.ellipsis,
                      style: const TextStyle(fontSize: 11),
                    ),
                    onPressed: () => widget.onOpenPaper(
                      lim.paperId,
                      lim.paperTitle,
                      lim.publicationYear,
                    ),
                  ),
                ],
              ),
            );
          },
        ),
      ],
    );
  }
}
