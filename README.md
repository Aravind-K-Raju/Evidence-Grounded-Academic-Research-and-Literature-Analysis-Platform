# Research Paper Discovery and Analysis System

[![FastAPI](https://img.shields.io/badge/FastAPI-0.110+-009688.svg?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com)
[![Flutter](https://img.shields.io/badge/Flutter-3.32+-02569B.svg?logo=flutter&logoColor=white)](https://flutter.dev)
[![MySQL](https://img.shields.io/badge/MySQL-8.0+-4479A1.svg?logo=mysql&logoColor=white)](https://www.mysql.com)
[![Python](https://img.shields.io/badge/Python-3.10%20|%203.11%20|%203.12-3776AB.svg?logo=python&logoColor=white)](https://www.python.org)
[![License](https://img.shields.io/badge/License-Academic%20Project-blue.svg)](#)

A modern full-stack academic literature exploration platform combining **local hybrid retrieval** (BM25 lexical + dense BGE vector search via FAISS), **live federated search** with OpenAlex, cross-source deduplication, cross-encoder reranking, and a descriptive **Research Insights** dashboard.

---

## Table of Contents
- [1. Project Overview](#1-project-overview)
- [2. System Architecture](#2-system-architecture)
- [3. Feature Matrix](#3-feature-matrix)
- [4. Technology Stack](#4-technology-stack)
- [5. Repository Structure](#5-repository-structure)
- [6. Prerequisites](#6-prerequisites)
- [7. Environment Configuration](#7-environment-configuration)
- [8. Quickstart & Installation](#8-quickstart--installation)
- [9. REST API Reference](#9-rest-api-reference)
- [10. Authentication & Session Persistence](#10-authentication--session-persistence)
- [11. Retrieval Pipeline & Research Insights](#11-retrieval-pipeline--research-insights)
- [12. Testing & Quality Assurance](#12-testing--quality-assurance)
- [13. Known Limitations & Roadmap](#13-known-limitations--roadmap)
- [14. Technical Documentation Links](#14-technical-documentation-links)

---

## 1. Project Overview

### 1.1 Purpose
The **Research Paper Discovery and Analysis System** addresses common challenges in academic literature exploration:
- **Vocabulary mismatch & query phrasing:** Solved by pairing inverted-index lexical search (BM25) with semantic dense representation models (`BAAI/bge-base-en-v1.5`).
- **Corpus isolation vs. freshness:** Balances high-speed curated local paper retrieval with live global academic literature fetched on-demand from **OpenAlex**.
- **Result fragmentation:** Deduplicates papers across local and external sources using normalized DOIs, arXiv identifiers, and high-threshold title similarity, unified by a neural cross-encoder reranker.
- **Synthesizing landscape trends:** Provides exploratory, metadata-grounded analytical summaries of publication trends, candidate research gaps, and technological frameworks.

### 1.2 Target Users & Primary Workflows
- **Academic Researchers & Students:** Discover relevant literature using either concise search terms or complete abstract-length research problem statements.
- **Literature Reviewers:** Review publication trends over time, inspect author-declared limitations, and explore candidate research gaps.
- **Domain Analysts:** Inspect technology adoption and methodology frequencies across computer science and related disciplines.

### 1.3 Current Phase 1 Capabilities
- Full user registration, login, logout, and token-family rotation.
- Platform-encrypted session persistence with silent restoration on startup.
- 4 search modes: Lexical (BM25), Semantic (BGE Dense + FAISS), Hybrid (RRF Fusion), and Federated (Local + OpenAlex Live).
- Safe DOI normalization and validated external paper link launching.
- 5-tab Research Insights dashboard grounded in local corpus metadata and abstracts.

### 1.4 Explicit Phase 1 Limitations
- **Corpus Scope:** The local database contains a curated subset of research papers; it does not encompass all published scientific literature.
- **Abstract & Metadata Analysis Only:** Insights and candidate research gaps are heuristic extractions from abstracts and metadata; full-text PDF parsing and automated proof of novel gaps are not part of Phase 1.
- **Research Insights UI:** The current dashboard provides a functional Material 3 interface; comprehensive visual chart enhancements are slated for subsequent UI refinement.

---

## 2. System Architecture

The application is structured into clearly separated tiers:

```text
 ┌────────────────────────────────────────────────────────┐
 │                    FLUTTER FRONTEND                    │
 │  • AuthGate & Startup Session Restoration              │
 │  • Material 3 UI: Dashboard, Search, Results, Details  │
 │  • Platform Secure Storage (DPAPI, Keychain, Keystore) │
 └───────────────────────────┬────────────────────────────┘
                             │ HTTPS / JSON REST API
                             ▼
 ┌────────────────────────────────────────────────────────┐
 │                    FASTAPI BACKEND                     │
 │  • Argon2id Hashing & JWT Token Family Lifecycle       │
 │  • Input Processor (Single-line & Paragraph Cleaning)  │
 │  • Search Controller & Mode Router                     │
 └─────────────┬────────────────────────────┬─────────────┘
               │                            │
      Local Hybrid Pipeline        Federated Search Pipeline
               │                            │
 ┌─────────────▼─────────────┐   ┌──────────▼─────────────┐
 │    LOCAL RETRIEVAL TIER   │   │     OPENALEX CLIENT    │
 │  • BM25 Lexical Engine    │   │  • Live Works API      │
 │  • BGE Dense (768-dim)    │   │  • In-Memory TTL Cache │
 │  • FAISS Vector Index     │   └──────────┬─────────────┘
 │  • Reciprocal Rank Fusion │              │
 └─────────────┬─────────────┘              │
               │                            │
               └──────────────┬─────────────┘
                              ▼
               ┌─────────────────────────────┐
               │    CROSS-CORPUS DEDUP       │
               │  • Normalized DOI Matching  │
               │  • Canonical arXiv ID Match │
               │  • Title Levenshtein Ratio  │
               └──────────────┬──────────────┘
                              ▼
               ┌─────────────────────────────┐
               │    CROSS-ENCODER RERANKER   │
               │  • BAAI/bge-reranker-base   │
               └──────────────┬──────────────┘
                              ▼
               ┌─────────────────────────────┐
               │       MYSQL DATABASE        │
               │  papers, users, sessions,   │
               │  user_history               │
               └─────────────────────────────┘
```

> For deep architectural details, mathematical fusion formulations, and component breakdowns, see [docs/architecture.md](docs/architecture.md).

---

## 3. Feature Matrix

| Feature | Status | Details |
|---|---|---|
| **User Registration & Login** | Implemented | Argon2id password hashing, JWT access/refresh token generation. |
| **Token Family Rotation** | Implemented | Single-use refresh tokens; reuse detection revokes entire compromised session family. |
| **Secure Session Persistence** | Implemented | Token storage via `flutter_secure_storage`; startup silent restoration with 30s expiry buffer. |
| **Single-Flight Refresh Mutex** | Implemented | Prevents racing concurrent 401s from invalidating valid token families. |
| **Lexical Search (BM25)** | Implemented | Inverted-index keyword matching over paper titles and abstracts. |
| **Semantic Search (BGE Dense)** | Implemented | Dense query vectors (`BAAI/bge-base-en-v1.5`, 768-dim) over FAISS cosine index. |
| **Hybrid Search (RRF Fusion)** | Implemented | Reciprocal Rank Fusion ($k=60$) combining BM25 and semantic ranks. |
| **OpenAlex Live Search** | Implemented | Live academic literature query with in-memory TTL caching (1 hour). |
| **Federated Search & Deduplication** | Implemented | Combines local and OpenAlex results; deduplicates by DOI, arXiv ID, and title similarity. |
| **Cross-Encoder Reranking** | Implemented | `BAAI/bge-reranker-base` scores candidates from federated or hybrid candidate pools. |
| **Clickable External Links** | Implemented | Normalizes bare DOIs to `https://doi.org/...`, enforces safe schemes, opens external browser. |
| **Research Insights Dashboard** | Implemented | 5 tabs: Overview, Publication Trends, Candidate Gaps, Technologies, Limitations. |
| **User Search History** | Implemented | User-isolated query logs stored in database and rendered in personal dashboard. |
| **Full PDF Parsing & Ingestion** | Planned | Phase 2 roadmap item. |
| **Automated Gap Verification** | Planned | Phase 2 roadmap item. |

---

## 4. Technology Stack

### Backend
- **Framework:** FastAPI `^0.110.0`
- **ASGI Server:** Uvicorn (standard) `^0.28.0`
- **ORM & Database Client:** SQLAlchemy `^2.0.28`, PyMySQL `^1.1.0`
- **Validation:** Pydantic `^2.6.0`, Pydantic Settings `^2.2.0`
- **Security & Crypto:** Argon2-cffi `^23.1.0`, PyJWT `^2.8.0`, Cryptography `^42.0.0`
- **Machine Learning & NLP:** Sentence-Transformers `^2.6.0`, FAISS (CPU) `^1.8.0`
- **Models:**
  - Embedding: `BAAI/bge-base-en-v1.5` (768 dimensions)
  - Reranker: `BAAI/bge-reranker-base`
- **Testing:** pytest `^8.0.0`, HTTPX `^0.27.0`

### Frontend
- **Framework:** Flutter SDK `3.32+` (Dart `3.8+`)
- **Design System:** Material 3 with tailored color scheme and responsive layout
- **Secure Storage:** `flutter_secure_storage ^10.3.4` (DPAPI, Keychain, Keystore)
- **Networking:** `http ^1.2.1`
- **External Launcher:** `url_launcher ^6.3.0`
- **Internationalization:** `intl ^0.19.0`

### Database
- **Engine:** MySQL Server `8.0+`
- **Driver:** `mysql+pymysql`

---

## 5. Repository Structure

```text
.
├── README.md                           # Main project entry point (this file)
├── backend/                            # FastAPI backend application
│   ├── app/
│   │   ├── api/                        # Route controllers (auth, search, dashboard, papers)
│   │   ├── core/                       # Global configuration & environment loading
│   │   ├── database/                   # SQLAlchemy engine, session maker, base model
│   │   ├── models/                     # SQLAlchemy models (Paper, User, UserSession, SearchHistory)
│   │   ├── schemas/                    # Pydantic schemas (auth, search, federated, insights)
│   │   └── services/                   # Business logic, retrieval algorithms, OpenAlex client
│   ├── scripts/                        # Database setup, embedding generation, evaluation tools
│   ├── tests/                          # Backend pytest suite (17 focused test modules)
│   ├── init_db.py                      # Database schema and seed initialization script
│   ├── requirements.txt                # Python backend dependencies
│   ├── .env.example                    # Template for backend environment variables
│   └── .gitignore                      # Backend-specific ignore rules
├── database/
│   ├── schema.sql                      # Base DDL schema for papers and search history
│   └── seed_data.sql                   # Development paper metadata fixtures
├── data/
│   ├── processed/                      # Precomputed embeddings and FAISS index
│   └── raw/                            # Raw dataset files
├── docs/                               # Detailed technical documentation
│   ├── architecture.md                 # Deep-dive architecture and retrieval pipelines
│   ├── setup.md                        # Complete step-by-step installation instructions
│   ├── api.md                          # REST API specification with request/response schemas
│   └── testing.md                      # Test suite documentation and troubleshooting guide
└── frontend/                           # Flutter client application
    ├── lib/
    │   ├── config/                     # API endpoint configuration
    │   ├── models/                     # Dart models (Paper, User, SearchResult, Insights)
    │   ├── services/                   # ApiService, AuthService, SessionStorage abstraction
    │   ├── utils/                      # JWT parsing, URL launch security utilities
    │   ├── views/                      # UI Views: Dashboard, Search, Results, Details, Auth
    │   └── main.dart                   # Application entry point & AuthGate
    ├── test/                           # Flutter test suites
    │   ├── session_persistence_test.dart
    │   ├── external_links_test.dart
    │   └── widget_test.dart
    └── pubspec.yaml                    # Flutter dependencies and SDK constraints
```

---

## 6. Prerequisites

Ensure your environment satisfies the following requirements:
- **Python:** Version `3.10` to `3.12` (verified on `3.12.5`).
- **MySQL Server:** Version `8.0+` running on port `3306`.
- **Flutter SDK:** Version `3.32+` (with Dart `3.8+`).
- **Operating System:** Windows 10/11, macOS 12+, or Ubuntu 20.04+.

---

## 7. Environment Configuration

The backend is configured via an environment file at `backend/.env`.

1. Copy the example template:
   ```bash
   cp backend/.env.example backend/.env
   ```
2. Configure your parameters (never commit real credentials):

| Variable Name | Default / Example Value | Description |
|---|---|---|
| `DB_HOST` | `localhost` | MySQL server host address |
| `DB_PORT` | `3306` | MySQL server port |
| `DB_USER` | `root` | Database user |
| `DB_PASSWORD` | `your_mysql_password` | Database password |
| `DB_NAME` | `research_paper_system` | Target database name |
| `API_HOST` | `127.0.0.1` | FastAPI bind address |
| `API_PORT` | `8000` | FastAPI bind port |
| `JWT_SECRET_KEY` | `your_64_char_hex_secret` | HMAC-SHA256 secret key for signing access tokens |
| `JWT_ALGORITHM` | `HS256` | JWT signing algorithm |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | `15` | Expiry duration for access tokens |
| `REFRESH_TOKEN_EXPIRE_DAYS` | `7` | Expiry duration for refresh tokens |
| `OPENALEX_API_KEY` | `your_email_or_key` | Optional email/key for OpenAlex polite pool |
| `EMBEDDING_MODEL_NAME` | `BAAI/bge-base-en-v1.5` | HuggingFace embedding model identifier |
| `RERANKER_MODEL_NAME` | `BAAI/bge-reranker-base` | Cross-encoder reranker model identifier |

> For the complete list of environment variables, see [docs/setup.md](docs/setup.md).

---

## 8. Quickstart & Installation

### Step 1: Backend Setup
```bash
# 1. Create and activate a virtual environment
python -m venv .venv

# On Windows:
.\.venv\Scripts\Activate.ps1
# On Linux/macOS:
source .venv/bin/activate

# 2. Install backend dependencies
pip install -r backend/requirements.txt

# 3. Configure backend/.env
cp backend/.env.example backend/.env

# 4. Initialize database schema and fixtures
python backend/init_db.py
```

### Step 2: Start the FastAPI Backend
```powershell
# From project root in Windows PowerShell:
$env:PYTHONPATH="backend"
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```
*Or cross-platform:*
```bash
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload --app-dir backend
```
- API Base URL: `http://127.0.0.1:8000`
- Swagger UI: `http://127.0.0.1:8000/docs`

### Step 3: Start the Flutter Frontend
```bash
cd frontend
flutter pub get

# Launch on Chrome
flutter run -d chrome

# Or launch on Windows Desktop
flutter run -d windows
```

> **Target Device Note:** If running on an **Android Emulator**, edit `frontend/lib/config/api_config.dart` and change `baseUrl` to `http://10.0.2.2:8000`. For physical devices, use your computer's local network IP.

---

## 9. REST API Reference

| Endpoint | Method | Auth | Description |
|---|---|---|---|
| `/` | `GET` | Public | Service health & version info. |
| `/health` | `GET` | Public | Lightweight health check probe. |
| `/api/auth/register` | `POST` | Public | Register new user, creates session family, returns tokens. |
| `/api/auth/login` | `POST` | Public | Authenticates credentials, returns token pair. |
| `/api/auth/me` | `GET` | Bearer | Returns current authenticated user profile. |
| `/api/auth/refresh` | `POST` | Public | Rotates refresh token; revokes token family on reuse. |
| `/api/auth/logout` | `POST` | Optional | Revokes active refresh token session. |
| `/api/auth/logout-all` | `POST` | Bearer | Revokes all active sessions for the user. |
| `/api/search` | `POST` | Bearer | Searches local corpus (`mode`: `lexical`, `semantic`, `hybrid`). |
| `/api/search/live` | `POST` / `GET` | Optional | Queries OpenAlex live academic works API. |
| `/api/search/federated` | `POST` | Optional | Combines local hybrid + OpenAlex live with deduplication & reranking. |
| `/api/dashboard` | `GET` | Bearer | User-scoped dashboard metrics, paper counts, and recent query history. |
| `/api/dashboard/insights` | `GET` | Optional | Corpus-grounded trends, candidate gaps, and technology landscape. |
| `/api/papers/{id}` | `GET` | Bearer | Full metadata and abstract for a specific local paper. |

> Complete request and response JSON schemas are documented in [docs/api.md](docs/api.md).

---

## 10. Authentication & Session Persistence

The system uses an enterprise-grade authentication lifecycle designed to prevent credential theft and avoid session loss:

```text
App Launch ──► Read Secure Storage (DPAPI / Keychain / Keystore)
                     │
         ┌───────────┴───────────┐
         ▼                       ▼
    [Tokens Exist]          [No Tokens]
         │                       │
         ▼                       ▼
 Check Access Expiration     Route to LoginView
         │
    ┌────┴───────────────────────────┐
    ▼                                ▼
[Valid (> 30s left)]          [Expired / Near Expiry]
    │                                │
    ▼                                ▼
 Hydrate User State            Call /api/auth/refresh
 Navigate to Dashboard               │
                         ┌───────────┴───────────┐
                         ▼                       ▼
                    [Success 200]           [Failure 401]
                         │                       │
                         ▼                       ▼
                  Write Rotated Tokens     Clear Secure Storage
                  to Secure Storage        Route to LoginView
                  Navigate to Dashboard
```

- **Single-Flight Coordination:** The Flutter client's `AuthService` serializes concurrent 401s via an internal future (`_inFlightRefresh`), ensuring only one refresh call hits the backend.
- **Network Resiliency:** Network connection timeouts or socket errors do **not** clear saved tokens. A retry screen allows users to reconnect seamlessly.

---

## 11. Retrieval Pipeline & Research Insights

### Dual-Engine Local Retrieval
- **Lexical (BM25):** Fast inverted-index keyword scoring for exact terminology matches.
- **Dense Semantic (BGE):** Precomputed 768-dimensional embeddings generated with `BAAI/bge-base-en-v1.5`, indexed using FAISS `IndexFlatIP`.
- **Hybrid Fusion (RRF):** Fuses rankings using Reciprocal Rank Fusion ($k=60$) to provide balanced precision and recall.

### Federated Search & Cross-Source Deduplication
- Concurrently queries the local hybrid engine and the OpenAlex REST API.
- Normalizes DOIs and arXiv IDs to detect duplicates across corpora.
- Uses normalized string distance (Levenshtein ratio $\ge 0.90$) to catch minor title variations.
- Evaluates the deduplicated candidate pool with `BAAI/bge-reranker-base` to produce normalized cross-encoder relevance scores.

### Research Insights
- Generates descriptive analytics directly from the local paper corpus:
  - **Publication Trends:** Paper counts by year and topic.
  - **Candidate Research Gaps:** Heuristically extracted author limitation and future work statements.
  - **Technology Landscape:** Frequency analysis of common frameworks, datasets, and architectures.
  - **Cautionary Disclaimers:** Explicitly indicates findings are descriptive summaries of metadata/abstracts rather than proven novel research gaps.

---

## 12. Testing & Quality Assurance

### Run Frontend Tests
```bash
cd frontend
flutter test
```
*Current test suite: **61 passing tests***
- `test/session_persistence_test.dart` (15 tests): Secure storage, silent restoration, token rotation, network retry, concurrent 401 coordination.
- `test/external_links_test.dart` (13 tests): DOI normalization, URL validation, scheme protection, browser launch.
- `test/widget_test.dart` (33 tests): Component rendering, search modes, dashboard tabs, JSON deserialization.

### Run Backend Tests
```powershell
# From project root in Windows PowerShell:
$env:PYTHONPATH="backend"
python -m pytest backend/tests -v
```

> For test module breakdowns and troubleshooting steps, see [docs/testing.md](docs/testing.md).

---

## 13. Known Limitations & Roadmap

### Phase 1 Limitations
1. **Corpus Size:** Local retrieval is bounded by the size of the ingested database corpus.
2. **Abstract-Level Insights:** Insights are extracted from titles and abstracts; full-text PDF parsing is not performed.
3. **Candidate Gaps:** Gap suggestions are heuristic indicators of areas mentioned in author limitation statements, not independently verified research gaps.
4. **Platform Security Differences:** Desktop Linux requires `libsecret` for hardware-backed encryption; headless servers fall back to standard encryption vaults.

### Phase 2 Roadmap
- [ ] **Research Insights UI Redesign:** Modernize dashboard visualizations with interactive charts, timeline filtering, and citation heatmaps.
- [ ] **Full PDF Ingestion:** Automated PDF parsing, section extraction, and full-text embedding indexing.
- [ ] **Cross-Paper Knowledge Graphs:** Graph-based citation analysis and concept mapping.
- [ ] **Multi-Corpus Live Connectors:** Add PubMed, arXiv live API, and Semantic Scholar federated adapters.

---

## 14. Technical Documentation Links

- [System Architecture & Design (docs/architecture.md)](docs/architecture.md)
- [Setup & Environment Guide (docs/setup.md)](docs/setup.md)
- [REST API Reference (docs/api.md)](docs/api.md)
- [Testing & Troubleshooting Guide (docs/testing.md)](docs/testing.md)
