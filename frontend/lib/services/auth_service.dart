import 'dart:convert';
import 'package:flutter/foundation.dart';
import 'package:http/http.dart' as http;
import '../config/api_config.dart';
import '../models/user.dart';
import '../utils/jwt_util.dart';
import 'session_storage.dart';

enum AuthInitResult {
  authenticated,
  unauthenticated,
  networkError,
}

class AuthException implements Exception {
  final String message;
  final int? statusCode;

  AuthException(this.message, [this.statusCode]);

  @override
  String toString() => message;
}

class AuthService {
  // Singleton pattern
  static final AuthService _instance = AuthService._internal();
  factory AuthService() => _instance;
  AuthService._internal() {
    userNotifier.addListener(() {
      _currentUser = userNotifier.value;
      _isInitialized = true;
    });
  }

  static const Duration timeoutDuration = Duration(seconds: 15);

  ISessionStorage _sessionStorage = SecureSessionStorage();
  http.Client _httpClient = http.Client();

  User? _currentUser;
  String? _accessToken;
  String? _refreshToken;
  bool _isInitialized = false;
  AuthInitResult _lastInitResult = AuthInitResult.unauthenticated;
  int? _lastRefreshStatusCode;
  Future<bool>? _inFlightRefresh;

  final ValueNotifier<User?> userNotifier = ValueNotifier<User?>(null);
  final ValueNotifier<bool> isLoadingNotifier = ValueNotifier<bool>(false);

  User? get currentUser => _currentUser;
  String? get accessToken => _accessToken;
  String? get refreshToken => _refreshToken;
  bool get isAuthenticated => _currentUser != null;
  bool get isInitialized => _isInitialized;
  AuthInitResult get lastInitResult => _lastInitResult;
  int? get lastRefreshStatusCode => _lastRefreshStatusCode;
  ISessionStorage get sessionStorage => _sessionStorage;

  @visibleForTesting
  void setSessionStorage(ISessionStorage storage) {
    _sessionStorage = storage;
  }

  @visibleForTesting
  void setHttpClient(http.Client client) {
    _httpClient = client;
  }

  @visibleForTesting
  void resetForTesting({bool isInitialized = false}) {
    _currentUser = null;
    _accessToken = null;
    _refreshToken = null;
    _isInitialized = isInitialized;
    _lastInitResult = AuthInitResult.unauthenticated;
    _lastRefreshStatusCode = null;
    _inFlightRefresh = null;
    userNotifier.value = null;
    isLoadingNotifier.value = false;
  }

  void _updateUser(User? user, String? access, String? refresh) {
    _currentUser = user;
    _accessToken = access;
    _refreshToken = refresh;
    userNotifier.value = user;
    _isInitialized = true;
  }

  /// Restore authenticated session from secure storage upon application startup.
  Future<AuthInitResult> initializeSession() async {
    isLoadingNotifier.value = true;
    try {
      final session = await _sessionStorage.readSession();

      // Case 1: No saved session exists
      if (!session.hasTokens) {
        _updateUser(null, null, null);
        _isInitialized = true;
        _lastInitResult = AuthInitResult.unauthenticated;
        return AuthInitResult.unauthenticated;
      }

      // Case 2: Fresh, unexpired access token exists
      if (session.accessToken != null && !JwtUtil.isTokenExpired(session.accessToken)) {
        _accessToken = session.accessToken;
        _refreshToken = session.refreshToken;
        _currentUser = session.user;
        userNotifier.value = session.user;
        _isInitialized = true;
        _lastInitResult = AuthInitResult.authenticated;
        return AuthInitResult.authenticated;
      }

      // Case 3: Access token is expired or missing, but refresh token exists
      if (session.refreshToken != null && session.refreshToken!.trim().isNotEmpty) {
        _refreshToken = session.refreshToken;
        _currentUser = session.user;

        final refreshed = await refreshTokens();
        if (refreshed) {
          _isInitialized = true;
          _lastInitResult = AuthInitResult.authenticated;
          return AuthInitResult.authenticated;
        } else {
          _isInitialized = true;
          if (_lastRefreshStatusCode == 401) {
            // Definitively expired, invalid, or revoked
            await _sessionStorage.clear();
            _updateUser(null, null, null);
            _lastInitResult = AuthInitResult.unauthenticated;
            return AuthInitResult.unauthenticated;
          } else {
            // Transient network failure: keep credentials safe in secure storage,
            // but do not expose protected dashboard content without verification
            _updateUser(null, null, null);
            _lastInitResult = AuthInitResult.networkError;
            return AuthInitResult.networkError;
          }
        }
      }

      // Fallback: malformed stored session
      await _sessionStorage.clear();
      _updateUser(null, null, null);
      _isInitialized = true;
      _lastInitResult = AuthInitResult.unauthenticated;
      return AuthInitResult.unauthenticated;
    } catch (_) {
      _isInitialized = true;
      _lastInitResult = AuthInitResult.networkError;
      return AuthInitResult.networkError;
    } finally {
      isLoadingNotifier.value = false;
    }
  }

  /// Register a new user and securely persist tokens
  Future<AuthTokens> register({
    required String email,
    required String password,
    String? fullName,
  }) async {
    isLoadingNotifier.value = true;
    try {
      final response = await _httpClient
          .post(
            Uri.parse(ApiConfig.authRegisterEndpoint),
            headers: {'Content-Type': 'application/json; charset=UTF-8'},
            body: jsonEncode({
              'email': email.trim(),
              'password': password,
              'full_name': fullName?.trim().isNotEmpty == true ? fullName!.trim() : null,
            }),
          )
          .timeout(timeoutDuration);

      final Map<String, dynamic> data = jsonDecode(utf8.decode(response.bodyBytes));

      if (response.statusCode == 201) {
        final authTokens = AuthTokens.fromJson(data);
        await _sessionStorage.saveSession(
          accessToken: authTokens.accessToken,
          refreshToken: authTokens.refreshToken,
          user: authTokens.user,
        );
        _updateUser(authTokens.user, authTokens.accessToken, authTokens.refreshToken);
        _lastInitResult = AuthInitResult.authenticated;
        return authTokens;
      } else {
        final msg = data['detail']?.toString() ?? 'Registration failed (${response.statusCode})';
        throw AuthException(msg, response.statusCode);
      }
    } catch (e) {
      if (e is AuthException) rethrow;
      throw AuthException('Network error during registration: $e');
    } finally {
      isLoadingNotifier.value = false;
    }
  }

  /// Sign in with email and password and securely persist tokens
  Future<AuthTokens> login({
    required String email,
    required String password,
  }) async {
    isLoadingNotifier.value = true;
    try {
      final response = await _httpClient
          .post(
            Uri.parse(ApiConfig.authLoginEndpoint),
            headers: {'Content-Type': 'application/json; charset=UTF-8'},
            body: jsonEncode({
              'email': email.trim(),
              'password': password,
            }),
          )
          .timeout(timeoutDuration);

      final Map<String, dynamic> data = jsonDecode(utf8.decode(response.bodyBytes));

      if (response.statusCode == 200) {
        final authTokens = AuthTokens.fromJson(data);
        await _sessionStorage.saveSession(
          accessToken: authTokens.accessToken,
          refreshToken: authTokens.refreshToken,
          user: authTokens.user,
        );
        _updateUser(authTokens.user, authTokens.accessToken, authTokens.refreshToken);
        _lastInitResult = AuthInitResult.authenticated;
        return authTokens;
      } else {
        final msg = data['detail']?.toString() ?? 'Invalid email or password';
        throw AuthException(msg, response.statusCode);
      }
    } catch (e) {
      if (e is AuthException) rethrow;
      throw AuthException('Network error during login: $e');
    } finally {
      isLoadingNotifier.value = false;
    }
  }

  /// Rotate and refresh the session tokens with coordination against concurrent 401 calls.
  Future<bool> refreshTokens() {
    if (_inFlightRefresh != null) {
      return _inFlightRefresh!;
    }
    _inFlightRefresh = _executeRefresh();
    _inFlightRefresh!.whenComplete(() {
      _inFlightRefresh = null;
    });
    return _inFlightRefresh!;
  }

  Future<bool> _executeRefresh() async {
    if (_refreshToken == null || _refreshToken!.trim().isEmpty) {
      _lastRefreshStatusCode = 401;
      return false;
    }

    try {
      final response = await _httpClient
          .post(
            Uri.parse(ApiConfig.authRefreshEndpoint),
            headers: {'Content-Type': 'application/json; charset=UTF-8'},
            body: jsonEncode({'refresh_token': _refreshToken}),
          )
          .timeout(timeoutDuration);

      _lastRefreshStatusCode = response.statusCode;

      if (response.statusCode == 200) {
        final Map<String, dynamic> data = jsonDecode(utf8.decode(response.bodyBytes));
        final authTokens = AuthTokens.fromJson(data);

        // Persist newly rotated token pair immediately before it can be lost
        await _sessionStorage.saveSession(
          accessToken: authTokens.accessToken,
          refreshToken: authTokens.refreshToken,
          user: authTokens.user,
        );

        _updateUser(authTokens.user, authTokens.accessToken, authTokens.refreshToken);
        return true;
      } else if (response.statusCode == 401) {
        // If refresh fails due to expiration, invalidity, or reuse revocation, clear user and storage
        await _sessionStorage.clear();
        _updateUser(null, null, null);
        return false;
      } else {
        // Other non-401 server errors: do not wipe stored credentials
        return false;
      }
    } catch (_) {
      _lastRefreshStatusCode = 0; // Network or timeout error
      return false;
    }
  }

  /// Fetch the current user profile from backend
  Future<User?> fetchProfile() async {
    if (_accessToken == null) return null;

    try {
      var response = await _httpClient.get(
        Uri.parse(ApiConfig.authMeEndpoint),
        headers: {'Authorization': 'Bearer $_accessToken'},
      ).timeout(timeoutDuration);

      if (response.statusCode == 401) {
        // Try token refresh once
        final refreshed = await refreshTokens();
        if (refreshed && _accessToken != null) {
          response = await _httpClient.get(
            Uri.parse(ApiConfig.authMeEndpoint),
            headers: {'Authorization': 'Bearer $_accessToken'},
          ).timeout(timeoutDuration);
        }
      }

      if (response.statusCode == 200) {
        final Map<String, dynamic> data = jsonDecode(utf8.decode(response.bodyBytes));
        final user = User.fromJson(data);
        _currentUser = user;
        userNotifier.value = user;
        if (_accessToken != null && _refreshToken != null) {
          await _sessionStorage.saveSession(
            accessToken: _accessToken!,
            refreshToken: _refreshToken!,
            user: user,
          );
        }
        return user;
      }
    } catch (_) {}
    return null;
  }

  /// Logout, wipe local secure storage and in-memory session, and revoke server session.
  Future<void> logout() async {
    final tokenToRevoke = _refreshToken;

    // Immediately wipe secure storage and in-memory session state
    await _sessionStorage.clear();
    _updateUser(null, null, null);
    _isInitialized = true;
    _lastInitResult = AuthInitResult.unauthenticated;

    if (tokenToRevoke != null && tokenToRevoke.trim().isNotEmpty) {
      try {
        await _httpClient.post(
          Uri.parse(ApiConfig.authLogoutEndpoint),
          headers: {'Content-Type': 'application/json; charset=UTF-8'},
          body: jsonEncode({'refresh_token': tokenToRevoke}),
        ).timeout(const Duration(seconds: 5));
      } catch (_) {
        // Ignore network failure on logout; local session is already wiped
      }
    }
  }

  /// Headers helper for authenticated requests
  Map<String, String> get authHeaders {
    if (_accessToken != null && _accessToken!.trim().isNotEmpty) {
      return {'Authorization': 'Bearer $_accessToken'};
    }
    return {};
  }
}
