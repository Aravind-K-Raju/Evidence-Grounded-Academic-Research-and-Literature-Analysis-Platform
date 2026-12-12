import 'dart:convert';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import '../models/user.dart';

/// Encapsulates restored session data read from secure storage.
class SessionData {
  final String? accessToken;
  final String? refreshToken;
  final User? user;

  const SessionData({
    this.accessToken,
    this.refreshToken,
    this.user,
  });

  bool get hasTokens =>
      (accessToken != null && accessToken!.trim().isNotEmpty) ||
      (refreshToken != null && refreshToken!.trim().isNotEmpty);
}

/// Abstract contract for secure session persistence.
abstract class ISessionStorage {
  Future<void> saveSession({
    required String accessToken,
    required String refreshToken,
    User? user,
  });

  Future<String?> getAccessToken();
  Future<String?> getRefreshToken();
  Future<User?> getSavedUser();
  Future<SessionData> readSession();

  Future<void> updateTokens({
    required String accessToken,
    required String refreshToken,
  });

  Future<void> clear();
}

/// Production implementation of [ISessionStorage] using [FlutterSecureStorage]
/// with hardened platform-specific encryption configurations.
class SecureSessionStorage implements ISessionStorage {
  static const String keyAccessToken = 'auth_access_token';
  static const String keyRefreshToken = 'auth_refresh_token';
  static const String keySavedUser = 'auth_saved_user';

  static const _androidOptions = AndroidOptions();
  static const _iosOptions = IOSOptions(
    accessibility: KeychainAccessibility.first_unlock,
  );
  static const _macOsOptions = MacOsOptions(
    accessibility: KeychainAccessibility.first_unlock,
  );
  static const _windowsOptions = WindowsOptions();
  static const _linuxOptions = LinuxOptions();
  static const _webOptions = WebOptions(
    dbName: 'paper_explorer_secure',
    publicKey: 'paper_explorer_vault',
  );

  final FlutterSecureStorage _storage;

  SecureSessionStorage([FlutterSecureStorage? storage])
      : _storage = storage ??
            const FlutterSecureStorage(
              aOptions: _androidOptions,
              iOptions: _iosOptions,
              mOptions: _macOsOptions,
              wOptions: _windowsOptions,
              lOptions: _linuxOptions,
              webOptions: _webOptions,
            );

  @override
  Future<void> saveSession({
    required String accessToken,
    required String refreshToken,
    User? user,
  }) async {
    await _storage.write(key: keyAccessToken, value: accessToken);
    await _storage.write(key: keyRefreshToken, value: refreshToken);
    if (user != null) {
      await _storage.write(key: keySavedUser, value: jsonEncode(user.toJson()));
    }
  }

  @override
  Future<String?> getAccessToken() async {
    return await _storage.read(key: keyAccessToken);
  }

  @override
  Future<String?> getRefreshToken() async {
    return await _storage.read(key: keyRefreshToken);
  }

  @override
  Future<User?> getSavedUser() async {
    final raw = await _storage.read(key: keySavedUser);
    if (raw == null || raw.trim().isEmpty) return null;
    try {
      final Map<String, dynamic> decoded = jsonDecode(raw);
      return User.fromJson(decoded);
    } catch (_) {
      return null;
    }
  }

  @override
  Future<SessionData> readSession() async {
    final access = await getAccessToken();
    final refresh = await getRefreshToken();
    final user = await getSavedUser();
    return SessionData(
      accessToken: access,
      refreshToken: refresh,
      user: user,
    );
  }

  @override
  Future<void> updateTokens({
    required String accessToken,
    required String refreshToken,
  }) async {
    await _storage.write(key: keyAccessToken, value: accessToken);
    await _storage.write(key: keyRefreshToken, value: refreshToken);
  }

  @override
  Future<void> clear() async {
    await _storage.delete(key: keyAccessToken);
    await _storage.delete(key: keyRefreshToken);
    await _storage.delete(key: keySavedUser);
  }
}

/// In-memory mock implementation of [ISessionStorage] for unit & widget tests.
class InMemorySessionStorage implements ISessionStorage {
  final Map<String, String> _store = {};

  @override
  Future<void> saveSession({
    required String accessToken,
    required String refreshToken,
    User? user,
  }) async {
    _store[SecureSessionStorage.keyAccessToken] = accessToken;
    _store[SecureSessionStorage.keyRefreshToken] = refreshToken;
    if (user != null) {
      _store[SecureSessionStorage.keySavedUser] = jsonEncode(user.toJson());
    }
  }

  @override
  Future<String?> getAccessToken() async {
    return _store[SecureSessionStorage.keyAccessToken];
  }

  @override
  Future<String?> getRefreshToken() async {
    return _store[SecureSessionStorage.keyRefreshToken];
  }

  @override
  Future<User?> getSavedUser() async {
    final raw = _store[SecureSessionStorage.keySavedUser];
    if (raw == null) return null;
    try {
      return User.fromJson(jsonDecode(raw));
    } catch (_) {
      return null;
    }
  }

  @override
  Future<SessionData> readSession() async {
    final access = await getAccessToken();
    final refresh = await getRefreshToken();
    final user = await getSavedUser();
    return SessionData(
      accessToken: access,
      refreshToken: refresh,
      user: user,
    );
  }

  @override
  Future<void> updateTokens({
    required String accessToken,
    required String refreshToken,
  }) async {
    _store[SecureSessionStorage.keyAccessToken] = accessToken;
    _store[SecureSessionStorage.keyRefreshToken] = refreshToken;
  }

  @override
  Future<void> clear() async {
    _store.remove(SecureSessionStorage.keyAccessToken);
    _store.remove(SecureSessionStorage.keyRefreshToken);
    _store.remove(SecureSessionStorage.keySavedUser);
  }
}
