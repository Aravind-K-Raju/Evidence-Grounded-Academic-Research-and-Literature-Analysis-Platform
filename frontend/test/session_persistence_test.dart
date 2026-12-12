import 'dart:convert';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:paper_frontend/config/api_config.dart';
import 'package:paper_frontend/models/user.dart';
import 'package:paper_frontend/services/api_service.dart';
import 'package:paper_frontend/services/auth_service.dart';
import 'package:paper_frontend/services/session_storage.dart';
import 'package:paper_frontend/utils/jwt_util.dart';
import 'package:paper_frontend/main.dart';

String createTestJwt({
  required int expOffsetSeconds,
  int userId = 1,
  String email = 'researcher@univ.edu',
}) {
  final header = base64Url.encode(utf8.encode(jsonEncode({'alg': 'HS256', 'typ': 'JWT'}))).replaceAll('=', '');
  final nowSeconds = (DateTime.now().toUtc().millisecondsSinceEpoch ~/ 1000);
  final payload = base64Url.encode(utf8.encode(jsonEncode({
    'sub': userId.toString(),
    'email': email,
    'exp': nowSeconds + expOffsetSeconds,
    'type': 'access',
  }))).replaceAll('=', '');
  return '$header.$payload.mock_signature_bytes';
}

void main() {
  late AuthService authService;
  late InMemorySessionStorage mockStorage;

  setUp(() {
    authService = AuthService();
    mockStorage = InMemorySessionStorage();
    authService.setSessionStorage(mockStorage);
    authService.resetForTesting();
  });

  tearDown(() {
    authService.resetForTesting();
  });

  group('JwtUtil Expiration & Parsing Tests', () {
    test('Identifies valid unexpired JWT token', () {
      final token = createTestJwt(expOffsetSeconds: 3600);
      expect(JwtUtil.isTokenExpired(token), isFalse);
      final payload = JwtUtil.parseJwtPayload(token);
      expect(payload, isNotNull);
      expect(payload!['email'], equals('researcher@univ.edu'));
    });

    test('Identifies expired JWT token', () {
      final token = createTestJwt(expOffsetSeconds: -60);
      expect(JwtUtil.isTokenExpired(token), isTrue);
    });

    test('Considers token within 30-second buffer as expired to avoid mid-flight expiration', () {
      final token = createTestJwt(expOffsetSeconds: 15);
      expect(JwtUtil.isTokenExpired(token), isTrue);
    });

    test('Safely handles malformed and null tokens', () {
      expect(JwtUtil.isTokenExpired(null), isTrue);
      expect(JwtUtil.isTokenExpired(''), isTrue);
      expect(JwtUtil.isTokenExpired('not.a.valid.jwt.token'), isTrue);
      expect(JwtUtil.parseJwtPayload('random-string'), isNull);
    });
  });

  group('Session Storage & AuthService Session Lifecycle Tests', () {
    test('1. No stored tokens leads to unauthenticated state', () async {
      final result = await authService.initializeSession();
      expect(result, equals(AuthInitResult.unauthenticated));
      expect(authService.isAuthenticated, isFalse);
      expect(authService.currentUser, isNull);
      expect(authService.accessToken, isNull);
      expect(authService.refreshToken, isNull);
    });

    test('2. A valid saved session is restored directly without refresh', () async {
      final validAccess = createTestJwt(expOffsetSeconds: 1800);
      final testUser = User(
        id: 42,
        email: 'saved@univ.edu',
        fullName: 'Dr. Saved Session',
        isActive: true,
      );

      await mockStorage.saveSession(
        accessToken: validAccess,
        refreshToken: 'saved-refresh-token',
        user: testUser,
      );

      final result = await authService.initializeSession();
      expect(result, equals(AuthInitResult.authenticated));
      expect(authService.isAuthenticated, isTrue);
      expect(authService.currentUser?.email, equals('saved@univ.edu'));
      expect(authService.accessToken, equals(validAccess));
      expect(authService.refreshToken, equals('saved-refresh-token'));
    });

    test('3 & 4. Expired access token triggers refresh and persists rotated token pair', () async {
      final expiredAccess = createTestJwt(expOffsetSeconds: -120);
      final testUser = User(
        id: 7,
        email: 'refresh@univ.edu',
        fullName: 'Prof. Refresh',
        isActive: true,
      );

      await mockStorage.saveSession(
        accessToken: expiredAccess,
        refreshToken: 'initial-refresh-token',
        user: testUser,
      );

      final newAccess = createTestJwt(expOffsetSeconds: 3600);
      int refreshCallCount = 0;

      final mockClient = MockClient((request) async {
        if (request.url.toString() == ApiConfig.authRefreshEndpoint) {
          refreshCallCount++;
          final body = jsonDecode(request.body);
          expect(body['refresh_token'], equals('initial-refresh-token'));

          return http.Response(
            jsonEncode({
              'access_token': newAccess,
              'refresh_token': 'rotated-new-refresh-token',
              'token_type': 'bearer',
              'expires_in': 3600,
              'user': testUser.toJson(),
            }),
            200,
            headers: {'content-type': 'application/json'},
          );
        }
        return http.Response('Not found', 404);
      });

      authService.setHttpClient(mockClient);

      final result = await authService.initializeSession();
      expect(result, equals(AuthInitResult.authenticated));
      expect(refreshCallCount, equals(1));
      expect(authService.accessToken, equals(newAccess));
      expect(authService.refreshToken, equals('rotated-new-refresh-token'));

      // Check that secure storage received the rotated token pair
      final storedSession = await mockStorage.readSession();
      expect(storedSession.accessToken, equals(newAccess));
      expect(storedSession.refreshToken, equals('rotated-new-refresh-token'));
    });

    test('5. An invalid or expired refresh token clears the session', () async {
      final expiredAccess = createTestJwt(expOffsetSeconds: -500);
      await mockStorage.saveSession(
        accessToken: expiredAccess,
        refreshToken: 'invalid-or-revoked-refresh-token',
      );

      final mockClient = MockClient((request) async {
        return http.Response(
          jsonEncode({'detail': 'Refresh token has expired. Please log in again.'}),
          401,
          headers: {'content-type': 'application/json'},
        );
      });

      authService.setHttpClient(mockClient);

      final result = await authService.initializeSession();
      expect(result, equals(AuthInitResult.unauthenticated));
      expect(authService.isAuthenticated, isFalse);

      // Verify that stored credentials were completely wiped
      final storedSession = await mockStorage.readSession();
      expect(storedSession.hasTokens, isFalse);
    });

    test('6. Transient network error during startup refresh preserves stored credentials', () async {
      final expiredAccess = createTestJwt(expOffsetSeconds: -500);
      await mockStorage.saveSession(
        accessToken: expiredAccess,
        refreshToken: 'valid-token-offline-backend',
        user: User(id: 1, email: 'offline@univ.edu', isActive: true),
      );

      final mockClient = MockClient((request) async {
        throw http.ClientException('Connection refused by server');
      });

      authService.setHttpClient(mockClient);

      final result = await authService.initializeSession();
      expect(result, equals(AuthInitResult.networkError));
      expect(authService.isAuthenticated, isFalse); // Protected content not exposed

      // Crucial: Secure storage credentials are preserved for retry!
      final storedSession = await mockStorage.readSession();
      expect(storedSession.hasTokens, isTrue);
      expect(storedSession.refreshToken, equals('valid-token-offline-backend'));
    });

    test('7. Logout clears local tokens, in-memory state, and notifies backend', () async {
      final validAccess = createTestJwt(expOffsetSeconds: 3600);
      await mockStorage.saveSession(
        accessToken: validAccess,
        refreshToken: 'refresh-456',
        user: User(id: 1, email: 'logout@univ.edu', isActive: true),
      );

      await authService.initializeSession();
      expect(authService.isAuthenticated, isTrue);

      bool serverLogoutCalled = false;
      final mockClient = MockClient((request) async {
        if (request.url.toString() == ApiConfig.authLogoutEndpoint) {
          serverLogoutCalled = true;
          final body = jsonDecode(request.body);
          expect(body['refresh_token'], equals('refresh-456'));
          return http.Response(jsonEncode({'message': 'Logged out successfully'}), 200);
        }
        return http.Response('Not found', 404);
      });

      authService.setHttpClient(mockClient);

      await authService.logout();

      expect(serverLogoutCalled, isTrue);
      expect(authService.isAuthenticated, isFalse);
      expect(authService.accessToken, isNull);
      expect(authService.refreshToken, isNull);
      expect(authService.currentUser, isNull);

      final storedSession = await mockStorage.readSession();
      expect(storedSession.hasTokens, isFalse);
    });

    test('8. Login persists returned tokens to secure storage', () async {
      final testUser = User(id: 99, email: 'login@univ.edu', isActive: true);
      final newAccess = createTestJwt(expOffsetSeconds: 3600);

      final mockClient = MockClient((request) async {
        if (request.url.toString() == ApiConfig.authLoginEndpoint) {
          return http.Response(
            jsonEncode({
              'access_token': newAccess,
              'refresh_token': 'new-login-refresh-token',
              'token_type': 'bearer',
              'expires_in': 3600,
              'user': testUser.toJson(),
            }),
            200,
            headers: {'content-type': 'application/json'},
          );
        }
        return http.Response('Unauthorized', 401);
      });

      authService.setHttpClient(mockClient);

      final tokens = await authService.login(
        email: 'login@univ.edu',
        password: 'Password123!',
      );

      expect(tokens.accessToken, equals(newAccess));
      expect(authService.isAuthenticated, isTrue);

      final storedSession = await mockStorage.readSession();
      expect(storedSession.accessToken, equals(newAccess));
      expect(storedSession.refreshToken, equals('new-login-refresh-token'));
      expect(storedSession.user?.email, equals('login@univ.edu'));
    });

    test('9 & 10. Multiple simultaneous 401s coordinate a single refresh without endless retry or race conditions', () async {
      int serverRefreshRequests = 0;
      final newAccess = createTestJwt(expOffsetSeconds: 3600);

      final mockClient = MockClient((request) async {
        if (request.url.toString() == ApiConfig.authRefreshEndpoint) {
          serverRefreshRequests++;
          // Simulate network latency
          await Future.delayed(const Duration(milliseconds: 50));
          return http.Response(
            jsonEncode({
              'access_token': newAccess,
              'refresh_token': 'coordinated-refresh-token',
              'token_type': 'bearer',
              'expires_in': 3600,
              'user': {'id': 1, 'email': 'user@univ.edu', 'is_active': true},
            }),
            200,
            headers: {'content-type': 'application/json'},
          );
        }
        return http.Response('Not found', 404);
      });

      authService.setHttpClient(mockClient);
      await mockStorage.saveSession(
        accessToken: 'stale-access',
        refreshToken: 'active-refresh',
      );
      await authService.initializeSession();

      // Reset counter to measure only the concurrent requests
      serverRefreshRequests = 0;

      // Launch 5 simultaneous refresh requests
      final futures = List.generate(5, (_) => authService.refreshTokens());
      final results = await Future.wait(futures);

      // All 5 must succeed
      for (final r in results) {
        expect(r, isTrue);
      }

      // Exactly ONE network refresh call was made!
      expect(serverRefreshRequests, equals(1));
    });
  });

  group('ApiService 401 Coordination & Non-Auth Failure Tests', () {
    test('ApiService retries once on 401 and updates request headers', () async {
      int apiCallCount = 0;
      final newAccess = createTestJwt(expOffsetSeconds: 3600);

      final mockHttpClient = MockClient((request) async {
        if (request.url.toString() == ApiConfig.authRefreshEndpoint) {
          return http.Response(
            jsonEncode({
              'access_token': newAccess,
              'refresh_token': 'retried-refresh-token',
              'token_type': 'bearer',
              'expires_in': 3600,
              'user': {'id': 1, 'email': 'retried@univ.edu', 'is_active': true},
            }),
            200,
            headers: {'content-type': 'application/json'},
          );
        }

        if (request.url.toString() == ApiConfig.dashboardEndpoint) {
          apiCallCount++;
          if (apiCallCount == 1) {
            // First attempt: returns 401
            return http.Response(jsonEncode({'detail': 'Token expired'}), 401);
          }
          // Second attempt: verify that the newly refreshed token is present
          expect(request.headers['Authorization'], equals('Bearer $newAccess'));
          return http.Response(
            jsonEncode({
              'total_papers': 100,
              'total_searches': 5,
              'recent_searches': [],
            }),
            200,
            headers: {'content-type': 'application/json'},
          );
        }

        return http.Response('Not found', 404);
      });

      authService.setHttpClient(mockHttpClient);
      await mockStorage.saveSession(
        accessToken: 'stale-access',
        refreshToken: 'valid-refresh',
      );
      await authService.initializeSession();

      final apiService = ApiService(authService: authService, client: mockHttpClient);
      final dashboardData = await apiService.fetchDashboardData();

      expect(dashboardData.totalPapers, equals(100));
      expect(apiCallCount, equals(2));
    });

    test('ApiService does not loop endlessly if retried call also returns 401', () async {
      int apiCallCount = 0;
      final mockHttpClient = MockClient((request) async {
        if (request.url.toString() == ApiConfig.authRefreshEndpoint) {
          return http.Response(
            jsonEncode({
              'access_token': 'new-access-but-revoked-user',
              'refresh_token': 'new-refresh',
              'token_type': 'bearer',
              'expires_in': 3600,
              'user': {'id': 1, 'email': 'revoked@univ.edu', 'is_active': true},
            }),
            200,
            headers: {'content-type': 'application/json'},
          );
        }

        if (request.url.toString() == ApiConfig.dashboardEndpoint) {
          apiCallCount++;
          // Both initial and retry return 401
          return http.Response(jsonEncode({'detail': 'User account deactivated'}), 401);
        }

        return http.Response('Not found', 404);
      });

      authService.setHttpClient(mockHttpClient);
      await mockStorage.saveSession(
        accessToken: 'stale-access',
        refreshToken: 'valid-refresh',
      );
      await authService.initializeSession();

      final apiService = ApiService(authService: authService, client: mockHttpClient);

      await expectLater(
        apiService.fetchDashboardData(),
        throwsA(isA<ApiException>().having((e) => e.statusCode, 'statusCode', 401)),
      );

      // Must only call twice: initial attempt + 1 retry, then stop!
      expect(apiCallCount, equals(2));
    });
  });

  group('AuthGate Startup UI Tests', () {
    testWidgets('11. AuthGate displays loading spinner during session verification', (WidgetTester tester) async {
      // Simulate delay in session reading
      authService.isLoadingNotifier.value = true;

      await tester.pumpWidget(const ResearchPaperApp());

      expect(find.byKey(const Key('auth_gate_loading')), findsOneWidget);
      expect(find.text('Verifying session...'), findsOneWidget);

      authService.isLoadingNotifier.value = false;
      authService.userNotifier.value = null;
      await tester.pumpAndSettle();

      expect(find.byKey(const Key('auth_gate_loading')), findsNothing);
      expect(find.byKey(const Key('login_submit_btn')), findsOneWidget);
    });

    testWidgets('12. AuthGate displays Connection Error screen with Retry on startup network failure', (WidgetTester tester) async {
      final expiredAccess = createTestJwt(expOffsetSeconds: -500);
      await mockStorage.saveSession(
        accessToken: expiredAccess,
        refreshToken: 'saved-token',
        user: User(id: 1, email: 'user@univ.edu', isActive: true),
      );

      final mockClient = MockClient((request) async {
        throw http.ClientException('Server is down');
      });
      authService.setHttpClient(mockClient);

      await authService.initializeSession();

      await tester.pumpWidget(const ResearchPaperApp());
      await tester.pumpAndSettle();

      expect(find.text('Connection Error'), findsOneWidget);
      expect(find.byKey(const Key('auth_gate_retry_btn')), findsOneWidget);
      expect(find.text('Retry Connection'), findsOneWidget);
      expect(find.textContaining('Your saved credentials are safe'), findsOneWidget);
    });
  });

  group('SecureSessionStorage Configuration & Interface Tests', () {
    test('13. SecureSessionStorage instantiates with default platform options conforming to ISessionStorage', () {
      final storage = SecureSessionStorage();
      expect(storage, isNotNull);
      expect(storage, isA<ISessionStorage>());
    });
  });
}
