import 'package:flutter/material.dart';
import 'package:url_launcher/url_launcher.dart';

/// Centralized utility for validating, normalizing, and safely launching
/// external research paper URLs and DOIs in the default system browser.
class UrlLauncherUtil {
  /// Optional mock launcher delegate for automated testing without system browser calls.
  static Future<bool> Function(Uri url)? launcherOverride;

  /// Check whether a given string is a bare DOI (e.g. 10.1145/3626772.3657890).
  static bool isBareDoi(String? text) {
    if (text == null) return false;
    final trimmed = text.trim();
    // Bare DOIs typically start with "10." followed by 4-9 digits, a slash, and suffix
    final bareDoiRegex = RegExp(r'^10\.\d{4,9}/[^\s]+$');
    return bareDoiRegex.hasMatch(trimmed);
  }

  /// Normalizes a DOI string into a valid https://doi.org/... Uri.
  /// Handles bare DOIs, "doi:10.xxxx/...", "doi.org/...", and existing DOI URLs safely
  /// while preventing duplicate prefixes.
  static Uri? normalizeDoi(String? rawDoi) {
    if (rawDoi == null) return null;
    var trimmed = rawDoi.trim();
    if (trimmed.isEmpty) return null;

    // Strip optional "doi:" or "DOI:" prefix
    if (trimmed.toLowerCase().startsWith('doi:')) {
      trimmed = trimmed.substring(4).trim();
    }

    // If it already starts with http:// or https://
    if (trimmed.toLowerCase().startsWith('http://') || trimmed.toLowerCase().startsWith('https://')) {
      final parsed = Uri.tryParse(trimmed);
      if (isSafeWebUri(parsed) &&
          (parsed!.host.toLowerCase() == 'doi.org' ||
              parsed.host.toLowerCase() == 'dx.doi.org' ||
              parsed.host.toLowerCase().endsWith('.doi.org'))) {
        if (parsed.host.toLowerCase() == 'dx.doi.org') {
          return parsed.replace(host: 'doi.org', scheme: 'https');
        }
        return parsed;
      }
      return null;
    }

    // If it starts with dx.doi.org or doi.org without protocol
    if (trimmed.toLowerCase().startsWith('dx.doi.org/')) {
      var suffix = trimmed.substring('dx.doi.org/'.length).trim();
      while (suffix.startsWith('/')) {
        suffix = suffix.substring(1);
      }
      final parsed = Uri.tryParse('https://doi.org/$suffix');
      if (isSafeWebUri(parsed)) {
        return parsed;
      }
      return null;
    }

    if (trimmed.toLowerCase().startsWith('doi.org/')) {
      var suffix = trimmed.substring('doi.org/'.length).trim();
      while (suffix.startsWith('/')) {
        suffix = suffix.substring(1);
      }
      final parsed = Uri.tryParse('https://doi.org/$suffix');
      if (isSafeWebUri(parsed)) {
        return parsed;
      }
      return null;
    }

    // If it's a bare DOI (10.xxxx/...)
    if (isBareDoi(trimmed) || trimmed.startsWith('10.')) {
      final parsed = Uri.tryParse('https://doi.org/$trimmed');
      if (isSafeWebUri(parsed)) {
        return parsed;
      }
    }

    return null;
  }

  /// Normalizes a general paper URL or DOI string.
  /// Rejects unsupported schemes (e.g. javascript:, file:, data:) and malformed URIs.
  static Uri? normalizeUrl(String? rawUrl) {
    if (rawUrl == null) return null;
    final trimmed = rawUrl.trim();
    if (trimmed.isEmpty) return null;

    // Check if it's a bare DOI or DOI URN first
    if (isBareDoi(trimmed) || trimmed.toLowerCase().startsWith('doi:')) {
      return normalizeDoi(trimmed);
    }

    final parsed = Uri.tryParse(trimmed);
    if (isSafeWebUri(parsed)) {
      return parsed;
    }

    return null;
  }

  /// Validates that a URI uses a secure, supported web scheme (HTTP or HTTPS)
  /// and contains a valid host.
  static bool isSafeWebUri(Uri? uri) {
    if (uri == null) return false;
    final scheme = uri.scheme.toLowerCase();
    if (scheme != 'http' && scheme != 'https') {
      return false;
    }
    if (uri.host.trim().isEmpty) {
      return false;
    }
    return true;
  }

  /// Resolves the primary external URL for a paper.
  /// Prefers canonical paper URL when available; falls back to DOI URL.
  static Uri? resolvePaperUrl({String? url, String? doi}) {
    final parsedUrl = normalizeUrl(url);
    if (parsedUrl != null) {
      return parsedUrl;
    }
    return normalizeDoi(doi);
  }

  /// Resolves a standalone DOI URL if available.
  static Uri? resolveDoiUrl(String? doi) {
    return normalizeDoi(doi);
  }

  /// Determines whether a paper has any valid clickable external destination.
  static bool hasClickableUrl({String? url, String? doi}) {
    return resolvePaperUrl(url: url, doi: doi) != null;
  }

  /// Safely launches an external Uri in the default system browser.
  /// Shows a SnackBar notification on launch failure or invalid scheme.
  static Future<bool> launchExternalUri(BuildContext? context, Uri uri) async {
    if (!isSafeWebUri(uri)) {
      if (context != null && context.mounted) {
        ScaffoldMessenger.maybeOf(context)?.showSnackBar(
          const SnackBar(
            content: Text('Cannot open link: Unsupported or invalid web address.'),
          ),
        );
      }
      return false;
    }

    try {
      final bool launched;
      if (launcherOverride != null) {
        launched = await launcherOverride!(uri);
      } else {
        launched = await launchUrl(uri, mode: LaunchMode.externalApplication);
      }

      if (!launched && context != null && context.mounted) {
        ScaffoldMessenger.maybeOf(context)?.showSnackBar(
          SnackBar(
            content: Text('Unable to open link in external browser: $uri'),
          ),
        );
      }
      return launched;
    } catch (e) {
      if (context != null && context.mounted) {
        ScaffoldMessenger.maybeOf(context)?.showSnackBar(
          SnackBar(
            content: Text('Failed to launch browser: $e'),
          ),
        );
      }
      return false;
    }
  }

  /// Convenience method to resolve and launch a paper's primary external link.
  static Future<bool> launchPaper(BuildContext context, {String? url, String? doi}) async {
    final uri = resolvePaperUrl(url: url, doi: doi);
    if (uri == null) {
      ScaffoldMessenger.maybeOf(context)?.showSnackBar(
        const SnackBar(
          content: Text('No valid external URL or DOI available for this paper.'),
        ),
      );
      return false;
    }
    return launchExternalUri(context, uri);
  }
}
