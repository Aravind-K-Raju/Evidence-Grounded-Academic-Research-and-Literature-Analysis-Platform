import 'package:flutter/material.dart';
import '../../models/insights.dart';
import 'insights_charts.dart';
import 'supporting_papers_panel.dart';

/// Technologies section widget implementing:
/// - B1: Technology frequency chart with top-N limit toggle
/// - B2: Technology adoption over publication years
/// - B3: Supporting paper lists (title, year, venue)
/// - B4: Clickable technology entries + clear return to full visualization
/// Explicitly excludes category filters per Phase 1 specification.
class InsightsTechnologiesSection extends StatelessWidget {
  final List<TechnologyInsight> technologies;
  final String? selectedTechId;
  final List<SupportingPaperRef>? selectedSupportingPapers;
  final bool isLoadingSupportingPapers;
  final String? supportingPapersError;
  final VoidCallback? onRetrySupportingPapers;
  final ValueChanged<TechnologyInsight?> onSelectTech;
  final void Function(SupportingPaperRef paperRef) onOpenPaper;

  const InsightsTechnologiesSection({
    super.key,
    required this.technologies,
    required this.selectedTechId,
    this.selectedSupportingPapers,
    this.isLoadingSupportingPapers = false,
    this.supportingPapersError,
    this.onRetrySupportingPapers,
    required this.onSelectTech,
    required this.onOpenPaper,
  });

  @override
  Widget build(BuildContext context) {
    if (technologies.isEmpty) {
      return const Padding(
        padding: EdgeInsets.symmetric(vertical: 36, horizontal: 16),
        child: Center(
          child: Column(
            children: [
              Icon(Icons.memory_outlined, size: 36, color: Color(0xFF94A3B8)),
              SizedBox(height: 10),
              Text(
                'No technologies detected',
                style: TextStyle(fontWeight: FontWeight.bold, fontSize: 14, color: Color(0xFF334155)),
              ),
              SizedBox(height: 4),
              Text(
                'No technology or model mentions identified in the retrieved papers.',
                textAlign: TextAlign.center,
                style: TextStyle(fontSize: 12, color: Color(0xFF64748B)),
              ),
            ],
          ),
        ),
      );
    }

    final sorted = List<TechnologyInsight>.from(technologies)
      ..sort((a, b) => b.paperCount.compareTo(a.paperCount));
    final selectedItem = selectedTechId == null
        ? null
        : sorted.where((t) => t.id == selectedTechId).firstOrNull;

    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        const Text(
          'Frequently Mentioned Technologies',
          style: TextStyle(fontSize: 15, fontWeight: FontWeight.bold, color: Color(0xFF0F172A)),
        ),
        const SizedBox(height: 4),
        const Text(
          'Unique-paper mention counts across retrieved titles/abstracts. Mentioning a technology does not confirm empirical superiority or deployment.',
          style: TextStyle(fontSize: 12, color: Color(0xFF64748B)),
        ),
        const SizedBox(height: 14),

        // B3 & B4: When a technology is selected, prominently reveal supporting papers
        // with a clear return action to the complete visualization.
        if (selectedItem != null) ...[
          SupportingPapersPanel(
            item: selectedItem,
            kindLabel: 'Technology',
            papersOverride: selectedSupportingPapers,
            isLoading: isLoadingSupportingPapers,
            errorMessage: supportingPapersError,
            onRetry: onRetrySupportingPapers,
            onClearSelection: () => onSelectTech(null),
            onOpenPaper: onOpenPaper,
          ),
          const SizedBox(height: 14),
        ],

        // B1: Technology Frequency Bar Chart
        InteractiveFrequencyBarChart(
          title: 'Technology Frequency (Unique Papers)',
          subtitle: 'Top ranked technologies by unique paper count. Click an entry to inspect supporting papers.',
          items: sorted,
          selectedId: selectedItem?.id,
          onSelect: (item) => onSelectTech(selectedItem?.id == item.id ? null : item),
        ),
        const SizedBox(height: 14),

        // B2: Technology Adoption Over Time
        MultiSeriesYearComparisonChart(
          title: 'Technology Adoption Over Time',
          subtitle: 'Unique paper counts across available publication years. Higher counts indicate mention prevalence, not higher effectiveness.',
          items: sorted,
          selectedId: selectedItem?.id,
          onSelectItem: (item) => onSelectTech(selectedItem?.id == item.id ? null : item),
        ),
        const SizedBox(height: 14),

        // B4: Clickable Technology List
        const Text(
          'Identified Technologies',
          style: TextStyle(fontSize: 13.5, fontWeight: FontWeight.bold, color: Color(0xFF0F172A)),
        ),
        const SizedBox(height: 8),
        ListView.separated(
          shrinkWrap: true,
          physics: const NeverScrollableScrollPhysics(),
          itemCount: sorted.length,
          separatorBuilder: (_, __) => const SizedBox(height: 10),
          itemBuilder: (context, index) {
            final tech = sorted[index];
            final isSelected = selectedItem?.id == tech.id;
            return InkWell(
              key: Key('tech_card_${tech.id}'),
              onTap: () => onSelectTech(isSelected ? null : tech),
              borderRadius: BorderRadius.circular(10),
              child: Container(
                padding: const EdgeInsets.all(14),
                decoration: BoxDecoration(
                  color: isSelected ? const Color(0xFFEFF6FF) : const Color(0xFFF8FAFC),
                  borderRadius: BorderRadius.circular(10),
                  border: Border.all(
                    color: isSelected ? const Color(0xFF1E3A8A) : const Color(0xFFE2E8F0),
                    width: isSelected ? 1.5 : 1.0,
                  ),
                ),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Row(
                      mainAxisAlignment: MainAxisAlignment.spaceBetween,
                      children: [
                        Expanded(
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              Text(
                                tech.name,
                                style: const TextStyle(fontSize: 13.5, fontWeight: FontWeight.bold, color: Color(0xFF0F172A)),
                                overflow: TextOverflow.ellipsis,
                              ),
                              Text(
                                tech.category,
                                style: const TextStyle(fontSize: 11, color: Color(0xFF1E3A8A), fontWeight: FontWeight.w500),
                                overflow: TextOverflow.ellipsis,
                              ),
                            ],
                          ),
                        ),
                        const SizedBox(width: 8),
                        Container(
                          padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
                          decoration: BoxDecoration(
                            color: isSelected ? const Color(0xFF1E3A8A) : const Color(0xFFF1F5F9),
                            borderRadius: BorderRadius.circular(6),
                            border: Border.all(
                              color: isSelected ? const Color(0xFF1E3A8A) : const Color(0xFFCBD5E1),
                            ),
                          ),
                          child: Text(
                            '${tech.paperCount} papers (${tech.percentageOfCorpus}%)',
                            style: TextStyle(
                              fontSize: 11,
                              fontWeight: FontWeight.w600,
                              color: isSelected ? Colors.white : const Color(0xFF334155),
                            ),
                          ),
                        ),
                      ],
                    ),
                    if (tech.contextSample.isNotEmpty) ...[
                      const SizedBox(height: 8),
                      Text(
                        '"${tech.contextSample}"',
                        style: const TextStyle(fontStyle: FontStyle.italic, fontSize: 11.5, color: Color(0xFF475569)),
                      ),
                    ],
                    const SizedBox(height: 8),
                    Row(
                      children: [
                        Icon(
                          isSelected ? Icons.check_circle : Icons.touch_app_outlined,
                          size: 14,
                          color: const Color(0xFF1E3A8A),
                        ),
                        const SizedBox(width: 6),
                        Expanded(
                          child: Text(
                            isSelected
                                ? 'Selected — viewing supporting papers above'
                                : 'Click to inspect ${tech.paperCount} unique supporting paper${tech.paperCount == 1 ? '' : 's'}',
                            style: const TextStyle(fontSize: 11, fontWeight: FontWeight.w600, color: Color(0xFF1E3A8A)),
                            overflow: TextOverflow.ellipsis,
                          ),
                        ),
                      ],
                    ),
                  ],
                ),
              ),
            );
          },
        ),
      ],
    );
  }
}
