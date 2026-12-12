import 'dart:convert';

/// Utility for safely decoding and checking expiration of JWT access tokens
/// without external dependencies.
class JwtUtil {
  /// Safely extracts and decodes the JSON payload from a JWT token.
  /// Returns null if the token is null, empty, or malformed.
  static Map<String, dynamic>? parseJwtPayload(String? token) {
    if (token == null || token.trim().isEmpty) return null;
    final parts = token.trim().split('.');
    if (parts.length != 3) return null;

    try {
      var normalized = parts[1].replaceAll('-', '+').replaceAll('_', '/');
      while (normalized.length % 4 != 0) {
        normalized += '=';
      }
      final payloadString = utf8.decode(base64.decode(normalized));
      final decoded = jsonDecode(payloadString);
      if (decoded is Map<String, dynamic>) {
        return decoded;
      }
      return null;
    } catch (_) {
      return null;
    }
  }

  /// Checks whether a JWT token has expired or will expire within [buffer].
  /// Defaults to a 30-second buffer to prevent token expiration mid-flight.
  static bool isTokenExpired(String? token, {Duration buffer = const Duration(seconds: 30)}) {
    final payload = parseJwtPayload(token);
    if (payload == null || !payload.containsKey('exp')) return true;

    final exp = payload['exp'];
    if (exp is! int) return true;

    final expirationTime = DateTime.fromMillisecondsSinceEpoch(exp * 1000, isUtc: true);
    final comparisonTime = DateTime.now().toUtc().add(buffer);

    return comparisonTime.isAfter(expirationTime);
  }

  /// Returns the expiration DateTime (UTC) of a JWT token, or null if invalid.
  static DateTime? getExpirationDate(String? token) {
    final payload = parseJwtPayload(token);
    if (payload == null || !payload.containsKey('exp')) return null;

    final exp = payload['exp'];
    if (exp is! int) return null;

    return DateTime.fromMillisecondsSinceEpoch(exp * 1000, isUtc: true);
  }
}
