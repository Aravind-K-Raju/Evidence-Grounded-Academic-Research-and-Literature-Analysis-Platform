# Research Paper Discovery Client (Flutter Frontend)

Cross-platform frontend application for the **Research Paper Discovery and Analysis System**, built with Flutter and Material 3.

---

## 1. Overview & Capabilities

The Flutter frontend provides an interactive, research-focused user interface designed for literature search, analysis, and discovery:
- **Authentication & Security:** User registration, login, and secure session persistence using `flutter_secure_storage`.
- **Silent Session Restoration:** On app startup, `AuthGate` inspects platform-encrypted storage, validates token expiration with a 30-second leeway buffer, and automatically refreshes tokens if needed.
- **Search Modes:** Supports **Lexical (BM25)**, **Semantic (BGE Dense)**, **Hybrid (RRF Fusion)**, and **Federated (Local + OpenAlex Live)** retrieval.
- **Dual Input Processing:** Supports single-line keyword search and long-form research problem statement/paragraph input.
- **Provenance Badges:** Clear visual indicators for paper origin (`Local`, `OpenAlex`, or `Both`).
- **Safe External Links:** Validates DOIs and URLs, normalizes bare DOIs to `https://doi.org/...`, blocks unsafe schemes, and launches external browsers via `url_launcher`.
- **Research Insights Dashboard:** 5-tab exploratory analytics view covering Overview, Publication Trends, Candidate Gaps, Technologies, and Limitations.

---

## 2. Directory Layout

```text
frontend/
├── lib/
│   ├── config/
│   │   └── api_config.dart          # Centralized API endpoints & base URL
│   ├── models/
│   │   ├── dashboard_data.dart      # Dashboard metrics & search history models
│   │   ├── insights.dart            # Research Insights domain models
│   │   ├── paper.dart               # Paper metadata & provenance model
│   │   ├── search_result.dart       # Search request & response representations
│   │   └── user.dart                # User profile & auth token models
│   ├── services/
│   │   ├── api_service.dart         # HTTP client service with 401 refresh interception
│   │   ├── auth_service.dart        # Authentication, session init, and single-flight refresh
│   │   └── session_storage.dart     # ISessionStorage interface & SecureSessionStorage
│   ├── utils/
│   │   ├── jwt_util.dart            # Lightweight JWT parsing & expiration checker
│   │   └── url_launcher_util.dart   # Safe DOI normalization & browser launch utility
│   ├── views/
│   │   ├── widgets/                 # Reusable UI widgets (auth buttons, gap cards, etc.)
│   │   ├── dashboard_view.dart      # 5-tab Research Insights and metrics dashboard
│   │   ├── login_view.dart          # User authentication screen
│   │   ├── paper_details_view.dart  # Full paper metadata display with clickable DOI/URL
│   │   ├── register_view.dart       # New user account registration
│   │   ├── results_view.dart        # Ranked papers list with scores and provenance
│   │   └── search_view.dart         # Query input & 4-way retrieval mode selector
│   └── main.dart                    # Application entry point, AuthGate, and theme setup
├── test/
│   ├── external_links_test.dart     # DOI normalization and browser launch tests (13 tests)
│   ├── session_persistence_test.dart# Token storage, rotation, and startup tests (15 tests)
│   └── widget_test.dart             # UI widget and integration tests (33 tests)
└── pubspec.yaml                     # Dependencies and assets configuration
```

---

## 3. Configuration & Startup

### Step 1: Install Dependencies
```bash
flutter pub get
```

### Step 2: Configure API Base URL
The backend connection string is configured in `lib/config/api_config.dart`:
```dart
class ApiConfig {
  static const String baseUrl = 'http://127.0.0.1:8000';
  // ...
}
```

- **Desktop (Windows / macOS / Linux) & Web (Chrome):** `http://127.0.0.1:8000`
- **Android Emulator:** `http://10.0.2.2:8000` (maps to host localhost)
- **Physical Mobile Device:** `http://<YOUR_LAN_IP>:8000`

### Step 3: Run the Application
```bash
# Web
flutter run -d chrome

# Windows Desktop
flutter run -d windows

# macOS Desktop
flutter run -d macos
```

---

## 4. Running Tests

Run the complete test suite:
```bash
flutter test
```

Or run focused test files:
```bash
# Session persistence & refresh coordination
flutter test test/session_persistence_test.dart

# Safe DOI and external link launching
flutter test test/external_links_test.dart

# Widget and UI integration
flutter test test/widget_test.dart
```
