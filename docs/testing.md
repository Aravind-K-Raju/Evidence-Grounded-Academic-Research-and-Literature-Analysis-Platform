# Testing & Troubleshooting Guide

This guide details the test suites, execution commands, and troubleshooting procedures for both the backend and frontend components of the **Research Paper Discovery and Analysis System**.

---

## 1. Backend Testing (`pytest`)

The backend test suite is built on **pytest** and **httpx**, validating API endpoints, authentication security, retrieval algorithms, and external service mocks.

### 1.1 Running All Backend Tests

**On Windows (PowerShell):**
```powershell
$env:PYTHONPATH="backend"
python -m pytest backend/tests -v
```

**On Linux / macOS:**
```bash
PYTHONPATH=backend python -m pytest backend/tests -v
```

### 1.2 Inventory of Backend Test Suites

| Test Suite | File Path | Focus & Coverage |
|---|---|---|
| **API & Endpoints** | `backend/tests/test_api.py` | Route registration, status codes, input validations, and error handlers. |
| **Authentication & Sessions** | `backend/tests/test_auth.py` | Argon2id password hashing, JWT generation, token family rotation, and reuse detection. |
| **User Isolation** | `backend/tests/test_user_isolation.py` | Multi-tenant isolation ensuring users only see their own search history. |
| **BM25 Retrieval** | `backend/tests/test_bm25.py` | Term frequency weighting, length normalization, and lexical scoring. |
| **Semantic Retrieval** | `backend/tests/test_semantic_retrieval.py` | Dense vector queries, BGE prefix formatting, and cosine scoring. |
| **FAISS Index** | `backend/tests/test_faiss_index.py` | Flat inner product index building, serialization, and neighbor retrieval. |
| **Hybrid Retrieval** | `backend/tests/test_hybrid_retrieval.py` | Reciprocal Rank Fusion (RRF), candidate pool sizing, and rank preservation. |
| **Cross-Encoder Reranker** | `backend/tests/test_reranker.py` | Candidate reranking with `bge-reranker-base` and score normalization. |
| **OpenAlex Client & Cache** | `backend/tests/test_openalex_client.py`<br>`backend/tests/test_openalex_live_search.py` | OpenAlex API client, in-memory TTL caching, query parameter mapping, and HTTP error translation. |
| **Federated Search** | `backend/tests/test_federated_search.py` | Cross-source deduplication (DOI, arXiv ID, title similarity), provenance tagging, and error handling. |
| **Research Insights** | `backend/tests/test_insights.py` | Corpus analytics, publication trends, candidate gap extraction, and disclaimer grounding. |
| **End-to-End Acceptance** | `backend/tests/test_e2e_flow.py` | Multi-step user journey: registration, authentication, search, and paper detail retrieval. |

### 1.3 Running Specific Backend Tests
```bash
# Run authentication tests only
python -m pytest backend/tests/test_auth.py -v

# Run federated search tests only
python -m pytest backend/tests/test_federated_search.py -v
```

---

## 2. Frontend Testing (`flutter test`)

The Flutter client includes comprehensive unit, widget, and mock integration tests covering the complete user experience.

### 2.1 Running All Frontend Tests

From the `frontend/` directory:
```bash
cd frontend
flutter test
```

### 2.2 Inventory of Frontend Test Suites

| Test Suite | File Path | Coverage & Key Assertions |
|---|---|---|
| **Session Persistence** | `frontend/test/session_persistence_test.dart` | • Storage of encrypted tokens via `ISessionStorage`<br>• Silent session restoration on app startup<br>• Token refresh rotation and storage updating<br>• Session revocation on 401 expiration<br>• Network failure retry state (preserves saved credentials)<br>• Single-flight refresh mutex preventing concurrent 401 race conditions |
| **External Links & URLs** | `frontend/test/external_links_test.dart` | • Normalization of bare DOIs to `https://doi.org/...`<br>• Safe handling of existing DOI URLs<br>• Rejection of dangerous schemes (`javascript:`, `file:`)<br>• External browser launch verification<br>• Graceful error handling and SnackBar warnings |
| **Widget & Integration** | `frontend/test/widget_test.dart` | • `AuthGate` routing (Login vs. Dashboard)<br>• `SearchView` dual input modes and 4-way retrieval selector<br>• `ResultsView` ranking badges, provenance, and scores<br>• `PaperDetailsView` metadata display and DOI/URL actions<br>• `DashboardView` 5-tab navigation and Research Insights cards<br>• Model JSON serialization / deserialization |

### 2.3 Running Specific Frontend Tests
```bash
# Run session persistence suite only
flutter test test/session_persistence_test.dart

# Run external links suite only
flutter test test/external_links_test.dart

# Run widget and UI integration suite only
flutter test test/widget_test.dart
```

---

## 3. Practical Troubleshooting Guide

### 3.1 Database Connection Errors
- **Symptom:** `pymysql.err.OperationalError: (2003, "Can't connect to MySQL server")`
- **Cause:** MySQL server is not running or is listening on a different port.
- **Resolution:**
  1. Verify MySQL service status (`Get-Service MySQL*` on Windows or `sudo systemctl status mysql` on Linux).
  2. Verify port `3306` is open.
  3. Ensure credentials in `backend/.env` match your MySQL installation (`DB_USER`, `DB_PASSWORD`, `DB_PORT`).

### 3.2 Database Access Denied
- **Symptom:** `pymysql.err.OperationalError: (1045, "Access denied for user 'root'@'localhost'")`
- **Resolution:**
  1. Confirm your root password.
  2. Update `DB_PASSWORD=your_actual_password` in `backend/.env`.

### 3.3 Frontend Cannot Reach Backend
- **Symptom:** `SocketException: Connection refused` or network error screen during login/startup.
- **Resolution:**
  1. Confirm the FastAPI backend is running at `http://127.0.0.1:8000`.
  2. If running on an **Android Emulator**, ensure `frontend/lib/config/api_config.dart` uses `http://10.0.2.2:8000` instead of `127.0.0.1` (which refers to the emulator itself).
  3. If running on a **Physical Device**, ensure both your workstation and phone are on the same Wi-Fi network and configure `api_config.dart` with your machine's LAN IP.

### 3.4 OpenAlex Rate Limiting or Timeouts
- **Symptom:** HTTP 429 Too Many Requests or HTTP 504 Gateway Timeout during live/federated search.
- **Resolution:**
  1. Add an email address or API key to `OPENALEX_API_KEY` in `backend/.env`. OpenAlex provides faster rate limits and access to the polite pool when an email is specified.
  2. Cached queries will continue to serve without external requests (`OPENALEX_CACHE_TTL_SECONDS=3600`).

### 3.5 Missing Embedding or FAISS Index Files
- **Symptom:** `FileNotFoundError: data/processed/paper_embeddings.faiss`
- **Resolution:**
  Run the embedding generation and FAISS indexing pipeline:
  ```bash
  python backend/scripts/generate_embeddings.py
  python backend/scripts/build_faiss_index.py
  ```

### 3.6 Secure Storage on Desktop Platforms
- **Symptom:** `flutter_secure_storage` throws exceptions on Linux.
- **Resolution:**
  Linux requires `libsecret-1-dev` for credential encryption:
  ```bash
  sudo apt-get install libsecret-1-dev
  ```
