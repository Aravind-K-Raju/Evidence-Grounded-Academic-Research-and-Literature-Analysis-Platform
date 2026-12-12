# Research Paper Discovery Backend (FastAPI)

FastAPI application providing authentication, local hybrid retrieval (BM25 + BGE Dense + FAISS + RRF), live OpenAlex academic search, cross-corpus deduplication, cross-encoder reranking, and Research Insights for the **Research Paper Discovery and Analysis System**.

---

## 1. Overview & Capabilities

- **Authentication Service:** Argon2id password hashing, JWT access token issuance (15-min expiry), cryptographically random refresh tokens (7-day expiry) with single-use rotation and token-family reuse revocation.
- **Search Router:**
  - `POST /api/search`: Local corpus retrieval in `lexical`, `semantic`, or `hybrid` mode.
  - `POST /api/search/live` & `GET /api/search/live`: Live OpenAlex academic works query with in-memory TTL caching (1 hour).
  - `POST /api/search/federated`: Unified search combining local hybrid retrieval and OpenAlex live search with DOI, arXiv ID, and title similarity deduplication, evaluated by a cross-encoder reranker.
- **Dashboard & Insights Router:**
  - `GET /api/dashboard`: User-specific metrics, total paper counts, and recent query history.
  - `GET /api/dashboard/insights`: Descriptive, corpus-grounded publication trends, candidate research gaps, and technological landscape summaries.
- **Papers Router:**
  - `GET /api/papers/{id}`: Detailed metadata and abstract for a local corpus paper.

---

## 2. Directory Layout

```text
backend/
├── app/
│   ├── api/
│   │   ├── auth.py                  # User registration, login, refresh, logout
│   │   ├── dashboard.py             # User dashboard & Research Insights
│   │   ├── deps.py                  # FastAPI dependency injections (current user, DB session)
│   │   ├── papers.py                # Paper details endpoint
│   │   └── search.py                # Local, live, and federated search endpoints
│   ├── core/
│   │   └── config.py                # Environment variables, model names, paths
│   ├── database/
│   │   └── connection.py            # SQLAlchemy engine, session maker, base model
│   ├── models/
│   │   ├── paper.py                 # Paper & SearchHistory SQLAlchemy ORM models
│   │   └── user.py                  # User & UserSession SQLAlchemy ORM models
│   ├── schemas/
│   │   ├── auth.py                  # Pydantic schemas for authentication
│   │   ├── federated.py             # Schemas for federated search and provenance
│   │   ├── insights.py              # Schemas for Research Insights analytics
│   │   ├── openalex.py              # Schemas for live OpenAlex responses
│   │   ├── paper.py                 # Paper entity response schemas
│   │   └── search.py                # Search request and response schemas
│   ├── services/
│   │   ├── auth/                    # Argon2 hashing, JWT generation, session manager
│   │   ├── corpus_embeddings.py     # Sentence-Transformers embedding computation
│   │   ├── faiss_index.py           # FAISS index wrapper (FlatIP cosine similarity)
│   │   ├── federated_deduplication.py# Multi-criteria cross-source deduplication
│   │   ├── federated_search_service.py # Federated search pipeline coordinator
│   │   ├── hybrid_retrieval.py      # Reciprocal Rank Fusion (RRF) engine
│   │   ├── input_processor.py       # Single-line and paragraph text normalization
│   │   ├── insight_service.py       # Corpus-grounded analytics generator
│   │   ├── openalex_cache.py        # In-memory TTL cache for external queries
│   │   ├── openalex_service.py      # HTTP client for OpenAlex REST API
│   │   ├── paper_service.py         # Paper repository and database query service
│   │   ├── reranker.py              # Cross-encoder neural reranker (bge-reranker-base)
│   │   ├── retrieval.py             # BM25 lexical retrieval engine
│   │   └── semantic_retrieval.py    # Dense semantic search coordinator
│   └── main.py                      # FastAPI application, CORS middleware, lifespan
├── scripts/                         # Database initialization and evaluation scripts
├── tests/                           # 17 focused pytest test modules
├── init_db.py                       # Safe database setup and fixture seeding script
├── requirements.txt                 # Backend Python dependencies
├── .env.example                     # Environment template
└── .gitignore                       # Backend git ignore rules
```

---

## 3. Setup & Execution

### Step 1: Install Dependencies
From the project root:
```bash
pip install -r backend/requirements.txt
```

### Step 2: Configure Environment
Copy `backend/.env.example` to `backend/.env` and configure your MySQL credentials and JWT secret.

### Step 3: Initialize Database
```bash
python backend/init_db.py
```

### Step 4: Start the Server
**Windows (PowerShell):**
```powershell
$env:PYTHONPATH="backend"
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```
**Cross-Platform:**
```bash
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload --app-dir backend
```

- API Base URL: `http://127.0.0.1:8000`
- Interactive OpenAPI Docs: `http://127.0.0.1:8000/docs`

---

## 4. Running Backend Tests

```powershell
# From project root in Windows PowerShell:
$env:PYTHONPATH="backend"
python -m pytest backend/tests -v
```
