import 'package:flutter/material.dart';
import '../services/api_service.dart';
import 'results_view.dart';

class SearchView extends StatefulWidget {
  final String? initialQuery;
  final String? initialInputType;

  const SearchView({
    super.key,
    this.initialQuery,
    this.initialInputType,
  });

  @override
  State<SearchView> createState() => _SearchViewState();
}

class _SearchViewState extends State<SearchView> {
  final _formKey = GlobalKey<FormState>();
  late final TextEditingController _queryController;
  final ApiService _apiService = ApiService();

  String _selectedInputType = 'single_line'; // 'single_line' or 'paragraph'
  String _selectedRetrievalMode = 'lexical'; // 'lexical' or 'semantic'
  int _selectedTopK = 5;
  bool _isLoading = false;
  String? _errorMessage;

  final List<String> _sampleQueries = [
    'machine learning healthcare',
    'natural language processing medical',
    'transformers text classification',
    'graph neural networks drug discovery',
    'computer vision medical image segmentation',
    'hybrid retrieval academic',
  ];

  @override
  void initState() {
    super.initState();
    _selectedInputType = widget.initialInputType ?? 'single_line';
    _queryController = TextEditingController(text: widget.initialQuery ?? '');
    if (widget.initialQuery != null && widget.initialQuery!.trim().isNotEmpty) {
      WidgetsBinding.instance.addPostFrameCallback((_) {
        _performSearch();
      });
    }
  }

  @override
  void dispose() {
    _queryController.dispose();
    super.dispose();
  }

  Future<void> _performSearch() async {
    final query = _queryController.text.trim();
    if (query.isEmpty) {
      setState(() {
        _errorMessage = _selectedInputType == 'single_line'
            ? 'Please enter a search query'
            : 'Please enter a research paragraph or abstract description';
      });
      return;
    }

    setState(() {
      _isLoading = true;
      _errorMessage = null;
    });

    try {
      final response = await _apiService.searchPapers(
        query,
        inputType: _selectedInputType,
        topK: _selectedTopK,
        mode: _selectedRetrievalMode,
      );
      if (!mounted) return;

      Navigator.of(context).push(
        MaterialPageRoute(
          builder: (context) => ResultsView(searchResponse: response),
        ),
      );
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _errorMessage = e.toString();
      });
    } finally {
      if (mounted) {
        setState(() {
          _isLoading = false;
        });
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final isSingleLine = _selectedInputType == 'single_line';

    return Scaffold(
      appBar: AppBar(
        title: const Text('Search Papers'),
      ),
      body: SingleChildScrollView(
        padding: const EdgeInsets.all(24.0),
        child: Form(
          key: _formKey,
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(
                'Search Research Papers',
                style: theme.textTheme.headlineSmall?.copyWith(
                  fontWeight: FontWeight.bold,
                ),
              ),
              const SizedBox(height: 8),
              Text(
                'Choose an input mode to discover and rank academic papers using weighted keyword retrieval.',
                style: theme.textTheme.bodyMedium?.copyWith(
                  color: theme.colorScheme.outline,
                ),
              ),
              const SizedBox(height: 20),

              // Input Mode Selector (Single-line vs Paragraph)
              SegmentedButton<String>(
                segments: const [
                  ButtonSegment<String>(
                    value: 'single_line',
                    label: Text('Single-line Query'),
                    icon: Icon(Icons.search, size: 18),
                  ),
                  ButtonSegment<String>(
                    value: 'paragraph',
                    label: Text('Paragraph / Abstract'),
                    icon: Icon(Icons.notes, size: 18),
                  ),
                ],
                selected: {_selectedInputType},
                onSelectionChanged: (Set<String> newSelection) {
                  setState(() {
                    _selectedInputType = newSelection.first;
                    _errorMessage = null;
                  });
                },
                style: const ButtonStyle(
                  visualDensity: VisualDensity.comfortable,
                ),
              ),

              const SizedBox(height: 20),

              // Research Input Box (Single-line or Multiline Area)
              if (isSingleLine)
                TextFormField(
                  key: const ValueKey('single_line_input'),
                  controller: _queryController,
                  decoration: InputDecoration(
                    labelText: 'Research Query',
                    hintText: 'e.g. transformer based medical image classification',
                    prefixIcon: const Icon(Icons.search),
                    suffixIcon: _queryController.text.isNotEmpty
                        ? IconButton(
                            icon: const Icon(Icons.clear),
                            onPressed: () {
                              _queryController.clear();
                              setState(() {});
                            },
                          )
                        : null,
                    border: OutlineInputBorder(
                      borderRadius: BorderRadius.circular(14),
                    ),
                    filled: true,
                    fillColor: theme.colorScheme.surfaceContainerHighest.withAlpha(50),
                  ),
                  textInputAction: TextInputAction.search,
                  onFieldSubmitted: (_) => _performSearch(),
                  onChanged: (_) {
                    if (_errorMessage != null) {
                      setState(() {
                        _errorMessage = null;
                      });
                    }
                  },
                )
              else
                TextFormField(
                  key: const ValueKey('paragraph_input'),
                  controller: _queryController,
                  minLines: 4,
                  maxLines: 8,
                  decoration: InputDecoration(
                    labelText: 'Research Paragraph / Description',
                    hintText:
                        'Paste or type your research question, abstract, or problem description here...\n\ne.g. I am interested in transformer-based approaches for medical image classification, especially methods that improve classification performance when only a limited amount of labelled medical data is available.',
                    alignLabelWithHint: true,
                    prefixIcon: const Padding(
                      padding: EdgeInsets.only(bottom: 80.0),
                      child: Icon(Icons.notes),
                    ),
                    suffixIcon: _queryController.text.isNotEmpty
                        ? Padding(
                            padding: const EdgeInsets.only(bottom: 80.0),
                            child: IconButton(
                              icon: const Icon(Icons.clear),
                              onPressed: () {
                                _queryController.clear();
                                setState(() {});
                              },
                            ),
                          )
                        : null,
                    border: OutlineInputBorder(
                      borderRadius: BorderRadius.circular(14),
                    ),
                    filled: true,
                    fillColor: theme.colorScheme.surfaceContainerHighest.withAlpha(50),
                  ),
                  onChanged: (_) {
                    if (_errorMessage != null) {
                      setState(() {
                        _errorMessage = null;
                      });
                    }
                  },
                ),

              if (_errorMessage != null) ...[
                const SizedBox(height: 10),
                Row(
                  children: [
                    Icon(Icons.error_outline, size: 16, color: theme.colorScheme.error),
                    const SizedBox(width: 6),
                    Expanded(
                      child: Text(
                        _errorMessage!,
                        style: TextStyle(color: theme.colorScheme.error, fontSize: 13),
                      ),
                    ),
                  ],
                ),
              ],

              const SizedBox(height: 20),

              // Top-K Selection
              Row(
                children: [
                  Text(
                    'Top-K Results:',
                    style: theme.textTheme.titleSmall?.copyWith(fontWeight: FontWeight.w600),
                  ),
                  const SizedBox(width: 14),
                  Wrap(
                    spacing: 8,
                    children: [3, 5, 10, 15, 20].map((k) {
                      final isSelected = _selectedTopK == k;
                      return ChoiceChip(
                        label: Text('$k'),
                        selected: isSelected,
                        onSelected: (selected) {
                          if (selected) {
                            setState(() {
                              _selectedTopK = k;
                            });
                          }
                        },
                      );
                    }).toList(),
                  ),
                ],
              ),

              const SizedBox(height: 18),

              // Retrieval Mode Selection (Lexical vs Semantic)
              Row(
                children: [
                  Text(
                    'Retrieval Mode:',
                    style: theme.textTheme.titleSmall?.copyWith(fontWeight: FontWeight.w600),
                  ),
                  const SizedBox(width: 14),
                  SegmentedButton<String>(
                    key: const ValueKey('retrieval_mode_selector'),
                    segments: const [
                      ButtonSegment<String>(
                        value: 'lexical',
                        label: Text('Lexical'),
                        icon: Icon(Icons.spellcheck, size: 16),
                      ),
                      ButtonSegment<String>(
                        value: 'semantic',
                        label: Text('Semantic'),
                        icon: Icon(Icons.psychology, size: 16),
                      ),
                      ButtonSegment<String>(
                        value: 'hybrid',
                        label: Text('Hybrid'),
                        icon: Icon(Icons.hub_outlined, size: 16),
                      ),
                    ],
                    selected: {_selectedRetrievalMode},
                    onSelectionChanged: (Set<String> newSelection) {
                      setState(() {
                        _selectedRetrievalMode = newSelection.first;
                      });
                    },
                    style: const ButtonStyle(
                      visualDensity: VisualDensity.compact,
                    ),
                  ),
                ],
              ),

              const SizedBox(height: 24),

              // Search Action Button
              SizedBox(
                width: double.infinity,
                height: 50,
                child: FilledButton.icon(
                  onPressed: _isLoading ? null : _performSearch,
                  icon: _isLoading
                      ? const SizedBox(
                          width: 20,
                          height: 20,
                          child: CircularProgressIndicator(
                            strokeWidth: 2,
                            color: Colors.white,
                          ),
                        )
                      : const Icon(Icons.search),
                  label: Text(
                    _isLoading ? 'Retrieving Papers...' : 'SEARCH',
                    style: const TextStyle(fontSize: 16, fontWeight: FontWeight.bold),
                  ),
                  style: FilledButton.styleFrom(
                    shape: RoundedRectangleBorder(
                      borderRadius: BorderRadius.circular(14),
                    ),
                  ),
                ),
              ),

              const SizedBox(height: 36),

              // Suggested Queries Section
              Text(
                'Suggested Topics',
                style: theme.textTheme.titleSmall?.copyWith(
                  fontWeight: FontWeight.bold,
                  color: theme.colorScheme.onSurfaceVariant,
                ),
              ),
              const SizedBox(height: 12),
              Wrap(
                spacing: 8,
                runSpacing: 8,
                children: _sampleQueries.map((sample) {
                  return ActionChip(
                    avatar: const Icon(Icons.lightbulb_outline, size: 16),
                    label: Text(sample),
                    onPressed: () {
                      _queryController.text = sample;
                      setState(() {});
                      _performSearch();
                    },
                  );
                }).toList(),
              ),
            ],
          ),
        ),
      ),
    );
  }
}
