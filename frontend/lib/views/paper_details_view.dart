import 'package:flutter/material.dart';
import '../models/paper.dart';
import '../services/api_service.dart';
import '../utils/url_launcher_util.dart';

class PaperDetailsView extends StatefulWidget {
  final int paperId;
  final Paper? initialPaper;
  final ApiService? apiService;

  const PaperDetailsView({
    super.key,
    required this.paperId,
    this.initialPaper,
    this.apiService,
  });

  @override
  State<PaperDetailsView> createState() => _PaperDetailsViewState();
}

class _PaperDetailsViewState extends State<PaperDetailsView> {
  late final ApiService _apiService;
  late Future<Paper> _paperFuture;

  @override
  void initState() {
    super.initState();
    _apiService = widget.apiService ?? ApiService();
    _loadPaper();
  }

  void _loadPaper() {
    setState(() {
      if (widget.paperId > 0) {
        _paperFuture = _apiService.fetchPaperDetails(widget.paperId);
      } else if (widget.initialPaper != null) {
        _paperFuture = Future.value(widget.initialPaper!);
      } else {
        _paperFuture = Future.error('No paper data available.');
      }
    });
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);

    return Scaffold(
      appBar: AppBar(
        title: const Text('Paper Details'),
        actions: [
          IconButton(
            icon: const Icon(Icons.refresh),
            tooltip: 'Reload Paper Details',
            onPressed: _loadPaper,
          ),
        ],
      ),
      body: FutureBuilder<Paper>(
        future: _paperFuture,
        initialData: widget.initialPaper,
        builder: (context, snapshot) {
          if (snapshot.connectionState == ConnectionState.waiting && widget.initialPaper == null) {
            return const Center(
              child: Column(
                mainAxisAlignment: MainAxisAlignment.center,
                children: [
                  CircularProgressIndicator(),
                  SizedBox(height: 16),
                  Text('Loading paper metadata...'),
                ],
              ),
            );
          }

          if (snapshot.hasError && widget.initialPaper == null) {
            return Center(
              child: Padding(
                padding: const EdgeInsets.all(24.0),
                child: Column(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    Icon(Icons.error_outline, size: 48, color: theme.colorScheme.error),
                    const SizedBox(height: 12),
                    Text(
                      'Failed to Load Paper',
                      style: theme.textTheme.titleMedium?.copyWith(
                        color: theme.colorScheme.error,
                        fontWeight: FontWeight.bold,
                      ),
                    ),
                    const SizedBox(height: 8),
                    Text(
                      snapshot.error.toString(),
                      textAlign: TextAlign.center,
                    ),
                    const SizedBox(height: 16),
                    FilledButton.icon(
                      onPressed: _loadPaper,
                      icon: const Icon(Icons.refresh),
                      label: const Text('Retry'),
                    ),
                  ],
                ),
              ),
            );
          }

          final paper = snapshot.data ?? widget.initialPaper!;
          final doiUri = UrlLauncherUtil.resolveDoiUrl(paper.doi);
          final primaryExternalUri = UrlLauncherUtil.resolvePaperUrl(url: paper.url, doi: paper.doi);
          final hasCanonicalUrl = UrlLauncherUtil.normalizeUrl(paper.url) != null;

          return SingleChildScrollView(
            padding: const EdgeInsets.all(20.0),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                // Paper Title
                Text(
                  paper.title,
                  style: theme.textTheme.headlineSmall?.copyWith(
                    fontWeight: FontWeight.bold,
                    height: 1.3,
                  ),
                ),

                const SizedBox(height: 16),

                // Authors Section
                if (paper.authors != null && paper.authors!.isNotEmpty) ...[
                  Row(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Icon(Icons.people_outline, size: 20, color: theme.colorScheme.primary),
                      const SizedBox(width: 8),
                      Expanded(
                        child: Text(
                          paper.authors!,
                          style: theme.textTheme.bodyLarge?.copyWith(
                            fontWeight: FontWeight.w500,
                            color: theme.colorScheme.onSurfaceVariant,
                          ),
                        ),
                      ),
                    ],
                  ),
                  const SizedBox(height: 14),
                ],

                // Metadata Chips / Badges
                Wrap(
                  spacing: 10,
                  runSpacing: 8,
                  children: [
                    if (paper.publicationYear != null)
                      _buildMetaChip(
                        icon: Icons.calendar_today_outlined,
                        label: 'Year: ${paper.publicationYear}',
                        theme: theme,
                      ),
                    if (paper.venue != null && paper.venue!.isNotEmpty)
                      _buildMetaChip(
                        icon: Icons.school_outlined,
                        label: paper.venue!,
                        theme: theme,
                      ),
                    if (paper.doi != null && paper.doi!.isNotEmpty)
                      _buildMetaChip(
                        icon: Icons.fingerprint,
                        label: 'DOI: ${paper.doi}',
                        trailingIcon: doiUri != null ? Icons.open_in_new : null,
                        theme: theme,
                        tooltip: doiUri != null ? 'Open DOI in external browser' : null,
                        onTap: doiUri != null
                            ? () => UrlLauncherUtil.launchExternalUri(context, doiUri)
                            : null,
                      ),
                  ],
                ),

                const SizedBox(height: 24),
                const Divider(),
                const SizedBox(height: 16),

                // Abstract Card
                Text(
                  'Abstract',
                  style: theme.textTheme.titleMedium?.copyWith(
                    fontWeight: FontWeight.bold,
                  ),
                ),
                const SizedBox(height: 10),
                Card(
                  elevation: 0,
                  color: theme.colorScheme.surfaceContainerHighest.withAlpha(40),
                  shape: RoundedRectangleBorder(
                    borderRadius: BorderRadius.circular(14),
                    side: BorderSide(color: theme.dividerColor.withAlpha(50)),
                  ),
                  child: Padding(
                    padding: const EdgeInsets.all(18.0),
                    child: Text(
                      paper.abstractText ?? 'No abstract provided for this paper.',
                      style: theme.textTheme.bodyMedium?.copyWith(
                        height: 1.6,
                        letterSpacing: 0.2,
                      ),
                    ),
                  ),
                ),

                const SizedBox(height: 24),

                // Keywords Section
                if (paper.keywordList.isNotEmpty) ...[
                  Text(
                    'Keywords',
                    style: theme.textTheme.titleMedium?.copyWith(
                      fontWeight: FontWeight.bold,
                    ),
                  ),
                  const SizedBox(height: 10),
                  Wrap(
                    spacing: 8,
                    runSpacing: 8,
                    children: paper.keywordList.map((kw) {
                      return Chip(
                        label: Text(kw),
                        avatar: const Icon(Icons.tag, size: 14),
                        backgroundColor: theme.colorScheme.surfaceContainerHighest.withAlpha(60),
                        shape: RoundedRectangleBorder(
                          borderRadius: BorderRadius.circular(20),
                        ),
                      );
                    }).toList(),
                  ),
                  const SizedBox(height: 24),
                ],

                // URL & External Resource Section
                if (primaryExternalUri != null) ...[
                  Text(
                    hasCanonicalUrl ? 'Source URL' : 'External DOI Link',
                    style: theme.textTheme.titleMedium?.copyWith(
                      fontWeight: FontWeight.bold,
                    ),
                  ),
                  const SizedBox(height: 8),
                  Card(
                    elevation: 0,
                    shape: RoundedRectangleBorder(
                      borderRadius: BorderRadius.circular(12),
                      side: BorderSide(color: theme.dividerColor.withAlpha(50)),
                    ),
                    child: ListTile(
                      leading: Icon(
                        hasCanonicalUrl ? Icons.link : Icons.open_in_new,
                        color: theme.colorScheme.primary,
                      ),
                      title: Text(
                        primaryExternalUri.toString(),
                        style: TextStyle(
                          color: theme.colorScheme.primary,
                          decoration: TextDecoration.underline,
                        ),
                        maxLines: 1,
                        overflow: TextOverflow.ellipsis,
                      ),
                      subtitle: Text(
                        'Tap to open in external browser',
                        style: TextStyle(
                          fontSize: 12,
                          color: theme.colorScheme.outline,
                        ),
                      ),
                      trailing: const Icon(Icons.open_in_new, size: 18),
                      onTap: () => UrlLauncherUtil.launchExternalUri(context, primaryExternalUri),
                    ),
                  ),
                  const SizedBox(height: 24),
                ],

                // Database Record Info or Live Source Provenance
                Container(
                  padding: const EdgeInsets.all(14),
                  decoration: BoxDecoration(
                    color: theme.colorScheme.surfaceContainerLowest,
                    borderRadius: BorderRadius.circular(12),
                    border: Border.all(color: theme.dividerColor.withAlpha(40)),
                  ),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Row(
                        children: [
                          Icon(
                            paper.isOpenAlex
                                ? Icons.public
                                : paper.isBoth
                                    ? Icons.verified
                                    : Icons.storage,
                            size: 16,
                            color: theme.colorScheme.primary,
                          ),
                          const SizedBox(width: 8),
                          Text(
                            paper.sourceDisplay,
                            style: TextStyle(
                              fontSize: 12,
                              fontWeight: FontWeight.bold,
                              color: theme.colorScheme.primary,
                            ),
                          ),
                        ],
                      ),
                      if (paper.localPaperId != null && paper.localPaperId! > 0) ...[
                        const SizedBox(height: 6),
                        Text(
                          'Local Database Record ID: #${paper.localPaperId}',
                          style: TextStyle(fontSize: 12, color: theme.colorScheme.outline),
                        ),
                      ],
                      if (paper.openalexId != null) ...[
                        const SizedBox(height: 6),
                        Text(
                          'OpenAlex ID: ${paper.openalexId}',
                          style: TextStyle(fontSize: 12, color: theme.colorScheme.outline),
                        ),
                      ],
                      if (paper.isOpenAlex && paper.localPaperId == null) ...[
                        const SizedBox(height: 6),
                        Text(
                          'Retrieved live from OpenAlex academic works catalog (not stored in local database).',
                          style: TextStyle(
                            fontSize: 11,
                            fontStyle: FontStyle.italic,
                            color: theme.colorScheme.outline,
                          ),
                        ),
                      ],
                    ],
                  ),
                ),
                const SizedBox(height: 20),
              ],
            ),
          );
        },
      ),
    );
  }

  Widget _buildMetaChip({
    required IconData icon,
    required String label,
    required ThemeData theme,
    IconData? trailingIcon,
    VoidCallback? onTap,
    String? tooltip,
  }) {
    final chipContent = Container(
      padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 7),
      decoration: BoxDecoration(
        color: theme.colorScheme.surfaceContainerHighest.withAlpha(70),
        borderRadius: BorderRadius.circular(10),
        border: Border.all(color: theme.dividerColor.withAlpha(40)),
      ),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          Icon(icon, size: 14, color: theme.colorScheme.primary),
          const SizedBox(width: 6),
          Text(
            label,
            style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w600),
          ),
          if (trailingIcon != null) ...[
            const SizedBox(width: 6),
            Icon(trailingIcon, size: 13, color: theme.colorScheme.primary),
          ],
        ],
      ),
    );

    if (onTap != null) {
      Widget interactive = Material(
        color: Colors.transparent,
        child: InkWell(
          borderRadius: BorderRadius.circular(10),
          onTap: onTap,
          child: chipContent,
        ),
      );
      if (tooltip != null) {
        interactive = Tooltip(
          message: tooltip,
          child: interactive,
        );
      }
      return interactive;
    }

    return chipContent;
  }
}
