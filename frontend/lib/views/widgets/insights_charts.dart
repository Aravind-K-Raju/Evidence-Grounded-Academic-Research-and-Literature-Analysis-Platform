import 'dart:math' as math;
import 'package:flutter/material.dart';
import '../../models/insights.dart';

const List<Color> kAcademicChartPalette = [
  Color(0xFF1E3A8A), // Primary Navy
  Color(0xFF0D9488), // Academic Teal
  Color(0xFF2563EB), // Royal Blue
  Color(0xFF7C3AED), // Deep Violet
  Color(0xFFD97706), // Amber Gold
  Color(0xFF059669), // Emerald
];

/// Interactive horizontal bar chart displaying unique supporting-paper counts
/// per methodology or technology, with selection highlight and overflow guard.
class InteractiveFrequencyBarChart extends StatefulWidget {
  final String title;
  final String subtitle;
  final List<TechnologyInsight> items;
  final String? selectedId;
  final ValueChanged<TechnologyInsight> onSelect;
  final int initialDisplayLimit;

  const InteractiveFrequencyBarChart({
    super.key,
    required this.title,
    required this.subtitle,
    required this.items,
    required this.selectedId,
    required this.onSelect,
    this.initialDisplayLimit = 8,
  });

  @override
  State<InteractiveFrequencyBarChart> createState() =>
      _InteractiveFrequencyBarChartState();
}

class _InteractiveFrequencyBarChartState
    extends State<InteractiveFrequencyBarChart> {
  bool _showAll = false;

  @override
  Widget build(BuildContext context) {
    final sorted = List<TechnologyInsight>.from(widget.items)
      ..sort((a, b) => b.paperCount.compareTo(a.paperCount));
    final hasMore = sorted.length > widget.initialDisplayLimit;
    final visible = (_showAll || !hasMore)
        ? sorted
        : sorted.take(widget.initialDisplayLimit).toList();
    final maxCount = sorted.isEmpty
        ? 1
        : sorted.map((e) => e.paperCount).reduce(math.max).clamp(1, 1 << 30);

    return Container(
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(
        color: const Color(0xFFF8FAFC),
        borderRadius: BorderRadius.circular(10),
        border: Border.all(color: const Color(0xFFE2E8F0)),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      widget.title,
                      style: const TextStyle(
                        fontSize: 13.5,
                        fontWeight: FontWeight.bold,
                        color: Color(0xFF0F172A),
                      ),
                    ),
                    const SizedBox(height: 2),
                    Text(
                      widget.subtitle,
                      style: const TextStyle(fontSize: 11.5, color: Color(0xFF64748B)),
                    ),
                  ],
                ),
              ),
              if (hasMore)
                TextButton(
                  key: const Key('btn_toggle_bar_limit'),
                  onPressed: () => setState(() => _showAll = !_showAll),
                  style: TextButton.styleFrom(
                    visualDensity: VisualDensity.compact,
                    padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
                  ),
                  child: Text(
                    _showAll
                        ? 'Show top ${widget.initialDisplayLimit}'
                        : 'Show all (${sorted.length})',
                    style: const TextStyle(fontSize: 11.5, fontWeight: FontWeight.w600),
                  ),
                ),
            ],
          ),
          const SizedBox(height: 12),
          ...visible.asMap().entries.map((entry) {
            final idx = entry.key;
            final item = entry.value;
            final isSelected = item.id == widget.selectedId;
            final ratio = (item.paperCount / maxCount).clamp(0.05, 1.0);
            final barColor = isSelected
                ? const Color(0xFF1E3A8A)
                : kAcademicChartPalette[idx % kAcademicChartPalette.length]
                    .withAlpha(215);

            return Padding(
              padding: const EdgeInsets.symmetric(vertical: 4),
              child: Tooltip(
                message:
                    '${item.name}: ${item.paperCount} unique ${item.paperCount == 1 ? 'paper' : 'papers'} (${item.percentageOfCorpus}%) — Click to view supporting papers',
                child: InkWell(
                  key: Key('freq_bar_${item.id}'),
                  onTap: () => widget.onSelect(item),
                  borderRadius: BorderRadius.circular(8),
                  child: Container(
                    padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 8),
                    decoration: BoxDecoration(
                      color: isSelected ? const Color(0xFFEFF6FF) : Colors.white,
                      borderRadius: BorderRadius.circular(8),
                      border: Border.all(
                        color: isSelected
                            ? const Color(0xFF1E3A8A)
                            : const Color(0xFFE2E8F0),
                        width: isSelected ? 1.5 : 1.0,
                      ),
                    ),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Row(
                          children: [
                            Expanded(
                              child: Text(
                                item.name,
                                style: TextStyle(
                                  fontSize: 12.5,
                                  fontWeight:
                                      isSelected ? FontWeight.bold : FontWeight.w600,
                                  color: isSelected
                                      ? const Color(0xFF1E3A8A)
                                      : const Color(0xFF0F172A),
                                ),
                                overflow: TextOverflow.ellipsis,
                              ),
                            ),
                            const SizedBox(width: 8),
                            Text(
                              '${item.paperCount} ${item.paperCount == 1 ? 'paper' : 'papers'} (${item.percentageOfCorpus}%)',
                              style: TextStyle(
                                fontSize: 11.5,
                                fontWeight: FontWeight.bold,
                                color: isSelected
                                    ? const Color(0xFF1E3A8A)
                                    : const Color(0xFF334155),
                              ),
                            ),
                          ],
                        ),
                        const SizedBox(height: 6),
                        ClipRRect(
                          borderRadius: BorderRadius.circular(4),
                          child: LinearProgressIndicator(
                            value: ratio,
                            minHeight: 10,
                            backgroundColor: const Color(0xFFE2E8F0),
                            valueColor: AlwaysStoppedAnimation<Color>(barColor),
                          ),
                        ),
                      ],
                    ),
                  ),
                ),
              ),
            );
          }),
        ],
      ),
    );
  }
}

/// Multi-series publication-year comparison line chart backed by CustomPainter.
/// Never invents values for missing years and shows a clear inspection bar.
class MultiSeriesYearComparisonChart extends StatefulWidget {
  final String title;
  final String subtitle;
  final List<TechnologyInsight> items;
  final String? selectedId;
  final ValueChanged<TechnologyInsight>? onSelectItem;
  final int maxSeries;

  const MultiSeriesYearComparisonChart({
    super.key,
    required this.title,
    required this.subtitle,
    required this.items,
    this.selectedId,
    this.onSelectItem,
    this.maxSeries = 5,
  });

  @override
  State<MultiSeriesYearComparisonChart> createState() =>
      _MultiSeriesYearComparisonChartState();
}

class _MultiSeriesYearComparisonChartState
    extends State<MultiSeriesYearComparisonChart> {
  int? _inspectedYear;

  @override
  Widget build(BuildContext context) {
    final sorted = List<TechnologyInsight>.from(widget.items)
      ..sort((a, b) => b.paperCount.compareTo(a.paperCount));

    // Include top maxSeries items, plus selected item if outside top N
    final List<TechnologyInsight> seriesItems =
        sorted.take(widget.maxSeries).toList();
    if (widget.selectedId != null &&
        !seriesItems.any((e) => e.id == widget.selectedId)) {
      final sel = sorted.where((e) => e.id == widget.selectedId).firstOrNull;
      if (sel != null) seriesItems.add(sel);
    }

    // Collect actual sorted years from resolvedYearDistribution without fabricating gaps
    final Set<int> yearSet = {};
    final Map<String, Map<int, int>> seriesYearMap = {};
    final Map<String, bool> seriesHasYearData = {};
    int maxY = 1;
    int missingYearPapersTotal = 0;

    for (final item in seriesItems) {
      final yd = item.resolvedYearDistribution;
      final Map<int, int> m = {};
      int sumWithYear = 0;
      for (final yItem in yd) {
        if (yItem.year > 1900) {
          yearSet.add(yItem.year);
          m[yItem.year] = yItem.count;
          sumWithYear += yItem.count;
          if (yItem.count > maxY) maxY = yItem.count;
        }
      }
      if (item.paperCount > sumWithYear && yd.isNotEmpty) {
        missingYearPapersTotal += (item.paperCount - sumWithYear);
      }
      seriesYearMap[item.id] = m;
      seriesHasYearData[item.id] = m.isNotEmpty;
    }

    final years = yearSet.toList()..sort();

    return Container(
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(
        color: const Color(0xFFF8FAFC),
        borderRadius: BorderRadius.circular(10),
        border: Border.all(color: const Color(0xFFE2E8F0)),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(
            widget.title,
            style: const TextStyle(
              fontSize: 13.5,
              fontWeight: FontWeight.bold,
              color: Color(0xFF0F172A),
            ),
          ),
          const SizedBox(height: 2),
          Text(
            widget.subtitle,
            style: const TextStyle(fontSize: 11.5, color: Color(0xFF64748B)),
          ),
          const SizedBox(height: 12),
          if (years.isEmpty)
            const Padding(
              padding: EdgeInsets.symmetric(vertical: 16),
              child: Row(
                children: [
                  Icon(Icons.info_outline, size: 16, color: Color(0xFF64748B)),
                  SizedBox(width: 8),
                  Expanded(
                    child: Text(
                      'Publication-year metadata is unavailable for these entries.',
                      style: TextStyle(fontSize: 12, color: Color(0xFF64748B)),
                    ),
                  ),
                ],
              ),
            )
          else ...[
            // Interactive legend
            Wrap(
              spacing: 8,
              runSpacing: 6,
              children: seriesItems.asMap().entries.map((entry) {
                final idx = entry.key;
                final item = entry.value;
                final color =
                    kAcademicChartPalette[idx % kAcademicChartPalette.length];
                final isSelected = item.id == widget.selectedId;
                return InkWell(
                  onTap: widget.onSelectItem != null
                      ? () => widget.onSelectItem!(item)
                      : null,
                  borderRadius: BorderRadius.circular(16),
                  child: Container(
                    padding:
                        const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
                    decoration: BoxDecoration(
                      color: isSelected ? const Color(0xFFEFF6FF) : Colors.white,
                      borderRadius: BorderRadius.circular(16),
                      border: Border.all(
                        color: isSelected ? color : const Color(0xFFE2E8F0),
                        width: isSelected ? 1.5 : 1.0,
                      ),
                    ),
                    child: Row(
                      mainAxisSize: MainAxisSize.min,
                      children: [
                        Container(
                          width: 9,
                          height: 9,
                          decoration: BoxDecoration(
                            color: color,
                            shape: BoxShape.circle,
                          ),
                        ),
                        const SizedBox(width: 6),
                        Flexible(
                          child: Text(
                            item.name,
                            overflow: TextOverflow.ellipsis,
                            style: TextStyle(
                              fontSize: 11,
                              fontWeight:
                                  isSelected ? FontWeight.bold : FontWeight.w500,
                              color: const Color(0xFF0F172A),
                            ),
                          ),
                        ),
                      ],
                    ),
                  ),
                );
              }).toList(),
            ),
            const SizedBox(height: 14),
            if (years.length == 1)
              Container(
                padding: const EdgeInsets.all(12),
                decoration: BoxDecoration(
                  color: Colors.white,
                  borderRadius: BorderRadius.circular(8),
                  border: Border.all(color: const Color(0xFFE2E8F0)),
                ),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      'Single publication year represented: ${years.first}',
                      style: const TextStyle(
                        fontSize: 12,
                        fontWeight: FontWeight.w600,
                        color: Color(0xFF1E3A8A),
                      ),
                    ),
                    const SizedBox(height: 8),
                    ...seriesItems.asMap().entries.map((e) {
                      final cnt = seriesYearMap[e.value.id]?[years.first] ?? 0;
                      return Padding(
                        padding: const EdgeInsets.symmetric(vertical: 2),
                        child: Text(
                          '• ${e.value.name}: $cnt ${cnt == 1 ? 'paper' : 'papers'} in ${years.first}',
                          style: const TextStyle(
                              fontSize: 11.5, color: Color(0xFF334155)),
                        ),
                      );
                    }),
                  ],
                ),
              )
            else ...[
              Container(
                height: 200,
                width: double.infinity,
                padding: const EdgeInsets.fromLTRB(8, 12, 14, 8),
                decoration: BoxDecoration(
                  color: Colors.white,
                  borderRadius: BorderRadius.circular(8),
                  border: Border.all(color: const Color(0xFFE2E8F0)),
                ),
                child: CustomPaint(
                  painter: _MultiSeriesLinePainter(
                    years: years,
                    seriesItems: seriesItems,
                    seriesYearMap: seriesYearMap,
                    seriesHasYearData: seriesHasYearData,
                    maxY: maxY,
                    selectedId: widget.selectedId,
                    inspectedYear: _inspectedYear,
                  ),
                ),
              ),
              const SizedBox(height: 10),
              // Interactive year tooltip selector
              Wrap(
                spacing: 6,
                runSpacing: 6,
                crossAxisAlignment: WrapCrossAlignment.center,
                children: [
                  const Text(
                    'Inspect year:',
                    style: TextStyle(
                      fontSize: 11,
                      fontWeight: FontWeight.w600,
                      color: Color(0xFF64748B),
                    ),
                  ),
                  ...years.map((yr) {
                    final active = _inspectedYear == yr;
                    return ChoiceChip(
                      key: Key('inspect_year_$yr'),
                      label: Text('$yr', style: const TextStyle(fontSize: 11)),
                      selected: active,
                      visualDensity: VisualDensity.compact,
                      onSelected: (val) =>
                          setState(() => _inspectedYear = val ? yr : null),
                    );
                  }),
                ],
              ),
              if (_inspectedYear != null) ...[
                const SizedBox(height: 8),
                Container(
                  width: double.infinity,
                  padding: const EdgeInsets.all(10),
                  decoration: BoxDecoration(
                    color: const Color(0xFFEFF6FF),
                    borderRadius: BorderRadius.circular(8),
                    border: Border.all(color: const Color(0xFFBFDBFE)),
                  ),
                  child: Wrap(
                    spacing: 12,
                    runSpacing: 4,
                    children: [
                      Text(
                        'Year $_inspectedYear:',
                        style: const TextStyle(
                          fontSize: 11.5,
                          fontWeight: FontWeight.bold,
                          color: Color(0xFF1E3A8A),
                        ),
                      ),
                      ...seriesItems.map((item) {
                        final hasData = seriesHasYearData[item.id] ?? false;
                        final val = hasData
                            ? (seriesYearMap[item.id]?[_inspectedYear!] ?? 0)
                            : null;
                        return Text(
                          '${item.name}: ${val != null ? '$val' : 'N/A'}',
                          style: const TextStyle(
                            fontSize: 11.5,
                            color: Color(0xFF1E293B),
                          ),
                        );
                      }),
                    ],
                  ),
                ),
              ],
            ],
            if (missingYearPapersTotal > 0) ...[
              const SizedBox(height: 8),
              const Text(
                'Note: Matching papers missing publication-year metadata are excluded from the year axis.',
                style: TextStyle(fontSize: 10.5, color: Color(0xFF64748B)),
              ),
            ],
          ],
        ],
      ),
    );
  }
}

class _MultiSeriesLinePainter extends CustomPainter {
  final List<int> years;
  final List<TechnologyInsight> seriesItems;
  final Map<String, Map<int, int>> seriesYearMap;
  final Map<String, bool> seriesHasYearData;
  final int maxY;
  final String? selectedId;
  final int? inspectedYear;

  _MultiSeriesLinePainter({
    required this.years,
    required this.seriesItems,
    required this.seriesYearMap,
    required this.seriesHasYearData,
    required this.maxY,
    required this.selectedId,
    required this.inspectedYear,
  });

  @override
  void paint(Canvas canvas, Size size) {
    const leftPad = 32.0;
    const rightPad = 14.0;
    const topPad = 10.0;
    const bottomPad = 24.0;

    final chartW = math.max(10.0, size.width - leftPad - rightPad);
    final chartH = math.max(10.0, size.height - topPad - bottomPad);

    final gridPaint = Paint()
      ..color = const Color(0xFFE2E8F0)
      ..strokeWidth = 1.0;

    final labelStyle = const TextStyle(fontSize: 10, color: Color(0xFF64748B));

    // Horizontal Y grid + integer ticks
    const tickSteps = 4;
    for (int i = 0; i <= tickSteps; i++) {
      final frac = i / tickSteps;
      final yPos = topPad + chartH * (1.0 - frac);
      canvas.drawLine(
        Offset(leftPad, yPos),
        Offset(leftPad + chartW, yPos),
        gridPaint,
      );
      final tickVal = (maxY * frac).round();
      final tp = TextPainter(
        text: TextSpan(text: '$tickVal', style: labelStyle),
        textDirection: TextDirection.ltr,
      )..layout();
      tp.paint(canvas, Offset(leftPad - tp.width - 6, yPos - tp.height / 2));
    }

    // X-axis year labels
    final xDenominator = math.max(1, years.length - 1);
    final labelStride = years.length > 7 ? (years.length / 6).ceil() : 1;

    for (int i = 0; i < years.length; i++) {
      final xPos = leftPad + (i / xDenominator) * chartW;
      if (inspectedYear == years[i]) {
        canvas.drawLine(
          Offset(xPos, topPad),
          Offset(xPos, topPad + chartH),
          Paint()
            ..color = const Color(0xFF93C5FD)
            ..strokeWidth = 1.5,
        );
      }
      if (i % labelStride == 0 || i == years.length - 1) {
        final tp = TextPainter(
          text: TextSpan(
            text: '${years[i]}',
            style: TextStyle(
              fontSize: 10,
              fontWeight: inspectedYear == years[i]
                  ? FontWeight.bold
                  : FontWeight.normal,
              color: inspectedYear == years[i]
                  ? const Color(0xFF1E3A8A)
                  : const Color(0xFF64748B),
            ),
          ),
          textDirection: TextDirection.ltr,
        )..layout();
        tp.paint(
          canvas,
          Offset(
            (xPos - tp.width / 2).clamp(0.0, size.width - tp.width),
            topPad + chartH + 6,
          ),
        );
      }
    }

    // Plot each series strictly using actual recorded year points
    for (int sIdx = 0; sIdx < seriesItems.length; sIdx++) {
      final item = seriesItems[sIdx];
      if (seriesHasYearData[item.id] != true) continue;
      final yearCounts = seriesYearMap[item.id] ?? {};
      final color = kAcademicChartPalette[sIdx % kAcademicChartPalette.length];
      final isSelected = selectedId == null || selectedId == item.id;

      final linePaint = Paint()
        ..color = isSelected ? color : color.withAlpha(80)
        ..strokeWidth = (selectedId == item.id) ? 3.0 : 2.0
        ..style = PaintingStyle.stroke;

      final List<Offset> points = [];
      for (int i = 0; i < years.length; i++) {
        final yr = years[i];
        final val = yearCounts[yr] ?? 0;
        final xPos = leftPad + (i / xDenominator) * chartW;
        final yPos = topPad + chartH * (1.0 - (val / maxY).clamp(0.0, 1.0));
        points.add(Offset(xPos, yPos));
      }

      if (points.length >= 2) {
        final path = Path()..moveTo(points.first.dx, points.first.dy);
        for (int p = 1; p < points.length; p++) {
          path.lineTo(points[p].dx, points[p].dy);
        }
        canvas.drawPath(path, linePaint);
      }

      final dotFill = Paint()
        ..color = isSelected ? color : color.withAlpha(110)
        ..style = PaintingStyle.fill;
      for (final pt in points) {
        canvas.drawCircle(pt, (selectedId == item.id) ? 4.5 : 3.5, dotFill);
      }
    }
  }

  @override
  bool shouldRepaint(covariant _MultiSeriesLinePainter oldDelegate) {
    return oldDelegate.years != years ||
        oldDelegate.seriesItems != seriesItems ||
        oldDelegate.selectedId != selectedId ||
        oldDelegate.inspectedYear != inspectedYear;
  }
}

/// Doughnut distribution chart for categorized limitations.
class LimitationCategoryChart extends StatelessWidget {
  final Map<String, int> categoryCounts;
  final String? selectedCategory;
  final ValueChanged<String?> onSelectCategory;

  const LimitationCategoryChart({
    super.key,
    required this.categoryCounts,
    required this.selectedCategory,
    required this.onSelectCategory,
  });

  @override
  Widget build(BuildContext context) {
    final entries = categoryCounts.entries.toList()
      ..sort((a, b) => b.value.compareTo(a.value));
    final total = entries.fold<int>(0, (acc, e) => acc + e.value);

    return Container(
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(
        color: const Color(0xFFF8FAFC),
        borderRadius: BorderRadius.circular(10),
        border: Border.all(color: const Color(0xFFE2E8F0)),
      ),
      child: LayoutBuilder(
        builder: (context, constraints) {
          final isWide = constraints.maxWidth >= 460;
          final donutWidget = SizedBox(
            width: 140,
            height: 140,
            child: CustomPaint(
              painter: _DonutChartPainter(
                entries: entries,
                total: total,
                selectedCategory: selectedCategory,
              ),
              child: Center(
                child: Column(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    Text(
                      '$total',
                      style: const TextStyle(
                        fontSize: 20,
                        fontWeight: FontWeight.bold,
                        color: Color(0xFF0F172A),
                      ),
                    ),
                    const Text(
                      'Records',
                      style: TextStyle(fontSize: 10.5, color: Color(0xFF64748B)),
                    ),
                  ],
                ),
              ),
            ),
          );

          final legendWidget = Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: entries.asMap().entries.map((entry) {
              final idx = entry.key;
              final cat = entry.value.key;
              final cnt = entry.value.value;
              final pct = total > 0 ? (cnt / total * 100).toStringAsFixed(1) : '0.0';
              final color = _limitationColor(idx);
              final isSelected = selectedCategory == cat;

              return Padding(
                padding: const EdgeInsets.symmetric(vertical: 4),
                child: InkWell(
                  key: Key('lim_cat_$idx'),
                  onTap: () => onSelectCategory(isSelected ? null : cat),
                  borderRadius: BorderRadius.circular(8),
                  child: Container(
                    padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 8),
                    decoration: BoxDecoration(
                      color: isSelected ? const Color(0xFFFEF3C7) : Colors.white,
                      borderRadius: BorderRadius.circular(8),
                      border: Border.all(
                        color: isSelected
                            ? const Color(0xFFD97706)
                            : const Color(0xFFE2E8F0),
                      ),
                    ),
                    child: Row(
                      children: [
                        Container(
                          width: 10,
                          height: 10,
                          decoration: BoxDecoration(
                            color: color,
                            shape: BoxShape.circle,
                          ),
                        ),
                        const SizedBox(width: 8),
                        Expanded(
                          child: Text(
                            cat,
                            style: const TextStyle(
                              fontSize: 12,
                              fontWeight: FontWeight.w600,
                              color: Color(0xFF0F172A),
                            ),
                            overflow: TextOverflow.ellipsis,
                          ),
                        ),
                        const SizedBox(width: 8),
                        Text(
                          '$cnt ($pct%)',
                          style: const TextStyle(
                            fontSize: 11.5,
                            fontWeight: FontWeight.bold,
                            color: Color(0xFF334155),
                          ),
                        ),
                      ],
                    ),
                  ),
                ),
              );
            }).toList(),
          );

          return Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Row(
                children: [
                  const Expanded(
                    child: Text(
                      'Limitations by Category',
                      style: TextStyle(
                        fontSize: 13.5,
                        fontWeight: FontWeight.bold,
                        color: Color(0xFF0F172A),
                      ),
                    ),
                  ),
                  if (selectedCategory != null)
                    TextButton(
                      onPressed: () => onSelectCategory(null),
                      style: TextButton.styleFrom(
                        visualDensity: VisualDensity.compact,
                      ),
                      child: const Text('Show all', style: TextStyle(fontSize: 11.5)),
                    ),
                ],
              ),
              const SizedBox(height: 12),
              if (isWide)
                Row(
                  children: [
                    donutWidget,
                    const SizedBox(width: 20),
                    Expanded(child: legendWidget),
                  ],
                )
              else
                Column(
                  children: [
                    Center(child: donutWidget),
                    const SizedBox(height: 14),
                    legendWidget,
                  ],
                ),
            ],
          );
        },
      ),
    );
  }
}

Color _limitationColor(int idx) {
  const colors = [
    Color(0xFFD97706),
    Color(0xFF1E3A8A),
    Color(0xFF0D9488),
    Color(0xFF7C3AED),
  ];
  return colors[idx % colors.length];
}

class _DonutChartPainter extends CustomPainter {
  final List<MapEntry<String, int>> entries;
  final int total;
  final String? selectedCategory;

  _DonutChartPainter({
    required this.entries,
    required this.total,
    required this.selectedCategory,
  });

  @override
  void paint(Canvas canvas, Size size) {
    if (total <= 0 || entries.isEmpty) return;
    final center = Offset(size.width / 2, size.height / 2);
    final radius = math.min(size.width, size.height) / 2 - 12;
    final rect = Rect.fromCircle(center: center, radius: radius);

    double startAngle = -math.pi / 2;
    for (int i = 0; i < entries.length; i++) {
      final e = entries[i];
      final sweep = (e.value / total) * math.pi * 2;
      final isDimmed = selectedCategory != null && selectedCategory != e.key;
      final paint = Paint()
        ..color = isDimmed
            ? _limitationColor(i).withAlpha(80)
            : _limitationColor(i)
        ..style = PaintingStyle.stroke
        ..strokeWidth = (selectedCategory == e.key) ? 24 : 20
        ..strokeCap = StrokeCap.butt;

      canvas.drawArc(rect, startAngle, sweep, false, paint);
      startAngle += sweep;
    }
  }

  @override
  bool shouldRepaint(covariant _DonutChartPainter oldDelegate) {
    return oldDelegate.entries != entries ||
        oldDelegate.selectedCategory != selectedCategory;
  }
}
