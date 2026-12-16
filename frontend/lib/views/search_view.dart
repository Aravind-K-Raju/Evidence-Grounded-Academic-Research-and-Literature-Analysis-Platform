import 'dart:typed_data';
import 'package:file_picker/file_picker.dart';
import 'package:flutter/material.dart';
import '../models/search_result.dart';
import '../services/api_service.dart';
import 'research_insights_view.dart';
import 'widgets/auth_app_bar_button.dart';

class SelectedPdfFile {
  final String name;
  final int sizeBytes;
  final Uint8List bytes;

  const SelectedPdfFile({
    required this.name,
    required this.sizeBytes,
    required this.bytes,
  });
}

class SearchView extends StatefulWidget {
  final String? initialQuery;
  final String? initialInputType;
  final String? initialMode;
  final int? initialTopK;
  final ApiService? apiService;
  final Future<SelectedPdfFile?> Function()? onPickPdf;

  const SearchView({
    super.key,
    this.initialQuery,
    this.initialInputType,
    this.initialMode,
    this.initialTopK,
    this.apiService,
    this.onPickPdf,
  });

  @override
  State<SearchView> createState() => _SearchViewState();
}

class _SearchViewState extends State<SearchView> {
  static const int _maxClientPdfBytes = 15 * 1024 * 1024; // 15 MB

  final _formKey = GlobalKey<FormState>();
  late final TextEditingController _queryController;
  late final ApiService _apiService;

  String _selectedInputType = 'single_line'; // 'single_line', 'paragraph', or 'pdf'
  String _selectedRetrievalMode = 'federated'; // 'federated' (default), 'hybrid', 'semantic', 'lexical'
  int _selectedTopK = 15;
  SelectedPdfFile? _selectedPdf;
  bool _isLoading = false;
  String? _errorMessage;
  int _searchRequestId = 0;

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
    _apiService = widget.apiService ?? ApiService();
    _selectedInputType = widget.initialInputType == 'pdf'
        ? 'single_line'
        : (widget.initialInputType ?? 'single_line');
    _selectedRetrievalMode = widget.initialMode ?? 'federated';
    _selectedTopK = widget.initialTopK ?? 15;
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

  Future<void> _pickPdfFile() async {
    try {
      final SelectedPdfFile? picked;
      if (widget.onPickPdf != null) {
        picked = await widget.onPickPdf!();
      } else {
        final result = await FilePicker.platform.pickFiles(
          type: FileType.custom,
          allowedExtensions: const ['pdf'],
          withData: true,
        );
        if (result == null || result.files.isEmpty) {
          return;
        }
        final file = result.files.first;
        final bytes = file.bytes;
        if (bytes == null) {
          if (mounted) {
            setState(() {
              _errorMessage = 'Could not read the selected PDF bytes. Please try another file.';
            });
          }
          return;
        }
        picked = SelectedPdfFile(
          name: file.name,
          sizeBytes: file.size > 0 ? file.size : bytes.length,
          bytes: bytes,
        );
      }

      if (!mounted || picked == null) return;

      if (!picked.name.toLowerCase().endsWith('.pdf')) {
        setState(() {
          _errorMessage = 'Please select a valid .pdf research paper file.';
        });
        return;
      }

      if (picked.bytes.isEmpty || picked.sizeBytes <= 0) {
        setState(() {
          _errorMessage = 'The selected PDF file is empty.';
        });
        return;
      }

      if (picked.sizeBytes > _maxClientPdfBytes) {
        setState(() {
          _errorMessage = 'Selected PDF exceeds the 15 MB upload limit.';
        });
        return;
      }

      setState(() {
        _selectedPdf = picked;
        _errorMessage = null;
      });
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _errorMessage = 'Unable to pick PDF file: $e';
      });
    }
  }

  void _removeSelectedPdf() {
    setState(() {
      _selectedPdf = null;
      _errorMessage = null;
    });
  }

  String _formatFileSize(int bytes) {
    if (bytes < 1024) return '$bytes B';
    if (bytes < 1024 * 1024) return '${(bytes / 1024).toStringAsFixed(1)} KB';
    return '${(bytes / (1024 * 1024)).toStringAsFixed(2)} MB';
  }

  Future<void> _performSearch() async {
    final currentRequestId = ++_searchRequestId;

    if (_selectedInputType == 'pdf') {
      final pdf = _selectedPdf;
      if (pdf == null) {
        setState(() {
          _errorMessage = 'Please select a PDF research paper before searching.';
        });
        return;
      }

      setState(() {
        _isLoading = true;
        _errorMessage = null;
      });

      try {
        final response = await _apiService.searchByPdf(
          pdfBytes: pdf.bytes,
          filename: pdf.name,
          mode: _selectedRetrievalMode,
          topK: _selectedTopK,
        );
        if (!mounted || currentRequestId != _searchRequestId) return;

        Navigator.of(context).push(
          MaterialPageRoute(
            builder: (context) => ResearchInsightsView(
              query: response.query,
              mode: response.mode,
              papers: response.papers,
              resultCount: response.resultCount,
              topK: response.topK,
              inputType: response.inputType,
              apiService: _apiService,
            ),
          ),
        );
      } catch (e) {
        if (!mounted || currentRequestId != _searchRequestId) return;
        setState(() {
          _errorMessage = e.toString();
        });
      } finally {
        if (mounted && currentRequestId == _searchRequestId) {
          setState(() {
            _isLoading = false;
          });
        }
      }
      return;
    }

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
      final SearchResultResponse response;
      if (_selectedRetrievalMode == 'federated') {
        response = await _apiService.searchFederated(
          query,
          limit: _selectedTopK,
        );
      } else {
        response = await _apiService.searchPapers(
          query,
          inputType: _selectedInputType,
          topK: _selectedTopK,
          mode: _selectedRetrievalMode,
        );
      }
      if (!mounted || currentRequestId != _searchRequestId) return;

      Navigator.of(context).push(
        MaterialPageRoute(
          builder: (context) => ResearchInsightsView(
            query: response.query,
            mode: response.mode,
            papers: response.papers,
            resultCount: response.resultCount,
            topK: response.topK,
            inputType: response.inputType,
            apiService: _apiService,
          ),
        ),
      );
    } catch (e) {
      if (!mounted || currentRequestId != _searchRequestId) return;
      setState(() {
        _errorMessage = e.toString();
      });
    } finally {
      if (mounted && currentRequestId == _searchRequestId) {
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
    final isPdf = _selectedInputType == 'pdf';

    return Scaffold(
      appBar: AppBar(
        title: const Text('Search Papers'),
        actions: const [
          AuthAppBarButton(),
        ],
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
                'Discover academic papers using a text query, research paragraph, or temporary PDF paper input focused on research topic and problem relevance.',
                style: theme.textTheme.bodyMedium?.copyWith(
                  color: theme.colorScheme.outline,
                ),
              ),
              const SizedBox(height: 20),

              // Input Mode Selector (Single-line, Paragraph, PDF)
              SingleChildScrollView(
                scrollDirection: Axis.horizontal,
                child: SegmentedButton<String>(
                  key: const ValueKey('input_mode_selector'),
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
                    ButtonSegment<String>(
                      value: 'pdf',
                      label: Text('PDF Paper'),
                      icon: Icon(Icons.picture_as_pdf_outlined, size: 18),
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
              ),

              const SizedBox(height: 20),

              // Research Input Box (Single-line, Paragraph, or Temporary PDF Upload)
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
              else if (isPdf)
                Container(
                  key: const ValueKey('pdf_input_card'),
                  width: double.infinity,
                  padding: const EdgeInsets.all(18),
                  decoration: BoxDecoration(
                    color: theme.colorScheme.surfaceContainerHighest.withAlpha(50),
                    borderRadius: BorderRadius.circular(14),
                    border: Border.all(color: theme.colorScheme.outlineVariant),
                  ),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Row(
                        children: [
                          Icon(Icons.picture_as_pdf_outlined, color: theme.colorScheme.primary),
                          const SizedBox(width: 8),
                          Expanded(
                            child: Text(
                              'Upload Research Paper (PDF)',
                              style: theme.textTheme.titleSmall?.copyWith(fontWeight: FontWeight.bold),
                            ),
                          ),
                        ],
                      ),
                      const SizedBox(height: 6),
                      Text(
                        'Used temporarily to extract the paper\'s central research topic and problem. Neither the PDF nor its full text is stored in the database.',
                        style: theme.textTheme.bodySmall?.copyWith(color: theme.colorScheme.outline),
                      ),
                      const SizedBox(height: 14),
                      if (_selectedPdf == null)
                        OutlinedButton.icon(
                          key: const Key('btn_select_pdf'),
                          onPressed: _isLoading ? null : _pickPdfFile,
                          icon: const Icon(Icons.upload_file),
                          label: const Text('Select PDF Paper'),
                        )
                      else
                        Container(
                          padding: const EdgeInsets.all(12),
                          decoration: BoxDecoration(
                            color: Colors.white,
                            borderRadius: BorderRadius.circular(10),
                            border: Border.all(color: const Color(0xFFBFDBFE)),
                          ),
                          child: Wrap(
                            alignment: WrapAlignment.spaceBetween,
                            crossAxisAlignment: WrapCrossAlignment.center,
                            spacing: 12,
                            runSpacing: 8,
                            children: [
                              Row(
                                mainAxisSize: MainAxisSize.min,
                                children: [
                                  const Icon(Icons.description_outlined, color: Color(0xFF1E3A8A), size: 20),
                                  const SizedBox(width: 8),
                                  ConstrainedBox(
                                    constraints: const BoxConstraints(maxWidth: 320),
                                    child: Column(
                                      crossAxisAlignment: CrossAxisAlignment.start,
                                      children: [
                                        Text(
                                          _selectedPdf!.name,
                                          overflow: TextOverflow.ellipsis,
                                          style: const TextStyle(
                                            fontWeight: FontWeight.w600,
                                            fontSize: 13,
                                            color: Color(0xFF0F172A),
                                          ),
                                        ),
                                        Text(
                                          _formatFileSize(_selectedPdf!.sizeBytes),
                                          style: const TextStyle(fontSize: 11.5, color: Color(0xFF64748B)),
                                        ),
                                      ],
                                    ),
                                  ),
                                ],
                              ),
                              Wrap(
                                spacing: 8,
                                children: [
                                  OutlinedButton.icon(
                                    key: const Key('btn_replace_pdf'),
                                    onPressed: _isLoading ? null : _pickPdfFile,
                                    icon: const Icon(Icons.swap_horiz, size: 16),
                                    label: const Text('Replace'),
                                  ),
                                  TextButton.icon(
                                    key: const Key('btn_remove_pdf'),
                                    onPressed: _isLoading ? null : _removeSelectedPdf,
                                    icon: const Icon(Icons.close, size: 16),
                                    label: const Text('Remove'),
                                  ),
                                ],
                              ),
                            ],
                          ),
                        ),
                    ],
                  ),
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

              // Top-K Selection (default 15)
              Row(
                children: [
                  Text(
                    'Top-K Results:',
                    style: theme.textTheme.titleSmall?.copyWith(fontWeight: FontWeight.w600),
                  ),
                  const SizedBox(width: 14),
                  Expanded(
                    child: Wrap(
                      spacing: 8,
                      runSpacing: 6,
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
                  ),
                ],
              ),

              const SizedBox(height: 18),

              // Search Method Dropdown (Federated Search default)
              Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    'Search Method:',
                    style: theme.textTheme.titleSmall?.copyWith(fontWeight: FontWeight.w600),
                  ),
                  const SizedBox(height: 8),
                  InputDecorator(
                    decoration: InputDecoration(
                      border: OutlineInputBorder(
                        borderRadius: BorderRadius.circular(12),
                      ),
                      contentPadding: const EdgeInsets.symmetric(horizontal: 14, vertical: 4),
                      filled: true,
                      fillColor: theme.colorScheme.surfaceContainerHighest.withAlpha(40),
                    ),
                    child: DropdownButtonHideUnderline(
                      child: DropdownButton<String>(
                        key: const ValueKey('retrieval_mode_dropdown'),
                        value: _selectedRetrievalMode,
                        isExpanded: true,
                        onChanged: _isLoading
                            ? null
                            : (String? newValue) {
                                if (newValue == null) return;
                                setState(() {
                                  _selectedRetrievalMode = newValue;
                                  _errorMessage = null;
                                });
                              },
                        items: const [
                          DropdownMenuItem<String>(
                            value: 'federated',
                            child: Text('Federated Search'),
                          ),
                          DropdownMenuItem<String>(
                            value: 'hybrid',
                            child: Text('Hybrid Search'),
                          ),
                          DropdownMenuItem<String>(
                            value: 'semantic',
                            child: Text('Semantic Search'),
                          ),
                          DropdownMenuItem<String>(
                            value: 'lexical',
                            child: Text('Lexical Search'),
                          ),
                        ],
                      ),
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
                    _isLoading
                        ? (isPdf
                            ? 'Analyzing PDF topic & retrieving papers...'
                            : (_selectedRetrievalMode == 'federated'
                                ? 'Federated Search in progress...'
                                : 'Retrieving Papers...'))
                        : 'SEARCH',
                    style: const TextStyle(fontSize: 16, fontWeight: FontWeight.bold),
                  ),
                  style: FilledButton.styleFrom(
                    shape: RoundedRectangleBorder(
                      borderRadius: BorderRadius.circular(14),
                    ),
                  ),
                ),
              ),

              if (_isLoading && (_selectedRetrievalMode == 'federated' || isPdf)) ...[
                const SizedBox(height: 12),
                Container(
                  padding: const EdgeInsets.all(12),
                  decoration: BoxDecoration(
                    color: theme.colorScheme.primaryContainer.withAlpha(50),
                    borderRadius: BorderRadius.circular(10),
                    border: Border.all(color: theme.colorScheme.primary.withAlpha(80)),
                  ),
                  child: Row(
                    children: [
                      Icon(Icons.info_outline, size: 18, color: theme.colorScheme.primary),
                      const SizedBox(width: 8),
                      Expanded(
                        child: Text(
                          isPdf
                              ? 'Extracting research topic and problem from the uploaded PDF and searching relevant papers...'
                              : 'Querying local corpus and live OpenAlex works, then applying cross-encoder reranking. This may take a few moments...',
                          style: TextStyle(
                            fontSize: 12,
                            color: theme.colorScheme.primary,
                            fontStyle: FontStyle.italic,
                          ),
                        ),
                      ),
                    ],
                  ),
                ),
              ],

              const SizedBox(height: 36),

              // Suggested Queries Section
              if (!isPdf) ...[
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
            ],
          ),
        ),
      ),
    );
  }
}
