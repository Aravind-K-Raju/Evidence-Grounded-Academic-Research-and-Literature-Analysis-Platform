import 'package:flutter/material.dart';
import 'package:intl/intl.dart';
import '../models/dashboard_data.dart';
import '../models/paper.dart';
import '../services/api_service.dart';
import 'profile_view.dart';
import 'research_insights_view.dart';
import 'search_view.dart';
import 'widgets/auth_app_bar_button.dart';

class DashboardView extends StatefulWidget {
  final String? initialQuery;
  final List<Paper>? initialPapers;
  final DashboardData? initialDashboardData;
  final ApiService? apiService;

  const DashboardView({
    super.key,
    this.initialQuery,
    this.initialPapers,
    this.initialDashboardData,
    this.apiService,
  });

  @override
  State<DashboardView> createState() => _DashboardViewState();
}

class _DashboardViewState extends State<DashboardView> {
  late final ApiService _apiService;
  late Future<DashboardData> _dashboardFuture;
  late TextEditingController _searchController;

  // Sidebar navigation selection: 0=Home (default), 1=Search, 2=Saved, 3=Profile
  int _selectedNavIndex = 0;
  // Desktop sidebar collapse state
  bool _isSidebarCollapsed = false;

  @override
  void initState() {
    super.initState();
    _apiService = widget.apiService ?? ApiService();
    _searchController = TextEditingController(text: widget.initialQuery ?? '');
    _loadDashboard();
  }

  @override
  void dispose() {
    _searchController.dispose();
    super.dispose();
  }

  void _loadDashboard({bool forceRefresh = false}) {
    setState(() {
      if (widget.initialDashboardData != null) {
        _dashboardFuture = Future.value(widget.initialDashboardData!);
      } else {
        _dashboardFuture = _apiService.fetchDashboardData();
      }
    });
  }

  void _navigateToSearch({
    String? initialQuery,
    String? initialMode,
    int? initialTopK,
    String? initialInputType,
  }) {
    Navigator.of(context).push(
      MaterialPageRoute(
        builder: (context) => SearchView(
          initialQuery: initialQuery,
          initialMode: initialMode,
          initialTopK: initialTopK,
          initialInputType: initialInputType,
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

  Future<void> _performSearch(String query) async {
    final trimmed = query.trim();
    if (trimmed.isEmpty) return;

    try {
      final response = await _apiService.searchPapers(
        trimmed,
        mode: 'lexical',
        topK: 10,
      );
      if (!mounted) return;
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
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text('Search failed: $e')),
      );
    }
  }

  @override
  Widget build(BuildContext context) {
    // If instantiated with papers or query-specific analytics fixtures, delegate to ResearchInsightsView
    if (widget.initialPapers != null && widget.initialPapers!.isNotEmpty) {
      return ResearchInsightsView(
        query: widget.initialQuery ?? 'Retrieved Query',
        papers: widget.initialPapers!,
        initialInsights: widget.initialDashboardData?.insights,
        apiService: _apiService,
      );
    }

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
                child: FutureBuilder<DashboardData>(
                  future: _dashboardFuture,
                  builder: (context, snapshot) {
                    if (snapshot.connectionState == ConnectionState.waiting) {
                      return const Center(
                        child: Column(
                          mainAxisAlignment: MainAxisAlignment.center,
                          children: [
                            CircularProgressIndicator(),
                            SizedBox(height: 16),
                            Text(
                              'Loading recent search history...',
                              style: TextStyle(color: Color(0xFF64748B), fontSize: 14),
                            ),
                          ],
                        ),
                      );
                    }

                    if (snapshot.hasError) {
                      return _buildErrorState(snapshot.error.toString());
                    }

                    final data = snapshot.data!;
                    return _buildHomeContent(data, isDesktop);
                  },
                ),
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
        'Research Paper Explorer',
        style: TextStyle(fontSize: 18, fontWeight: FontWeight.bold, color: Color(0xFF0F172A)),
      ),
      actions: [
        IconButton(
          icon: const Icon(Icons.refresh),
          tooltip: 'Refresh',
          onPressed: () => _loadDashboard(forceRefresh: true),
        ),
        const AuthAppBarButton(),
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
    final isSelected = _selectedNavIndex == index;
    final fgColor = isSelected
        ? const Color(0xFF1E3A8A)
        : (isMuted ? const Color(0xFF94A3B8) : const Color(0xFF334155));

    return Padding(
      padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 3),
      child: InkWell(
        onTap: () {
          Navigator.of(context).pop();
          if (index == 1) {
            _navigateToSearch();
          } else if (index == 2) {
            showDialog(
              context: context,
              builder: (ctx) => AlertDialog(
                title: const Text('Saved Papers • Planned for Phase 2'),
                content: const Text(
                  'The ability to bookmark, save, and organize retrieved research papers into custom collections is scheduled for an upcoming release.\n\nStay tuned for Phase 2 updates!',
                ),
                actions: [
                  FilledButton(
                    onPressed: () => Navigator.of(ctx).pop(),
                    child: const Text('Got It'),
                  ),
                ],
              ),
            );
          } else if (index == 3) {
            _navigateToProfile();
          } else {
            setState(() => _selectedNavIndex = index);
          }
        },
        borderRadius: BorderRadius.circular(8),
        child: Container(
          padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 10),
          decoration: BoxDecoration(
            color: isSelected ? const Color(0xFFEFF6FF) : Colors.transparent,
            borderRadius: BorderRadius.circular(8),
            border: isSelected ? Border.all(color: const Color(0xFFBFDBFE)) : null,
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
                    fontWeight: isSelected ? FontWeight.w600 : (isMuted ? FontWeight.normal : FontWeight.w500),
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
                          message: 'Phase 1 Academic Corpus',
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
                                'Phase 1 Academic Corpus',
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
    final isSelected = _selectedNavIndex == index;
    final fgColor = isSelected
        ? const Color(0xFF1E3A8A)
        : (isMuted ? const Color(0xFF94A3B8) : const Color(0xFF334155));

    void onNavTap() {
      if (index == 1) {
        _navigateToSearch();
      } else if (index == 2) {
        showDialog(
          context: context,
          builder: (ctx) => AlertDialog(
            title: const Text('Saved Papers • Planned for Phase 2'),
            content: const Text(
              'The ability to bookmark, save, and organize retrieved research papers into custom collections is scheduled for an upcoming release.\n\nStay tuned for Phase 2 updates!',
            ),
            actions: [
              FilledButton(
                onPressed: () => Navigator.of(ctx).pop(),
                child: const Text('Got It'),
              ),
            ],
          ),
        );
      } else if (index == 3) {
        _navigateToProfile();
      } else {
        setState(() => _selectedNavIndex = index);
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
                  color: isSelected ? const Color(0xFFEFF6FF) : Colors.transparent,
                  borderRadius: BorderRadius.circular(8),
                  border: isSelected ? Border.all(color: const Color(0xFFBFDBFE)) : null,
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
              color: isSelected ? const Color(0xFFEFF6FF) : Colors.transparent,
              borderRadius: BorderRadius.circular(8),
              border: isSelected ? Border.all(color: const Color(0xFFBFDBFE)) : null,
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
                      fontWeight: isSelected ? FontWeight.w600 : (isMuted ? FontWeight.normal : FontWeight.w500),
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

  Widget _buildHomeContent(DashboardData data, bool isDesktop) {
    return SingleChildScrollView(
      padding: EdgeInsets.symmetric(
        horizontal: isDesktop ? 36.0 : 20.0,
        vertical: 24.0,
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          if (isDesktop) _buildTopHeaderRow(),
          if (isDesktop) const SizedBox(height: 24),

          // Welcome Hero Card
          Container(
            width: double.infinity,
            padding: const EdgeInsets.all(28),
            decoration: BoxDecoration(
              gradient: const LinearGradient(
                colors: [Color(0xFF1E3A8A), Color(0xFF1E40AF)],
                begin: Alignment.topLeft,
                end: Alignment.bottomRight,
              ),
              borderRadius: BorderRadius.circular(16),
            ),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                const Text(
                  'Welcome to Research Paper Explorer',
                  style: TextStyle(
                    color: Colors.white,
                    fontSize: 22,
                    fontWeight: FontWeight.bold,
                    letterSpacing: -0.3,
                  ),
                ),
                const SizedBox(height: 8),
                const Text(
                  'Search literature across local corpora and live OpenAlex federated retrieval. Retrieve ranked evidence, analyze abstracts, and explore query-specific research analytics.',
                  style: TextStyle(
                    color: Color(0xFFE2E8F0),
                    fontSize: 13.5,
                    height: 1.4,
                  ),
                ),
                const SizedBox(height: 20),
                ElevatedButton.icon(
                  onPressed: () => _navigateToSearch(),
                  icon: const Icon(Icons.search, size: 18),
                  label: const Text('Search Papers Now'),
                  style: ElevatedButton.styleFrom(
                    backgroundColor: Colors.white,
                    foregroundColor: const Color(0xFF1E3A8A),
                    padding: const EdgeInsets.symmetric(horizontal: 20, vertical: 12),
                    shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(10)),
                    elevation: 0,
                    textStyle: const TextStyle(fontWeight: FontWeight.bold, fontSize: 13),
                  ),
                ),
              ],
            ),
          ),
          const SizedBox(height: 28),

          // User Activity Metric
          if (isDesktop)
            Row(
              children: [
                Expanded(
                  child: _buildMetricCard(
                    title: 'Total Searches Conducted',
                    value: '${data.totalSearches}',
                    icon: Icons.history,
                    color: const Color(0xFF0D9488),
                  ),
                ),
                const SizedBox(width: 16),
                Expanded(
                  child: _buildMetricCard(
                    title: 'Recent Queries Saved',
                    value: '${data.recentSearches.length}',
                    icon: Icons.manage_search,
                    color: const Color(0xFF2563EB),
                  ),
                ),
              ],
            )
          else
            Column(
              children: [
                _buildMetricCard(
                  title: 'Total Searches Conducted',
                  value: '${data.totalSearches}',
                  icon: Icons.history,
                  color: const Color(0xFF0D9488),
                ),
                const SizedBox(height: 12),
                _buildMetricCard(
                  title: 'Recent Queries Saved',
                  value: '${data.recentSearches.length}',
                  icon: Icons.manage_search,
                  color: const Color(0xFF2563EB),
                ),
              ],
            ),
          const SizedBox(height: 32),

          // Recent Searches Section
          Row(
            mainAxisAlignment: MainAxisAlignment.spaceBetween,
            children: [
              const Text(
                'Recent Searches',
                style: TextStyle(
                  fontSize: 17,
                  fontWeight: FontWeight.bold,
                  color: Color(0xFF0F172A),
                  letterSpacing: -0.2,
                ),
              ),
              if (data.recentSearches.isNotEmpty)
                Text(
                  '${data.recentSearches.length} recorded',
                  style: const TextStyle(fontSize: 12, color: Color(0xFF64748B)),
                ),
            ],
          ),
          const SizedBox(height: 12),

          if (data.recentSearches.isEmpty)
            Container(
              width: double.infinity,
              padding: const EdgeInsets.symmetric(vertical: 40, horizontal: 20),
              decoration: BoxDecoration(
                color: Colors.white,
                borderRadius: BorderRadius.circular(12),
                border: Border.all(color: const Color(0xFFE2E8F0)),
              ),
              child: Column(
                children: [
                  const Icon(Icons.search_off_rounded, size: 44, color: Color(0xFF94A3B8)),
                  const SizedBox(height: 12),
                  const Text(
                    'No searches conducted yet',
                    style: TextStyle(fontWeight: FontWeight.w600, fontSize: 14, color: Color(0xFF475569)),
                  ),
                  const SizedBox(height: 4),
                  const Text(
                    'Your recent research queries will appear here for one-click re-execution.',
                    style: TextStyle(fontSize: 12, color: Color(0xFF64748B)),
                  ),
                  const SizedBox(height: 16),
                  TextButton.icon(
                    onPressed: () => _navigateToSearch(),
                    icon: const Icon(Icons.search, size: 16),
                    label: const Text('Start your first search'),
                  ),
                ],
              ),
            )
          else
            ListView.separated(
              shrinkWrap: true,
              physics: const NeverScrollableScrollPhysics(),
              itemCount: data.recentSearches.length,
              separatorBuilder: (_, __) => const SizedBox(height: 10),
              itemBuilder: (context, index) {
                final item = data.recentSearches[index];
                final formattedDate = DateFormat('MMM dd, yyyy • HH:mm').format(item.searchedAt.toLocal());

                return Container(
                  decoration: BoxDecoration(
                    color: Colors.white,
                    borderRadius: BorderRadius.circular(12),
                    border: Border.all(color: const Color(0xFFE2E8F0)),
                  ),
                  child: ListTile(
                    contentPadding: const EdgeInsets.symmetric(horizontal: 16, vertical: 4),
                    leading: Container(
                      width: 36,
                      height: 36,
                      decoration: BoxDecoration(
                        color: const Color(0xFFEFF6FF),
                        borderRadius: BorderRadius.circular(8),
                      ),
                      child: const Icon(Icons.history, color: Color(0xFF1E3A8A), size: 20),
                    ),
                    title: Text(
                      item.query,
                      style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 14, color: Color(0xFF0F172A)),
                    ),
                    subtitle: Padding(
                      padding: const EdgeInsets.only(top: 4.0),
                      child: Wrap(
                        crossAxisAlignment: WrapCrossAlignment.center,
                        spacing: 8,
                        runSpacing: 4,
                        children: [
                          Container(
                            padding: const EdgeInsets.symmetric(horizontal: 6, vertical: 2),
                            decoration: BoxDecoration(
                              color: const Color(0xFFEFF6FF),
                              borderRadius: BorderRadius.circular(4),
                              border: Border.all(color: const Color(0xFFBFDBFE)),
                            ),
                            child: Text(
                              '${item.mode.toUpperCase()} • Top-${item.topK}',
                              style: const TextStyle(
                                fontSize: 10,
                                fontWeight: FontWeight.w600,
                                color: Color(0xFF1E3A8A),
                              ),
                            ),
                          ),
                          Text(
                            formattedDate,
                            style: const TextStyle(fontSize: 12, color: Color(0xFF64748B)),
                          ),
                        ],
                      ),
                    ),
                    trailing: IconButton(
                      icon: const Icon(Icons.arrow_forward_ios, size: 14, color: Color(0xFF94A3B8)),
                      tooltip: 'Search again',
                      onPressed: () => _navigateToSearch(
                        initialQuery: item.query,
                        initialMode: item.mode,
                        initialTopK: item.topK,
                        initialInputType: item.inputType,
                      ),
                    ),
                    onTap: () => _navigateToSearch(
                      initialQuery: item.query,
                      initialMode: item.mode,
                      initialTopK: item.topK,
                      initialInputType: item.inputType,
                    ),
                  ),
                );
              },
            ),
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
          onPressed: () => _performSearch(_searchController.text),
          style: ElevatedButton.styleFrom(
            backgroundColor: const Color(0xFF1E3A8A),
            foregroundColor: Colors.white,
            padding: const EdgeInsets.symmetric(horizontal: 18, vertical: 12),
            shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(10)),
            elevation: 0,
          ),
          child: const Text('Search', style: TextStyle(fontWeight: FontWeight.w600, fontSize: 13)),
        ),
        const SizedBox(width: 12),
        IconButton(
          icon: const Icon(Icons.refresh, color: Color(0xFF64748B), size: 20),
          tooltip: 'Refresh',
          onPressed: () => _loadDashboard(forceRefresh: true),
        ),
        const SizedBox(width: 12),
        const AuthAppBarButton(),
      ],
    );
  }

  Widget _buildMetricCard({
    required String title,
    required String value,
    required IconData icon,
    required Color color,
  }) {
    return Container(
      padding: const EdgeInsets.all(18),
      decoration: BoxDecoration(
        color: Colors.white,
        borderRadius: BorderRadius.circular(14),
        border: Border.all(color: const Color(0xFFE2E8F0)),
      ),
      child: Row(
        children: [
          Container(
            padding: const EdgeInsets.all(10),
            decoration: BoxDecoration(
              color: color.withAlpha(25),
              borderRadius: BorderRadius.circular(10),
            ),
            child: Icon(icon, color: color, size: 22),
          ),
          const SizedBox(width: 14),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  value,
                  style: const TextStyle(
                    fontSize: 20,
                    fontWeight: FontWeight.bold,
                    color: Color(0xFF0F172A),
                  ),
                ),
                const SizedBox(height: 2),
                Text(
                  title,
                  style: const TextStyle(
                    fontSize: 12,
                    color: Color(0xFF64748B),
                    fontWeight: FontWeight.w500,
                  ),
                  overflow: TextOverflow.ellipsis,
                ),
              ],
            ),
          ),
        ],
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
                  'Failed to Load Search History',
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
                  onPressed: () => _loadDashboard(forceRefresh: true),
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
