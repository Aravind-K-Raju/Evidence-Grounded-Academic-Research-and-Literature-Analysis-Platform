import 'package:flutter/material.dart';
import '../../models/insights.dart';
import 'insights_charts.dart';
import 'supporting_papers_panel.dart';

/// Methodologies section widget implementing:
/// - A1: Frequency bar chart (unique supporting paper counts)
/// - A2: Comparison across publication years
/// - A3: Highlighted most frequently used methodologies
/// - A4: Unique paper count presentation
/// - A5: Clickable methodology entries revealing supporting papers
class InsightsMethodsSection extends StatelessWidget {
  final List<TechnologyInsight> methods;
  final String? selectedMethodId;
  final List<SupportingPaperRef>? selectedSupportingPapers;
  final bool isLoadingSupportingPapers;
  final String? supportingPapersError;
  final VoidCallback? onRetrySupportingPapers;
  final ValueChanged<TechnologyInsight?> onSelectMethod;
  final void Function(SupportingPaperRef paperRef) onOpenPaper;

  const InsightsMethodsSection({
    super.key,
    required this.methods,
    required this.selectedMethodId,
    this.selectedSupportingPapers,
    this.isLoadingSupportingPapers = false,
    this.supportingPapersError,
    this.onRetrySupportingPapers,
    required this.onSelectMethod,
    required this.onOpenPaper,
  });

  @override
  Widget build(BuildContext context) {
    if (methods.isEmpty) {
      return const Padding(
        padding: EdgeInsets.symmetric(vertical: 36, horizontal: 16),
        child: Center(
          child: Column(
            children: [
              Icon(Icons.account_tree_outlined, size: 36, color: Color(0xFF94A3B8)),
              SizedBox(height: 10),
              Text(
                'No candidate methods identified',
                style: TextStyle(fontWeight: FontWeight.bold, fontSize: 14, color: Color(0xFF334155)),
              ),
              SizedBox(height: 4),
              Text(
                'No candidate methodological mentions were extracted from the retrieved papers.',
                textAlign: TextAlign.center,
                style: TextStyle(fontSize: 12, color: Color(0xFF64748B)),
              ),
            ],
          ),
        ),
      );
    }

    final sorted = List<TechnologyInsight>.from(methods)
      ..sort((a, b) => b.paperCount.compareTo(a.paperCount));
    final topMostFrequent = sorted.take(3).toList();
    final selectedItem = selectedMethodId == null
        ? null
        : sorted.where((m) => m.id == selectedMethodId).firstOrNull;

    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        const Text(
          'Candidate Research Methods & Paradigms',
          style: TextStyle(fontSize: 15, fontWeight: FontWeight.bold, color: Color(0xFF0F172A)),
        ),
        const SizedBox(height: 4),
        const Text(
          'Identified from retrieved titles and abstracts via predefined pattern matching (abstract-level analysis, not full-text extraction). Counts reflect unique supporting papers.',
          style: TextStyle(fontSize: 12, color: Color(0xFF64748B)),
        ),
        const SizedBox(height: 14),

        // A3 & A4: Most Frequently Used Methodologies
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
                'Most Frequently Used Methodologies',
                style: TextStyle(fontSize: 13, fontWeight: FontWeight.bold, color: Color(0xFF0F172A)),
              ),
              const SizedBox(height: 8),
              Wrap(
                spacing: 8,
                runSpacing: 8,
                children: topMostFrequent.asMap().entries.map((entry) {
                  final rank = entry.key + 1;
                  final m = entry.value;
                  final isSelected = selectedItem?.id == m.id;
                  return InkWell(
                    key: Key('top_method_card_${m.id}'),
                    onTap: () => onSelectMethod(isSelected ? null : m),
                    borderRadius: BorderRadius.circular(8),
                    child: Container(
                      padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
                      decoration: BoxDecoration(
                        color: isSelected ? const Color(0xFFEFF6FF) : Colors.white,
                        borderRadius: BorderRadius.circular(8),
                        border: Border.all(
                          color: isSelected ? const Color(0xFF1E3A8A) : const Color(0xFFCBD5E1),
                          width: isSelected ? 1.5 : 1.0,
                        ),
                      ),
                      child: Row(
                        mainAxisSize: MainAxisSize.min,
                        children: [
                          Container(
                            padding: const EdgeInsets.symmetric(horizontal: 6, vertical: 2),
                            decoration: BoxDecoration(
                              color: const Color(0xFF1E3A8A),
                              borderRadius: BorderRadius.circular(4),
                            ),
                            child: Text(
                              '#$rank',
                              style: const TextStyle(fontSize: 10, fontWeight: FontWeight.bold, color: Colors.white),
                            ),
                          ),
                          const SizedBox(width: 8),
                          Flexible(
                            child: Column(
                              crossAxisAlignment: CrossAxisAlignment.start,
                              children: [
                                Text(
                                  m.name,
                                  overflow: TextOverflow.ellipsis,
                                  style: const TextStyle(fontSize: 12, fontWeight: FontWeight.bold, color: Color(0xFF0F172A)),
                                ),
                                Text(
                                  '${m.paperCount} unique ${m.paperCount == 1 ? 'paper' : 'papers'}',
                                  overflow: TextOverflow.ellipsis,
                                  style: const TextStyle(fontSize: 11, color: Color(0xFF1E3A8A), fontWeight: FontWeight.w600),
                                ),
                              ],
                            ),
                          ),
                        ],
                      ),
                    ),
                  );
                }).toList(),
              ),
            ],
          ),
        ),
        const SizedBox(height: 14),

        // A1: Methodology Frequency Bar Chart
        InteractiveFrequencyBarChart(
          title: 'Methodology Frequency (Unique Papers)',
          subtitle: 'Select a bar to inspect its supporting papers.',
          items: sorted,
          selectedId: selectedItem?.id,
          onSelect: (item) => onSelectMethod(selectedItem?.id == item.id ? null : item),
        ),
        const SizedBox(height: 14),

        // A5: Selected Methodology Supporting Papers Panel
        if (selectedItem != null) ...[
          SupportingPapersPanel(
            item: selectedItem,
            kindLabel: 'Methodology',
            papersOverride: selectedSupportingPapers,
            isLoading: isLoadingSupportingPapers,
            errorMessage: supportingPapersError,
            onRetry: onRetrySupportingPapers,
            onClearSelection: () => onSelectMethod(null),
            onOpenPaper: onOpenPaper,
          ),
          const SizedBox(height: 14),
        ],

        // A2: Comparison Across Publication Years
        MultiSeriesYearComparisonChart(
          title: 'Methodologies Across Publication Years',
          subtitle: 'Comparison over available publication years in retrieved papers (missing years omitted).',
          items: sorted,
          selectedId: selectedItem?.id,
          onSelectItem: (item) => onSelectMethod(selectedItem?.id == item.id ? null : item),
        ),
        const SizedBox(height: 14),

        // Clickable Methodology Directory
        const Text(
          'All Identified Methodologies',
          style: TextStyle(fontSize: 13.5, fontWeight: FontWeight.bold, color: Color(0xFF0F172A)),
        ),
        const SizedBox(height: 8),
        ListView.separated(
          shrinkWrap: true,
          physics: const NeverScrollableScrollPhysics(),
          itemCount: sorted.length,
          separatorBuilder: (_, __) => const SizedBox(height: 10),
          itemBuilder: (context, index) {
            final method = sorted[index];
            final isSelected = selectedItem?.id == method.id;
            return InkWell(
              key: Key('method_card_${method.id}'),
              onTap: () => onSelectMethod(isSelected ? null : method),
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
                          child: Text(
                            method.name,
                            style: const TextStyle(fontSize: 13.5, fontWeight: FontWeight.bold, color: Color(0xFF0F172A)),
                            overflow: TextOverflow.ellipsis,
                          ),
                        ),
                        const SizedBox(width: 8),
                        Container(
                          padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
                          decoration: BoxDecoration(
                            color: isSelected ? const Color(0xFF1E3A8A) : const Color(0xFFEFF6FF),
                            borderRadius: BorderRadius.circular(6),
                          ),
                          child: Text(
                            '${method.paperCount} papers (${method.percentageOfCorpus}%)',
                            style: TextStyle(
                              fontSize: 11,
                              fontWeight: FontWeight.bold,
                              color: isSelected ? Colors.white : const Color(0xFF1E3A8A),
                            ),
                          ),
                        ),
                      ],
                    ),
                    const SizedBox(height: 4),
                    Text(
                      method.category,
                      style: const TextStyle(fontSize: 11.5, color: Color(0xFF0D9488), fontWeight: FontWeight.w600),
                    ),
                    if (method.contextSample.isNotEmpty) ...[
                      const SizedBox(height: 8),
                      Text(
                        '"${method.contextSample}"',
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
                                : 'Click to view ${method.paperCount} unique supporting paper${method.paperCount == 1 ? '' : 's'}',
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
