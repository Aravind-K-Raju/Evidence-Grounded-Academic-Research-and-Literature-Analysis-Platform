import 'package:flutter/material.dart';
import 'package:intl/intl.dart';
import '../models/insights.dart';
import '../models/paper.dart';
import '../models/search_result.dart';
import '../services/api_service.dart';
import '../services/insight_extractor.dart';
import '../utils/url_launcher_util.dart';
import 'paper_details_view.dart';
import 'profile_view.dart';
import 'search_view.dart';
import 'widgets/auth_app_bar_button.dart';

class ResearchInsightsView extends StatefulWidget {
  final String query;
  final String mode; // 'lexical', 'semantic', 'hybrid', 'federated'
  final List<Paper> papers;
  final int? resultCount;
  final int? topK;
  final String? inputType;
  final ResearchInsights? initialInsights;
  final bool hasError;
  final String? errorMessage;
  final VoidCallback? onRetry;
  final ApiService? apiService;

  const ResearchInsightsView({
    super.key,
    required this.query,
    this.mode = 'hybrid',
    required this.papers,
    this.resultCount,
    this.topK,
    this.inputType,
    this.initialInsights,
    this.hasError = false,
    this.errorMessage,
    this.onRetry,
    this.apiService,
  });

  @override
  State<ResearchInsightsView> createState() => _ResearchInsightsViewState();
}

class _ResearchInsightsViewState extends State<ResearchInsightsView> {
  late final ApiService _apiService;
  late TextEditingController _searchController;
  late String _currentQuery;
  late String _currentMode;
  late int? _currentTopK;
  late String? _currentInputType;

  // Extracted analytics state (dynamically derived from retrieved papers)
  late ResearchInsights _insights;

  // Active papers state (sorted as user requests)
  late List<Paper> _papers;
  final Set<int> _expandedPaperIds = <int>{};
  final Map<int, Paper> _cachedFullPapers = <int, Paper>{};
  final Set<int> _fetchingDetailIds = <int>{};

  // Right panel active tab: 0=Trends, 1=Methods, 2=Technologies, 3=Limitations, 4=Others
  int _selectedAnalyticsTab = 0;

  // Sorting: 'default', 'year_desc', 'year_asc', 'title_asc'
  String _selectedSort = 'default';
  bool _isSearching = false;
  // Desktop sidebar collapse state
  bool _isSidebarCollapsed = false;

  @override
  void initState() {
    super.initState();
    _apiService = widget.apiService ?? ApiService();
    _currentQuery = widget.query;
    _currentMode = widget.mode;
    _currentTopK = widget.topK;
    _currentInputType = widget.inputType;
    _searchController = TextEditingController(text: _currentQuery);
    _papers = List<Paper>.from(widget.papers);

    // Compute analytics strictly from the retrieved result set
    _insights = widget.initialInsights ?? InsightExtractor.extract(_papers);
  }

  @override
  void didUpdateWidget(covariant ResearchInsightsView oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (oldWidget.papers != widget.papers || oldWidget.query != widget.query || oldWidget.mode != widget.mode) {
      _currentQuery = widget.query;
      _currentMode = widget.mode;
      _currentTopK = widget.topK;
      _currentInputType = widget.inputType;
      _papers = List<Paper>.from(widget.papers);
      _insights = widget.initialInsights ?? InsightExtractor.extract(_papers);
      _searchController.text = _currentQuery;
    }
  }

  @override
  void dispose() {
    _searchController.dispose();
    super.dispose();
  }

  void _navigateToSearch({String? initialQuery}) {
    Navigator.of(context).push(
      MaterialPageRoute(
        builder: (context) => SearchView(
          initialQuery: initialQuery,
          apiService: _apiService,
        ),
      ),
    );
  }

  void _navigateToProfile() {
    Navigator.of(context).push(
      MaterialPageRoute(
        builder: (context) => const ProfileView(),
      ),
    );
  }

  void _navigateToHome() {
    Navigator.of(context).popUntil((route) => route.isFirst);
  }

  Future<void> _performSearch(String query) async {
    final trimmed = query.trim();
    if (trimmed.isEmpty) return;

    setState(() => _isSearching = true);
    try {
      final SearchResultResponse response;
      if (_currentMode == 'federated') {
        response = await _apiService.searchFederated(
          trimmed,
          limit: _currentTopK ?? 10,
        );
      } else {
        response = await _apiService.searchPapers(
          trimmed,
          inputType: _currentInputType ?? 'single_line',
          topK: _currentTopK ?? 10,
          mode: _currentMode,
        );
      }
      if (!mounted) return;
      setState(() {
        _currentQuery = response.query;
        _currentMode = response.mode;
        _currentTopK = response.topK;
        _currentInputType = response.inputType;
        _papers = List<Paper>.from(response.papers);
        _insights = InsightExtractor.extract(_papers);
        _searchController.text = response.query;
        _expandedPaperIds.clear();
        _cachedFullPapers.clear();
        _fetchingDetailIds.clear();
        _selectedSort = 'default';
      });
    } catch (e) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text('Search failed: $e')),
      );
    } finally {
      if (mounted) {
        setState(() => _isSearching = false);
      }
    }
  }

  void _togglePaperExpansion(Paper paper) {
    final id = paper.id;
    setState(() {
      if (_expandedPaperIds.contains(id)) {
        _expandedPaperIds.remove(id);
      } else {
        _expandedPaperIds.add(id);
        if (!_cachedFullPapers.containsKey(id)) {
          _cachedFullPapers[id] = paper;
        }
        if (id > 0 && !_fetchingDetailIds.contains(id)) {
          _fetchingDetailIds.add(id);
          _apiService.fetchPaperDetails(id).then((fullPaper) {
            if (mounted) {
              setState(() {
                _cachedFullPapers[id] = fullPaper;
                _fetchingDetailIds.remove(id);
              });
            }
          }).catchError((_) {
            if (mounted) {
              setState(() => _fetchingDetailIds.remove(id));
            }
          });
        }
      }
    });
  }

  void _navigateToPaper(int paperId, {Paper? paper}) {
    Navigator.of(context).push(
      MaterialPageRoute(
        builder: (context) => PaperDetailsView(
          paperId: paperId,
          initialPaper: paper ?? _cachedFullPapers[paperId],
        ),
      ),
    );
  }

  List<Paper> _getSortedPapers() {
    final list = List<Paper>.from(_papers);
    switch (_selectedSort) {
      case 'year_desc':
        list.sort((a, b) => (b.publicationYear ?? 0).compareTo(a.publicationYear ?? 0));
        break;
      case 'year_asc':
        list.sort((a, b) => (a.publicationYear ?? 0).compareTo(b.publicationYear ?? 0));
        break;
      case 'title_asc':
        list.sort((a, b) => a.title.toLowerCase().compareTo(b.title.toLowerCase()));
        break;
      case 'default':
      default:
        break;
    }
    return list;
  }

  @override
  Widget build(BuildContext context) {
    return LayoutBuilder(
      builder: (context, constraints) {
        final isDesktop = constraints.maxWidth >= 900;

        return Scaffold(
          backgroundColor: const Color(0xFFF8FAFC),
          appBar: isDesktop ? null : _buildMobileAppBar(),
          drawer: isDesktop ? null : _buildMobileDrawer(),
          body: Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              if (isDesktop) _buildDesktopSidebar(),
              Expanded(
                child: _buildMainContent(isDesktop, constraints.maxWidth),
              ),
            ],
          ),
        );
      },
    );
  }

  PreferredSizeWidget _buildMobileAppBar() {
    return AppBar(
      title: const Text(
        'Research Insights',
        style: TextStyle(fontSize: 18, fontWeight: FontWeight.bold, color: Color(0xFF0F172A)),
      ),
      actions: [
        IconButton(
          icon: const Icon(Icons.person_outline),
          tooltip: 'Profile',
          onPressed: _navigateToProfile,
        ),
      ],
    );
  }

  Widget _buildMobileDrawer() {
    return Drawer(
      child: SafeArea(
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Padding(
              padding: const EdgeInsets.all(20.0),
              child: Row(
                children: [
                  Container(
                    padding: const EdgeInsets.all(8),
                    decoration: BoxDecoration(
                      color: const Color(0xFF1E3A8A).withAlpha(25),
                      borderRadius: BorderRadius.circular(8),
                    ),
                    child: const Icon(Icons.auto_stories, color: Color(0xFF1E3A8A), size: 22),
                  ),
                  const SizedBox(width: 12),
                  const Expanded(
                    child: Text(
                      'Research Paper Explorer',
                      style: TextStyle(fontWeight: FontWeight.bold, fontSize: 16, color: Color(0xFF0F172A)),
                      overflow: TextOverflow.ellipsis,
                    ),
                  ),
                ],
              ),
            ),
            const Divider(height: 1),
            _buildDrawerNavItem(Icons.dashboard_outlined, 'Home', 0),
            _buildDrawerNavItem(Icons.search, 'Search Papers', 1),
            _buildDrawerNavItem(Icons.bookmark_border, 'Saved Papers', 2, isMuted: true),
            _buildDrawerNavItem(Icons.person_outline, 'Profile', 3),
          ],
        ),
      ),
    );
  }

  Widget _buildDrawerNavItem(IconData icon, String label, int index, {bool isMuted = false}) {
    final fgColor = isMuted ? const Color(0xFF94A3B8) : const Color(0xFF334155);

    return Padding(
      padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 3),
      child: InkWell(
        onTap: () {
          Navigator.of(context).pop();
          if (index == 0) {
            _navigateToHome();
          } else if (index == 1) {
            _navigateToSearch();
          } else if (index == 2) {
            ScaffoldMessenger.of(context).showSnackBar(
              const SnackBar(content: Text('Saved Papers feature is planned for Phase 2.')),
            );
          } else if (index == 3) {
            _navigateToProfile();
          }
        },
        borderRadius: BorderRadius.circular(8),
        child: Container(
          padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 10),
          decoration: BoxDecoration(
            color: Colors.transparent,
            borderRadius: BorderRadius.circular(8),
          ),
          child: Row(
            children: [
              Icon(icon, size: 19, color: fgColor),
              const SizedBox(width: 12),
              Expanded(
                child: Text(
                  label,
                  style: TextStyle(
                    fontSize: 13.5,
                    fontWeight: isMuted ? FontWeight.normal : FontWeight.w500,
                    color: fgColor,
                  ),
                  overflow: TextOverflow.ellipsis,
                ),
              ),
              if (isMuted)
                Container(
                  padding: const EdgeInsets.symmetric(horizontal: 5, vertical: 1),
                  decoration: BoxDecoration(
                    color: const Color(0xFFF1F5F9),
                    borderRadius: BorderRadius.circular(4),
                  ),
                  child: const Text('Later', style: TextStyle(fontSize: 9, color: Color(0xFF94A3B8))),
                ),
            ],
          ),
        ),
      ),
    );
  }

  Widget _buildDesktopSidebar() {
    final width = _isSidebarCollapsed ? 72.0 : 230.0;
    return AnimatedContainer(
      duration: const Duration(milliseconds: 200),
      curve: Curves.easeInOut,
      clipBehavior: Clip.hardEdge,
      width: width,
      decoration: const BoxDecoration(
        color: Colors.white,
        border: Border(right: BorderSide(color: Color(0xFFE2E8F0))),
      ),
      child: SingleChildScrollView(
        scrollDirection: Axis.horizontal,
        physics: const NeverScrollableScrollPhysics(),
        child: SizedBox(
          width: width,
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Padding(
                padding: EdgeInsets.symmetric(
                  horizontal: _isSidebarCollapsed ? 12 : 20,
                  vertical: 20,
                ),
                child: _isSidebarCollapsed
                    ? Center(
                        child: IconButton(
                          key: const Key('btn_toggle_sidebar'),
                          icon: const Icon(Icons.menu, color: Color(0xFF1E3A8A), size: 22),
                          tooltip: 'Expand sidebar',
                          onPressed: () => setState(() => _isSidebarCollapsed = false),
                        ),
                      )
                    : Row(
                        children: [
                          Container(
                            padding: const EdgeInsets.all(8),
                            decoration: BoxDecoration(
                              color: const Color(0xFF1E3A8A).withAlpha(20),
                              borderRadius: BorderRadius.circular(8),
                            ),
                            child: const Icon(Icons.auto_stories, color: Color(0xFF1E3A8A), size: 22),
                          ),
                          const SizedBox(width: 10),
                          const Expanded(
                            child: Text(
                              'Research Paper Explorer',
                              style: TextStyle(
                                fontWeight: FontWeight.bold,
                                fontSize: 15,
                                color: Color(0xFF0F172A),
                                letterSpacing: -0.3,
                              ),
                              maxLines: 2,
                              overflow: TextOverflow.ellipsis,
                            ),
                          ),
                          IconButton(
                            key: const Key('btn_toggle_sidebar'),
                            icon: const Icon(Icons.menu_open, color: Color(0xFF64748B), size: 20),
                            tooltip: 'Collapse sidebar',
                            onPressed: () => setState(() => _isSidebarCollapsed = true),
                          ),
                        ],
                      ),
              ),
              const Divider(height: 1, color: Color(0xFFE2E8F0)),
              const SizedBox(height: 12),
              _buildSidebarNavItem(Icons.dashboard_outlined, 'Home', 0, key: const Key('nav_home')),
              _buildSidebarNavItem(Icons.search, 'Search Papers', 1, key: const Key('nav_search_papers')),
              _buildSidebarNavItem(Icons.bookmark_border, 'Saved Papers', 2, isMuted: true, key: const Key('nav_saved_papers')),
              _buildSidebarNavItem(Icons.person_outline, 'Profile', 3, key: const Key('nav_profile')),
              const Spacer(),
              Padding(
                padding: EdgeInsets.all(_isSidebarCollapsed ? 8.0 : 16.0),
                child: _isSidebarCollapsed
                    ? Center(
                        child: Tooltip(
                          message: 'Query-Specific Analytics',
                          child: Container(
                            padding: const EdgeInsets.all(8),
                            decoration: BoxDecoration(
                              color: const Color(0xFFF1F5F9),
                              borderRadius: BorderRadius.circular(8),
                            ),
                            child: const Icon(Icons.shield_outlined, size: 18, color: Color(0xFF64748B)),
                          ),
                        ),
                      )
                    : Container(
                        padding: const EdgeInsets.all(12),
                        decoration: BoxDecoration(
                          color: const Color(0xFFF1F5F9),
                          borderRadius: BorderRadius.circular(10),
                        ),
                        child: const Row(
                          children: [
                            Icon(Icons.shield_outlined, size: 16, color: Color(0xFF64748B)),
                            SizedBox(width: 8),
                            Expanded(
                              child: Text(
                                'Query-Specific Analytics',
                                style: TextStyle(fontSize: 11, color: Color(0xFF64748B), fontWeight: FontWeight.w500),
                              ),
                            ),
                          ],
                        ),
                      ),
              ),
            ],
          ),
        ),
      ),
    );
  }

  Widget _buildSidebarNavItem(IconData icon, String label, int index, {bool isMuted = false, Key? key}) {
    final fgColor = isMuted ? const Color(0xFF94A3B8) : const Color(0xFF334155);

    void onNavTap() {
      if (index == 0) {
        _navigateToHome();
      } else if (index == 1) {
        _navigateToSearch();
      } else if (index == 2) {
        ScaffoldMessenger.of(context).showSnackBar(
          const SnackBar(content: Text('Saved Papers feature is planned for Phase 2.')),
        );
      } else if (index == 3) {
        _navigateToProfile();
      }
    }

    if (_isSidebarCollapsed) {
      return Padding(
        padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
        child: Semantics(
          label: label,
          button: true,
          child: Tooltip(
            message: label,
            child: InkWell(
              key: key,
              onTap: onNavTap,
              borderRadius: BorderRadius.circular(8),
              child: Container(
                width: 52,
                height: 44,
                decoration: BoxDecoration(
                  color: Colors.transparent,
                  borderRadius: BorderRadius.circular(8),
                ),
                child: Center(
                  child: Icon(icon, size: 20, color: fgColor),
                ),
              ),
            ),
          ),
        ),
      );
    }

    return Padding(
      padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 3),
      child: Semantics(
        label: label,
        button: true,
        child: InkWell(
          key: key,
          onTap: onNavTap,
          borderRadius: BorderRadius.circular(8),
          child: Container(
            padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 10),
            decoration: BoxDecoration(
              color: Colors.transparent,
              borderRadius: BorderRadius.circular(8),
            ),
            child: Row(
              children: [
                Icon(icon, size: 19, color: fgColor),
                const SizedBox(width: 12),
                Expanded(
                  child: Text(
                    label,
                    style: TextStyle(
                      fontSize: 13.5,
                      fontWeight: isMuted ? FontWeight.normal : FontWeight.w500,
                      color: fgColor,
                    ),
                    overflow: TextOverflow.ellipsis,
                  ),
                ),
                if (isMuted)
                  Container(
                    padding: const EdgeInsets.symmetric(horizontal: 5, vertical: 1),
                    decoration: BoxDecoration(
                      color: const Color(0xFFF1F5F9),
                      borderRadius: BorderRadius.circular(4),
                    ),
                    child: const Text('Later', style: TextStyle(fontSize: 9, color: Color(0xFF94A3B8))),
                  ),
              ],
            ),
          ),
        ),
      ),
    );
  }

  Widget _buildMainContent(bool isDesktop, double totalWidth) {
    if (widget.hasError) {
      return _buildErrorState(widget.errorMessage ?? 'Search retrieval request failed.');
    }

    if (_papers.isEmpty) {
      return _buildEmptyResultsState();
    }

    return SingleChildScrollView(
      padding: EdgeInsets.symmetric(
        horizontal: isDesktop ? 28.0 : 16.0,
        vertical: 20.0,
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          if (isDesktop) _buildTopHeaderRow(),
          if (isDesktop) const SizedBox(height: 20),

          // Heading & Subtitle
          const Text(
            'Research Insights',
            key: Key('heading_research_insights'),
            style: TextStyle(
              fontSize: 24,
              fontWeight: FontWeight.bold,
              color: Color(0xFF0F172A),
              letterSpacing: -0.4,
            ),
          ),
          const SizedBox(height: 4),
          const Text(
            'Explore trends, methods, technologies, and reported limitations across retrieved research papers.',
            style: TextStyle(fontSize: 13.5, color: Color(0xFF64748B)),
          ),
          const SizedBox(height: 16),

          // Compact Query Summary Strip (replaces 4 KPI cards)
          _buildQuerySummaryStrip(),
          const SizedBox(height: 20),

          // Main Two-Column Layout (or reflow on mobile)
          if (isDesktop)
            Row(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                // Left Column: Relevant Papers (~42% width)
                Expanded(
                  flex: 42,
                  child: _buildRelevantPapersCard(),
                ),
                const SizedBox(width: 20),
                // Right Column: Research Analytics (~58% width)
                Expanded(
                  flex: 58,
                  child: _buildResearchAnalyticsCard(),
                ),
              ],
            )
          else ...[
            _buildRelevantPapersCard(),
            const SizedBox(height: 20),
            _buildResearchAnalyticsCard(),
          ],
        ],
      ),
    );
  }

  Widget _buildTopHeaderRow() {
    return Row(
      children: [
        Expanded(
          child: Container(
            height: 42,
            decoration: BoxDecoration(
              color: Colors.white,
              borderRadius: BorderRadius.circular(10),
              border: Border.all(color: const Color(0xFFE2E8F0)),
            ),
            child: TextField(
              controller: _searchController,
              textInputAction: TextInputAction.search,
              onSubmitted: _performSearch,
              style: const TextStyle(fontSize: 13.5),
              decoration: InputDecoration(
                hintText: 'Search papers, authors, topics...',
                hintStyle: const TextStyle(fontSize: 13, color: Color(0xFF94A3B8)),
                prefixIcon: const Icon(Icons.search, size: 20, color: Color(0xFF94A3B8)),
                border: InputBorder.none,
                contentPadding: const EdgeInsets.symmetric(vertical: 10),
              ),
            ),
          ),
        ),
        const SizedBox(width: 12),
        ElevatedButton(
          key: const Key('btn_insights_search'),
          onPressed: _isSearching ? null : () => _performSearch(_searchController.text),
          style: ElevatedButton.styleFrom(
            backgroundColor: const Color(0xFF1E3A8A),
            foregroundColor: Colors.white,
            padding: const EdgeInsets.symmetric(horizontal: 18, vertical: 12),
            shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(10)),
            elevation: 0,
          ),
          child: _isSearching
              ? const SizedBox(
                  width: 14,
                  height: 14,
                  child: CircularProgressIndicator(strokeWidth: 2, color: Colors.white),
                )
              : const Text('Search', style: TextStyle(fontWeight: FontWeight.w600, fontSize: 13)),
        ),
        const SizedBox(width: 12),
        const AuthAppBarButton(),
      ],
    );
  }

  Widget _buildQuerySummaryStrip() {
    final modeLabel = '${_currentMode[0].toUpperCase()}${_currentMode.substring(1)} Mode';
    final timestamp = DateFormat('MMM dd, yyyy • HH:mm').format(DateTime.now());

    return Container(
      width: double.infinity,
      padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 12),
      decoration: BoxDecoration(
        color: Colors.white,
        borderRadius: BorderRadius.circular(10),
        border: Border.all(color: const Color(0xFFE2E8F0)),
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
              Container(
                padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
                decoration: BoxDecoration(
                  color: const Color(0xFFEFF6FF),
                  borderRadius: BorderRadius.circular(6),
                ),
                child: Text(
                  modeLabel,
                  style: const TextStyle(fontSize: 11, fontWeight: FontWeight.bold, color: Color(0xFF1E3A8A)),
                ),
              ),
              const SizedBox(width: 8),
              Flexible(
                child: Text(
                  'Query: "$_currentQuery"',
                  style: const TextStyle(fontSize: 13.5, fontWeight: FontWeight.w600, color: Color(0xFF0F172A)),
                  overflow: TextOverflow.ellipsis,
                ),
              ),
            ],
          ),
          Row(
            mainAxisSize: MainAxisSize.min,
            children: [
              Container(
                padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
                decoration: BoxDecoration(
                  color: const Color(0xFFF1F5F9),
                  borderRadius: BorderRadius.circular(6),
                ),
                child: Text(
                  '${_papers.length} papers analyzed',
                  style: const TextStyle(fontSize: 11, fontWeight: FontWeight.w600, color: Color(0xFF334155)),
                ),
              ),
              const SizedBox(width: 12),
              Text(
                timestamp,
                style: const TextStyle(fontSize: 11.5, color: Color(0xFF94A3B8)),
              ),
            ],
          ),
        ],
      ),
    );
  }

  Widget _buildRelevantPapersCard() {
    final sortedPapers = _getSortedPapers();

    return Container(
      decoration: BoxDecoration(
        color: Colors.white,
        borderRadius: BorderRadius.circular(12),
        border: Border.all(color: const Color(0xFFE2E8F0)),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Padding(
            padding: const EdgeInsets.all(16.0),
            child: Wrap(
              alignment: WrapAlignment.spaceBetween,
              crossAxisAlignment: WrapCrossAlignment.center,
              spacing: 10,
              runSpacing: 8,
              children: [
                Row(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    const Flexible(
                      child: Text(
                        'Relevant Papers',
                        style: TextStyle(
                          fontSize: 16,
                          fontWeight: FontWeight.bold,
                          color: Color(0xFF0F172A),
                          letterSpacing: -0.2,
                        ),
                        overflow: TextOverflow.ellipsis,
                      ),
                    ),
                    const SizedBox(width: 8),
                    Container(
                      padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 2),
                      decoration: BoxDecoration(
                        color: const Color(0xFFEFF6FF),
                        borderRadius: BorderRadius.circular(12),
                      ),
                      child: Text(
                        '${sortedPapers.length}',
                        style: const TextStyle(fontSize: 11, fontWeight: FontWeight.bold, color: Color(0xFF1E3A8A)),
                      ),
                    ),
                  ],
                ),
                DropdownButtonHideUnderline(
                  child: DropdownButton<String>(
                    value: _selectedSort,
                    isDense: true,
                    style: const TextStyle(fontSize: 12, color: Color(0xFF475569)),
                    items: const [
                      DropdownMenuItem(value: 'default', child: Text('Relevance')),
                      DropdownMenuItem(value: 'year_desc', child: Text('Year (Newest)')),
                      DropdownMenuItem(value: 'year_asc', child: Text('Year (Oldest)')),
                      DropdownMenuItem(value: 'title_asc', child: Text('Title (A-Z)')),
                    ],
                    onChanged: (val) {
                      if (val != null) setState(() => _selectedSort = val);
                    },
                  ),
                ),
              ],
            ),
          ),
          const Divider(height: 1, color: Color(0xFFE2E8F0)),
          ListView.separated(
            shrinkWrap: true,
            physics: const NeverScrollableScrollPhysics(),
            itemCount: sortedPapers.length,
            separatorBuilder: (_, __) => const Divider(height: 1, color: Color(0xFFE2E8F0)),
            itemBuilder: (context, index) {
              final paper = sortedPapers[index];
              return _buildPaperRow(paper, index + 1);
            },
          ),
        ],
      ),
    );
  }

  Widget _buildPaperRow(Paper paper, int displayRank) {
    final isExpanded = _expandedPaperIds.contains(paper.id);
    final cachedPaper = _cachedFullPapers[paper.id] ?? paper;
    final isDetailLoading = _fetchingDetailIds.contains(paper.id);

    return InkWell(
      onTap: () => _togglePaperExpansion(paper),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Padding(
            padding: const EdgeInsets.all(14.0),
            child: Row(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Container(
                  width: 24,
                  height: 24,
                  alignment: Alignment.center,
                  decoration: BoxDecoration(
                    color: const Color(0xFFF1F5F9),
                    borderRadius: BorderRadius.circular(6),
                  ),
                  child: Text(
                    '$displayRank',
                    style: const TextStyle(fontSize: 11, fontWeight: FontWeight.bold, color: Color(0xFF475569)),
                  ),
                ),
                const SizedBox(width: 12),
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        paper.title,
                        style: const TextStyle(
                          fontSize: 13.5,
                          fontWeight: FontWeight.bold,
                          color: Color(0xFF0F172A),
                          height: 1.3,
                        ),
                      ),
                      const SizedBox(height: 4),
                      Row(
                        children: [
                          if (paper.authors != null && paper.authors!.isNotEmpty) ...[
                            Flexible(
                              child: Text(
                                paper.authors!,
                                style: const TextStyle(fontSize: 11.5, color: Color(0xFF64748B)),
                                maxLines: 1,
                                overflow: TextOverflow.ellipsis,
                              ),
                            ),
                            const Text(' • ', style: TextStyle(color: Color(0xFFCBD5E1))),
                          ],
                          if (paper.publicationYear != null) ...[
                            Text(
                              '${paper.publicationYear}',
                              style: const TextStyle(fontSize: 11.5, color: Color(0xFF64748B)),
                            ),
                          ],
                          if (paper.venue != null && paper.venue!.isNotEmpty) ...[
                            const Text(' • ', style: TextStyle(color: Color(0xFFCBD5E1))),
                            Flexible(
                              child: Text(
                                paper.venue!,
                                style: const TextStyle(fontSize: 11.5, color: Color(0xFF64748B)),
                                maxLines: 1,
                                overflow: TextOverflow.ellipsis,
                              ),
                            ),
                          ],
                        ],
                      ),
                      const SizedBox(height: 6),
                      Wrap(
                        spacing: 6,
                        runSpacing: 4,
                        children: [
                          _buildProvenanceBadge(paper.source),
                          if (paper.relevanceScore != null)
                            Container(
                              padding: const EdgeInsets.symmetric(horizontal: 6, vertical: 1.5),
                              decoration: BoxDecoration(
                                color: const Color(0xFFF1F5F9),
                                borderRadius: BorderRadius.circular(4),
                              ),
                              child: Text(
                                'Score: ${paper.relevanceScore!.toStringAsFixed(3)}',
                                style: const TextStyle(fontSize: 10, color: Color(0xFF475569), fontWeight: FontWeight.w500),
                              ),
                            ),
                        ],
                      ),
                    ],
                  ),
                ),
                IconButton(
                  key: Key('expand_paper_${paper.id}'),
                  icon: Icon(
                    isExpanded ? Icons.expand_less : Icons.expand_more,
                    color: const Color(0xFF94A3B8),
                    size: 20,
                  ),
                  onPressed: () => _togglePaperExpansion(paper),
                ),
              ],
            ),
          ),
          if (isExpanded)
            Container(
              width: double.infinity,
              padding: const EdgeInsets.fromLTRB(50, 0, 16, 16),
              color: const Color(0xFFF8FAFC),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  const Divider(height: 1, color: Color(0xFFE2E8F0)),
                  const SizedBox(height: 12),
                  if (isDetailLoading)
                    const Padding(
                      padding: EdgeInsets.symmetric(vertical: 8.0),
                      child: Row(
                        children: [
                          SizedBox(width: 14, height: 14, child: CircularProgressIndicator(strokeWidth: 2)),
                          SizedBox(width: 8),
                          Text('Loading full abstract...', style: TextStyle(fontSize: 11, color: Color(0xFF64748B))),
                        ],
                      ),
                    )
                  else ...[
                    const Text(
                      'Abstract',
                      style: TextStyle(fontSize: 11.5, fontWeight: FontWeight.bold, color: Color(0xFF334155)),
                    ),
                    const SizedBox(height: 4),
                    Text(
                      cachedPaper.abstractText != null && cachedPaper.abstractText!.trim().isNotEmpty
                          ? cachedPaper.abstractText!
                          : 'No abstract available for this paper.',
                      style: const TextStyle(fontSize: 12, color: Color(0xFF475569), height: 1.4),
                    ),
                    const SizedBox(height: 12),
                    Wrap(
                      spacing: 8,
                      runSpacing: 6,
                      children: [
                        if (cachedPaper.doi != null && cachedPaper.doi!.isNotEmpty)
                          ActionChip(
                            avatar: const Icon(Icons.link, size: 13, color: Color(0xFF1E3A8A)),
                            label: Text('DOI: ${cachedPaper.doi}', style: const TextStyle(fontSize: 11)),
                            onPressed: () {
                              final uri = UrlLauncherUtil.resolveDoiUrl(cachedPaper.doi);
                              if (uri != null) UrlLauncherUtil.launchExternalUri(context, uri);
                            },
                          ),
                        if (cachedPaper.url != null && cachedPaper.url!.isNotEmpty)
                          ActionChip(
                            avatar: const Icon(Icons.open_in_new, size: 13, color: Color(0xFF1E3A8A)),
                            label: const Text('External Paper URL', style: TextStyle(fontSize: 11)),
                            onPressed: () {
                              final uri = UrlLauncherUtil.normalizeUrl(cachedPaper.url);
                              if (uri != null) UrlLauncherUtil.launchExternalUri(context, uri);
                            },
                          ),
                        FilledButton.tonalIcon(
                          key: Key('view_details_btn_${cachedPaper.id}'),
                          onPressed: () => _navigateToPaper(cachedPaper.id, paper: cachedPaper),
                          icon: const Icon(Icons.arrow_outward, size: 14),
                          label: const Text('View Full Details', style: TextStyle(fontSize: 12)),
                          style: FilledButton.styleFrom(
                            padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 8),
                            visualDensity: VisualDensity.compact,
                          ),
                        ),
                      ],
                    ),
                  ],
                ],
              ),
            ),
        ],
      ),
    );
  }

  Widget _buildProvenanceBadge(String? source) {
    String label = 'Local Corpus';
    Color bg = const Color(0xFFEFF6FF);
    Color fg = const Color(0xFF1D4ED8);

    if (source == 'openalex') {
      label = 'OpenAlex Live';
      bg = const Color(0xFFFAF5FF);
      fg = const Color(0xFF7E22CE);
    } else if (source == 'both') {
      label = 'Both Sources';
      bg = const Color(0xFFF0FDF4);
      fg = const Color(0xFF15803D);
    }

    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 6, vertical: 1.5),
      decoration: BoxDecoration(
        color: bg,
        borderRadius: BorderRadius.circular(4),
      ),
      child: Text(
        label,
        style: TextStyle(fontSize: 10, fontWeight: FontWeight.w600, color: fg),
      ),
    );
  }

  Widget _buildResearchAnalyticsCard() {
    return Container(
      decoration: BoxDecoration(
        color: Colors.white,
        borderRadius: BorderRadius.circular(12),
        border: Border.all(color: const Color(0xFFE2E8F0)),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          // 5 Analytics Tabs Navigation
          Container(
            padding: const EdgeInsets.fromLTRB(12, 10, 12, 0),
            decoration: const BoxDecoration(
              border: Border(bottom: BorderSide(color: Color(0xFFE2E8F0))),
            ),
            child: SingleChildScrollView(
              scrollDirection: Axis.horizontal,
              child: Row(
                children: [
                  _buildAnalyticsTabItem(0, 'Trends', Icons.trending_up, key: const Key('tab_trends')),
                  _buildAnalyticsTabItem(1, 'Methods', Icons.account_tree_outlined, key: const Key('tab_methods')),
                  _buildAnalyticsTabItem(2, 'Technologies', Icons.memory_outlined, key: const Key('tab_technologies')),
                  _buildAnalyticsTabItem(3, 'Limitations', Icons.warning_amber_rounded, key: const Key('tab_limitations')),
                  _buildAnalyticsTabItem(4, 'Others', Icons.pie_chart_outline, key: const Key('tab_others')),
                ],
              ),
            ),
          ),
          Padding(
            padding: const EdgeInsets.all(20.0),
            child: _buildSelectedTabContent(),
          ),
        ],
      ),
    );
  }

  Widget _buildAnalyticsTabItem(int index, String title, IconData icon, {Key? key}) {
    final isSelected = _selectedAnalyticsTab == index;
    return Padding(
      padding: const EdgeInsets.symmetric(horizontal: 2.0),
      child: InkWell(
        key: key,
        onTap: () => setState(() => _selectedAnalyticsTab = index),
        borderRadius: BorderRadius.circular(8),
        child: Container(
          padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 7),
          decoration: BoxDecoration(
            color: isSelected ? const Color(0xFFEFF6FF) : Colors.transparent,
            borderRadius: BorderRadius.circular(8),
            border: isSelected ? Border.all(color: const Color(0xFFBFDBFE)) : null,
          ),
          child: Row(
            mainAxisSize: MainAxisSize.min,
            children: [
              Icon(
                icon,
                size: 15,
                color: isSelected ? const Color(0xFF1E3A8A) : const Color(0xFF64748B),
              ),
              const SizedBox(width: 6),
              Text(
                title,
                style: TextStyle(
                  fontSize: 12.5,
                  fontWeight: isSelected ? FontWeight.bold : FontWeight.w500,
                  color: isSelected ? const Color(0xFF1E3A8A) : const Color(0xFF475569),
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }

  Widget _buildSelectedTabContent() {
    switch (_selectedAnalyticsTab) {
      case 0:
        return _buildTrendsTab();
      case 1:
        return _buildMethodsTab();
      case 2:
        return _buildTechnologiesTab();
      case 3:
        return _buildLimitationsTab();
      case 4:
      default:
        return _buildOthersTab();
    }
  }

  Widget _buildTrendsTab() {
    final overview = _insights.corpusOverview;
    final years = overview.yearDistribution;

    if (years.isEmpty) {
      return _buildEmptySection(
        icon: Icons.show_chart,
        title: 'No publication trend data available',
        message: 'No publication year metadata exists for the retrieved papers.',
      );
    }

    int minYear = years.first.year;
    int maxYear = years.first.year;
    YearDistributionItem peak = years.first;
    for (final item in years) {
      if (item.year < minYear) minYear = item.year;
      if (item.year > maxYear) maxYear = item.year;
      if (item.count > peak.count) peak = item;
    }
    final maxCount = peak.count > 0 ? peak.count : 1;

    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        const Text(
          'Publication Volume by Year',
          style: TextStyle(fontSize: 15, fontWeight: FontWeight.bold, color: Color(0xFF0F172A)),
        ),
        const SizedBox(height: 4),
        const Text(
          'Volume distribution computed strictly from retrieved search results.',
          style: TextStyle(fontSize: 12, color: Color(0xFF64748B)),
        ),
        const SizedBox(height: 16),
        Container(
          padding: const EdgeInsets.all(16),
          decoration: BoxDecoration(
            color: const Color(0xFFF8FAFC),
            borderRadius: BorderRadius.circular(10),
            border: Border.all(color: const Color(0xFFE2E8F0)),
          ),
          child: Column(
            children: years.map((item) {
              final ratio = (item.count / maxCount).clamp(0.04, 1.0);
              return Padding(
                padding: const EdgeInsets.symmetric(vertical: 5.0),
                child: Row(
                  children: [
                    SizedBox(
                      width: 44,
                      child: Text(
                        '${item.year}',
                        style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 12, color: Color(0xFF334155)),
                      ),
                    ),
                    Expanded(
                      child: ClipRRect(
                        borderRadius: BorderRadius.circular(4),
                        child: LinearProgressIndicator(
                          value: ratio,
                          minHeight: 18,
                          backgroundColor: const Color(0xFFE2E8F0),
                          valueColor: const AlwaysStoppedAnimation<Color>(Color(0xFF1E3A8A)),
                        ),
                      ),
                    ),
                    const SizedBox(width: 12),
                    SizedBox(
                      child: Text(
                        '${item.count} papers',
                        textAlign: TextAlign.right,
                        style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 12, color: Color(0xFF1E3A8A)),
                      ),
                    ),
                  ],
                ),
              );
            }).toList(),
          ),
        ),
        const SizedBox(height: 14),
        Container(
          padding: const EdgeInsets.all(12),
          decoration: BoxDecoration(
            color: const Color(0xFFEFF6FF),
            borderRadius: BorderRadius.circular(8),
            border: Border.all(color: const Color(0xFFBFDBFE)),
          ),
          child: Row(
            children: [
              const Icon(Icons.insights, size: 18, color: Color(0xFF1E3A8A)),
              const SizedBox(width: 10),
              Expanded(
                child: Text(
                  'Corpus spans publications from $minYear to $maxYear, with peak concentration in ${peak.year} (${peak.count} papers).',
                  style: const TextStyle(fontSize: 12, color: Color(0xFF1E3A8A), fontWeight: FontWeight.w500),
                ),
              ),
            ],
          ),
        ),
      ],
    );
  }

  Widget _buildMethodsTab() {
    final allTechs = _insights.technologiesAndMethods;
    final methods = allTechs.where((t) {
      final cat = t.category.toLowerCase();
      return cat.contains('method') ||
          cat.contains('paradigm') ||
          cat.contains('architecture') ||
          cat.contains('training') ||
          cat.contains('learning');
    }).toList();

    if (methods.isEmpty) {
      return _buildEmptySection(
        icon: Icons.account_tree_outlined,
        title: 'No candidate methods identified',
        message: 'No candidate methodological mentions were extracted from the retrieved papers.',
      );
    }

    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        const Text(
          'Candidate Research Methods & Paradigms',
          style: TextStyle(fontSize: 15, fontWeight: FontWeight.bold, color: Color(0xFF0F172A)),
        ),
        const SizedBox(height: 4),
        const Text(
          'Methods and learning paradigms extracted directly from retrieved paper abstracts.',
          style: TextStyle(fontSize: 12, color: Color(0xFF64748B)),
        ),
        const SizedBox(height: 14),
        ListView.separated(
          shrinkWrap: true,
          physics: const NeverScrollableScrollPhysics(),
          itemCount: methods.length,
          separatorBuilder: (_, __) => const SizedBox(height: 12),
          itemBuilder: (context, index) {
            final method = methods[index];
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
                          color: const Color(0xFFEFF6FF),
                          borderRadius: BorderRadius.circular(6),
                        ),
                        child: Text(
                          '${method.paperCount} papers (${method.percentageOfCorpus}%)',
                          style: const TextStyle(fontSize: 11, fontWeight: FontWeight.bold, color: Color(0xFF1E3A8A)),
                        ),
                      ),
                    ],
                  ),
                  const SizedBox(height: 4),
                  Text(
                    method.category,
                    style: const TextStyle(fontSize: 11.5, color: Color(0xFF0D9488), fontWeight: FontWeight.w600),
                  ),
                  const SizedBox(height: 8),
                  if (method.contextSample.isNotEmpty)
                    Text(
                      '"${method.contextSample}"',
                      style: const TextStyle(fontStyle: FontStyle.italic, fontSize: 11.5, color: Color(0xFF475569)),
                    ),
                  if (method.samplePapers.isNotEmpty) ...[
                    const SizedBox(height: 8),
                    Wrap(
                      spacing: 6,
                      runSpacing: 4,
                      children: method.samplePapers.map((sp) {
                        return ActionChip(
                          avatar: const Icon(Icons.article_outlined, size: 13),
                          label: Text(
                            sp.title.length > 30 ? '${sp.title.substring(0, 28)}...' : sp.title,
                            style: const TextStyle(fontSize: 10.5),
                          ),
                          onPressed: () => _navigateToPaper(sp.paperId),
                        );
                      }).toList(),
                    ),
                  ],
                ],
              ),
            );
          },
        ),
      ],
    );
  }

  Widget _buildTechnologiesTab() {
    final techs = _insights.technologiesAndMethods;

    if (techs.isEmpty) {
      return _buildEmptySection(
        icon: Icons.memory_outlined,
        title: 'No technologies detected',
        message: 'No technology or model mentions identified in the retrieved papers.',
      );
    }

    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        const Text(
          'Frequently Mentioned Technologies',
          style: TextStyle(fontSize: 15, fontWeight: FontWeight.bold, color: Color(0xFF0F172A)),
        ),
        const SizedBox(height: 4),
        const Text(
          'Mention counts reflect occurrences across retrieved abstracts and do not denote benchmark superiority.',
          style: TextStyle(fontSize: 12, color: Color(0xFF64748B)),
        ),
        const SizedBox(height: 14),
        ListView.separated(
          shrinkWrap: true,
          physics: const NeverScrollableScrollPhysics(),
          itemCount: techs.length,
          separatorBuilder: (_, __) => const SizedBox(height: 12),
          itemBuilder: (context, index) {
            final tech = techs[index];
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
                          color: const Color(0xFFF1F5F9),
                          borderRadius: BorderRadius.circular(6),
                          border: Border.all(color: const Color(0xFFCBD5E1)),
                        ),
                        child: Text(
                          '${tech.paperCount} papers (${tech.percentageOfCorpus}%)',
                          style: const TextStyle(fontSize: 11, fontWeight: FontWeight.w600, color: Color(0xFF334155)),
                        ),
                      ),
                    ],
                  ),
                  const SizedBox(height: 8),
                  if (tech.contextSample.isNotEmpty)
                    Text(
                      '"${tech.contextSample}"',
                      style: const TextStyle(fontStyle: FontStyle.italic, fontSize: 11.5, color: Color(0xFF475569)),
                    ),
                  if (tech.samplePapers.isNotEmpty) ...[
                    const SizedBox(height: 8),
                    Wrap(
                      spacing: 6,
                      runSpacing: 4,
                      children: tech.samplePapers.map((sp) {
                        return ActionChip(
                          avatar: const Icon(Icons.description_outlined, size: 13),
                          label: Text(
                            sp.title.length > 30 ? '${sp.title.substring(0, 28)}...' : sp.title,
                            style: const TextStyle(fontSize: 10.5),
                          ),
                          onPressed: () => _navigateToPaper(sp.paperId),
                        );
                      }).toList(),
                    ),
                  ],
                ],
              ),
            );
          },
        ),
      ],
    );
  }

  Widget _buildLimitationsTab() {
    final lims = _insights.researchLimitations;

    if (lims.isEmpty) {
      return _buildEmptySection(
        icon: Icons.warning_amber_rounded,
        title: 'No documented limitations',
        message: 'No author-stated limitations detected in the retrieved paper set.',
      );
    }

    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        const Text(
          'Documented Research Limitations',
          style: TextStyle(fontSize: 15, fontWeight: FontWeight.bold, color: Color(0xFF0F172A)),
        ),
        const SizedBox(height: 4),
        const Text(
          'Author-acknowledged constraints and boundary conditions extracted from retrieved abstracts.',
          style: TextStyle(fontSize: 12, color: Color(0xFF64748B)),
        ),
        const SizedBox(height: 14),
        ListView.separated(
          shrinkWrap: true,
          physics: const NeverScrollableScrollPhysics(),
          itemCount: lims.length,
          separatorBuilder: (_, __) => const SizedBox(height: 12),
          itemBuilder: (context, index) {
            final lim = lims[index];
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
                  Row(
                    mainAxisAlignment: MainAxisAlignment.spaceBetween,
                    children: [
                      Expanded(
                        child: Text(
                          lim.limitationType,
                          style: const TextStyle(fontSize: 13, fontWeight: FontWeight.bold, color: Color(0xFF92400E)),
                          overflow: TextOverflow.ellipsis,
                        ),
                      ),
                      const SizedBox(width: 8),
                      Container(
                        padding: const EdgeInsets.symmetric(horizontal: 7, vertical: 2),
                        decoration: BoxDecoration(
                          color: const Color(0xFFFEF3C7),
                          borderRadius: BorderRadius.circular(6),
                        ),
                        child: Text(
                          lim.attributionType,
                          style: const TextStyle(fontSize: 10, fontWeight: FontWeight.bold, color: Color(0xFF92400E)),
                        ),
                      ),
                    ],
                  ),
                  const SizedBox(height: 6),
                  Text(
                    lim.summary,
                    style: const TextStyle(fontSize: 12.5, fontWeight: FontWeight.w500, color: Color(0xFF1E293B)),
                  ),
                  const SizedBox(height: 8),
                  if (lim.abstractExcerpt.isNotEmpty)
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
                  const SizedBox(height: 10),
                  ActionChip(
                    avatar: const Icon(Icons.menu_book, size: 13),
                    label: Text(
                      'Paper: ${lim.paperTitle.length > 35 ? '${lim.paperTitle.substring(0, 32)}...' : lim.paperTitle}',
                      style: const TextStyle(fontSize: 11),
                    ),
                    onPressed: () => _navigateToPaper(lim.paperId),
                  ),
                ],
              ),
            );
          },
        ),
      ],
    );
  }

  Widget _buildOthersTab() {
    final overview = _insights.corpusOverview;
    final venues = overview.topVenues;
    final gaps = _insights.researchGaps;

    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        const Text(
          'Publication Venues & Distribution',
          style: TextStyle(fontSize: 15, fontWeight: FontWeight.bold, color: Color(0xFF0F172A)),
        ),
        const SizedBox(height: 4),
        Text(
          'Distinct venues represented: ${overview.totalVenuesRepresented}',
          style: const TextStyle(fontSize: 12, color: Color(0xFF64748B)),
        ),
        const SizedBox(height: 12),
        if (venues.isEmpty)
          const Text('No venue distribution available.', style: TextStyle(fontSize: 12, color: Color(0xFF94A3B8)))
        else
          Container(
            decoration: BoxDecoration(
              color: const Color(0xFFF8FAFC),
              borderRadius: BorderRadius.circular(8),
              border: Border.all(color: const Color(0xFFE2E8F0)),
            ),
            child: ListView.separated(
              shrinkWrap: true,
              physics: const NeverScrollableScrollPhysics(),
              itemCount: venues.length,
              separatorBuilder: (_, __) => const Divider(height: 1, color: Color(0xFFE2E8F0)),
              itemBuilder: (context, index) {
                final v = venues[index];
                return ListTile(
                  dense: true,
                  leading: const Icon(Icons.school_outlined, size: 16, color: Color(0xFF1E3A8A)),
                  title: Text(v.venueName, style: const TextStyle(fontSize: 12.5, fontWeight: FontWeight.w500)),
                  trailing: Text(
                    '${v.paperCount} paper${v.paperCount > 1 ? 's' : ''}',
                    style: const TextStyle(fontSize: 11, fontWeight: FontWeight.w600, color: Color(0xFF64748B)),
                  ),
                );
              },
            ),
          ),
        const SizedBox(height: 20),
        const Text(
          'Synthesized Candidate Research Gaps',
          style: TextStyle(fontSize: 15, fontWeight: FontWeight.bold, color: Color(0xFF0F172A)),
        ),
        const SizedBox(height: 4),
        const Text(
          'Open questions synthesized from author statements in retrieved abstracts.',
          style: TextStyle(fontSize: 12, color: Color(0xFF64748B)),
        ),
        const SizedBox(height: 12),
        if (gaps.isEmpty)
          const Text('No candidate research gaps identified in retrieved set.', style: TextStyle(fontSize: 12, color: Color(0xFF94A3B8)))
        else
          ListView.separated(
            shrinkWrap: true,
            physics: const NeverScrollableScrollPhysics(),
            itemCount: gaps.length,
            separatorBuilder: (_, __) => const SizedBox(height: 10),
            itemBuilder: (context, index) {
              final gap = gaps[index];
              return Container(
                padding: const EdgeInsets.all(12),
                decoration: BoxDecoration(
                  color: const Color(0xFFF8FAFC),
                  borderRadius: BorderRadius.circular(8),
                  border: Border.all(color: const Color(0xFFE2E8F0)),
                ),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Row(
                      mainAxisAlignment: MainAxisAlignment.spaceBetween,
                      children: [
                        Expanded(
                          child: Text(
                            gap.title,
                            style: const TextStyle(fontSize: 13, fontWeight: FontWeight.bold, color: Color(0xFF0F172A)),
                          ),
                        ),
                        Container(
                          padding: const EdgeInsets.symmetric(horizontal: 6, vertical: 2),
                          decoration: BoxDecoration(
                            color: const Color(0xFFEFF6FF),
                            borderRadius: BorderRadius.circular(6),
                          ),
                          child: Text(
                            gap.confidenceLevel,
                            style: const TextStyle(fontSize: 10.5, fontWeight: FontWeight.bold, color: Color(0xFF1E3A8A)),
                          ),
                        ),
                      ],
                    ),
                    const SizedBox(height: 4),
                    Text(gap.description, style: const TextStyle(fontSize: 11.5, color: Color(0xFF475569))),
                  ],
                ),
              );
            },
          ),
      ],
    );
  }

  Widget _buildEmptySection({
    required IconData icon,
    required String title,
    required String message,
  }) {
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 36, horizontal: 16),
      child: Center(
        child: Column(
          children: [
            Icon(icon, size: 36, color: const Color(0xFF94A3B8)),
            const SizedBox(height: 10),
            Text(title, style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 14, color: Color(0xFF334155))),
            const SizedBox(height: 4),
            Text(message, textAlign: TextAlign.center, style: const TextStyle(fontSize: 12, color: Color(0xFF64748B))),
          ],
        ),
      ),
    );
  }

  Widget _buildEmptyResultsState() {
    return Center(
      child: Padding(
        padding: const EdgeInsets.all(32.0),
        child: Column(
          mainAxisAlignment: MainAxisAlignment.center,
          children: [
            const Icon(Icons.search_off_rounded, size: 56, color: Color(0xFF94A3B8)),
            const SizedBox(height: 16),
            const Text(
              'No retrieved papers available for analysis',
              style: TextStyle(fontSize: 18, fontWeight: FontWeight.bold, color: Color(0xFF0F172A)),
            ),
            const SizedBox(height: 8),
            Text(
              'The query "$_currentQuery" in $_currentMode mode returned 0 papers.\nTry adjusting your search query or switching retrieval modes.',
              textAlign: TextAlign.center,
              style: const TextStyle(fontSize: 13, color: Color(0xFF64748B), height: 1.4),
            ),
            const SizedBox(height: 24),
            ElevatedButton.icon(
              onPressed: () => _navigateToSearch(initialQuery: _currentQuery),
              icon: const Icon(Icons.arrow_back),
              label: const Text('Back to Search'),
              style: ElevatedButton.styleFrom(
                backgroundColor: const Color(0xFF1E3A8A),
                foregroundColor: Colors.white,
                padding: const EdgeInsets.symmetric(horizontal: 20, vertical: 12),
                shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(10)),
              ),
            ),
          ],
        ),
      ),
    );
  }

  Widget _buildErrorState(String error) {
    return Center(
      child: Padding(
        padding: const EdgeInsets.all(24.0),
        child: Card(
          elevation: 0,
          shape: RoundedRectangleBorder(
            borderRadius: BorderRadius.circular(12),
            side: const BorderSide(color: Color(0xFFFECACA)),
          ),
          color: const Color(0xFFFEF2F2),
          child: Padding(
            padding: const EdgeInsets.all(24.0),
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                const Icon(Icons.error_outline, size: 40, color: Color(0xFFDC2626)),
                const SizedBox(height: 12),
                const Text(
                  'Failed to Load Research Insights',
                  style: TextStyle(fontWeight: FontWeight.bold, fontSize: 16, color: Color(0xFFDC2626)),
                ),
                const SizedBox(height: 8),
                Text(
                  error,
                  textAlign: TextAlign.center,
                  style: const TextStyle(color: Color(0xFF475569), fontSize: 13),
                ),
                const SizedBox(height: 16),
                FilledButton.icon(
                  onPressed: widget.onRetry ?? () => setState(() {}),
                  icon: const Icon(Icons.refresh),
                  label: const Text('Try Again'),
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}
