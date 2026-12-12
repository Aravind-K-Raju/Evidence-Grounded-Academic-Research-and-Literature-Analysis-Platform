# REST API Reference Documentation

This document describes the API endpoints provided by the **Research Paper Discovery and Analysis System** backend (`app.main:app`), including route paths, HTTP methods, authentication requirements, and payload examples.

All endpoints return JSON responses. Interactive OpenAPI documentation is accessible at `http://127.0.0.1:8000/docs` when the backend is running.

---

## 1. Authentication Endpoints (`/api/auth`)

### 1.1 Register User Account
- **Method / Path:** `POST /api/auth/register`
- **Authentication:** None (Public)
- **Status Code:** `201 Created`
- **Description:** Creates a new user profile with Argon2id password hashing and returns an initial access/refresh token pair.

**Request Payload:**
```json
{
  "email": "researcher@example.edu",
  "password": "SecurePassword123!",
  "full_name": "Jane Doe"
}
```

**Response Payload:**
```json
{
  "access_token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...",
  "refresh_token": "a1b2c3d4e5f6...",
  "token_type": "bearer",
  "expires_in": 900,
  "user": {
    "id": 1,
    "email": "researcher@example.edu",
    "full_name": "Jane Doe",
    "is_active": true,
    "created_at": "2026-10-24T10:00:00Z"
  }
}
```

---

### 1.2 User Login
- **Method / Path:** `POST /api/auth/login`
- **Authentication:** None (Public)
- **Status Code:** `200 OK`
- **Description:** Authenticates with email and password, creating a new session family and returning a token pair.

**Request Payload:**
```json
{
  "email": "researcher@example.edu",
  "password": "SecurePassword123!"
}
```

---

### 1.3 Get Current User Profile
- **Method / Path:** `GET /api/auth/me`
- **Authentication:** Required (`Bearer <access_token>`)
- **Status Code:** `200 OK`
- **Description:** Retrieves profile information for the authenticated user.

**Response Payload:**
```json
{
  "id": 1,
  "email": "researcher@example.edu",
  "full_name": "Jane Doe",
  "is_active": true,
  "created_at": "2026-10-24T10:00:00Z"
}
```

---

### 1.4 Refresh Token Pair
- **Method / Path:** `POST /api/auth/refresh`
- **Authentication:** None (Payload contains raw refresh token)
- **Status Code:** `200 OK`
- **Description:** Exchanges a valid refresh token for a new access token and a freshly rotated refresh token. Revokes the consumed refresh token. If a previously consumed or revoked token is reused, all sessions in that family are immediately revoked.

**Request Payload:**
```json
{
  "refresh_token": "a1b2c3d4e5f6..."
}
```

**Response Payload:**
```json
{
  "access_token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...",
  "refresh_token": "f7e8d9c0b1a2...",
  "token_type": "bearer",
  "expires_in": 900,
  "user": {
    "id": 1,
    "email": "researcher@example.edu",
    "full_name": "Jane Doe",
    "is_active": true,
    "created_at": "2026-10-24T10:00:00Z"
  }
}
```

---

### 1.5 User Logout
- **Method / Path:** `POST /api/auth/logout`
- **Authentication:** Optional / Public (revokes by token hash)
- **Status Code:** `200 OK`
- **Description:** Revokes the specific refresh token session in the database.

**Request Payload:**
```json
{
  "refresh_token": "a1b2c3d4e5f6..."
}
```

**Response Payload:**
```json
{
  "message": "Logged out successfully"
}
```

---

### 1.6 Revoke All Sessions
- **Method / Path:** `POST /api/auth/logout-all`
- **Authentication:** Required (`Bearer <access_token>`)
- **Status Code:** `200 OK`
- **Description:** Revokes all active refresh-token sessions across all devices for the authenticated user.

---

## 2. Search Endpoints (`/api/search`)

### 2.1 Local Paper Search
- **Method / Path:** `POST /api/search`
- **Authentication:** Required (`Bearer <access_token>`)
- **Status Code:** `200 OK`
- **Description:** Searches the local database corpus using lexical BM25, dense semantic BGE/FAISS, or hybrid RRF retrieval. Records query in user's personal search history.

**Request Payload:**
```json
{
  "query": "transformer attention mechanisms in computer vision",
  "mode": "hybrid",
  "top_k": 5,
  "input_type": "single_line"
}
```

*Supported `mode` values:* `"lexical"`, `"semantic"`, `"hybrid"`  
*Supported `input_type` values:* `"single_line"`, `"paragraph"`

**Response Payload:**
```json
{
  "query": "transformer attention mechanisms in computer vision",
  "input_type": "single_line",
  "mode": "hybrid",
  "result_count": 1,
  "top_k": 5,
  "papers": [
    {
      "id": 42,
      "title": "Vision Transformers: A Survey",
      "authors": "Alex Smith, Marie Curie",
      "abstract": "This paper reviews self-attention mechanisms applied to computer vision tasks...",
      "publication_year": 2023,
      "venue": "IEEE TPAMI",
      "doi": "10.1109/TPAMI.2023.123456",
      "url": "https://doi.org/10.1109/TPAMI.2023.123456",
      "keywords": "computer vision, transformers, attention",
      "score": 0.0328,
      "semantic_score": 0.8451,
      "hybrid_score": 0.0328,
      "lexical_rank": 1,
      "semantic_rank": 2,
      "source": "arXiv",
      "external_id": "2301.12345"
    }
  ]
}
```

---

### 2.2 Live OpenAlex Search (POST)
- **Method / Path:** `POST /api/search/live`
- **Authentication:** Optional (`Bearer <access_token>` supported)
- **Status Code:** `200 OK`
- **Description:** Live search across global academic literature via the OpenAlex REST API. Returns normalized metadata and abstracts. Results are cached in memory (1 hour TTL) and are not stored in MySQL.

**Request Payload:**
```json
{
  "query": "graph neural networks drug discovery",
  "limit": 10
}
```

---

### 2.3 Live OpenAlex Search (GET)
- **Method / Path:** `GET /api/search/live?query=...&limit=...`
- **Authentication:** Optional
- **Query Parameters:**
  - `query` (string, required, 1-5000 characters)
  - `limit` (integer, optional, default: 10, min: 1, max: 50)
- **Status Code:** `200 OK`

---

### 2.4 Federated Paper Search
- **Method / Path:** `POST /api/search/federated`
- **Authentication:** Optional (Automatically logs query in user history if authenticated)
- **Status Code:** `200 OK`
- **Description:** Unifies local hybrid retrieval with live OpenAlex academic results. Performs cross-corpus deduplication on DOIs, arXiv IDs, and titles ($\ge 0.90$ similarity), followed by cross-encoder reranking (`BAAI/bge-reranker-base`).

**Request Payload:**
```json
{
  "query": "reinforcement learning from human feedback",
  "limit": 10
}
```

**Response Payload:**
```json
{
  "query": "reinforcement learning from human feedback",
  "mode": "federated",
  "result_count": 2,
  "limit": 10,
  "sources_queried": ["local_hybrid", "openalex_live"],
  "sources_failed": [],
  "papers": [
    {
      "id": 101,
      "title": "Training language models to follow instructions with human feedback",
      "authors": "Long Ouyang, Jeff Wu, et al.",
      "abstract": "Making language models bigger does not inherently make them better at following user intent...",
      "publication_year": 2022,
      "venue": "NeurIPS",
      "doi": "10.48550/arXiv.2203.02155",
      "url": "https://arxiv.org/abs/2203.02155",
      "keywords": "RLHF, language models",
      "source": "both",
      "provenance": "both",
      "local_id": 12,
      "external_id": "https://openalex.org/W4212345678",
      "reranker_score": 0.9412
    }
  ]
}
```

---

## 3. Dashboard & Insights Endpoints (`/api/dashboard`)

### 3.1 User Dashboard Summary
- **Method / Path:** `GET /api/dashboard`
- **Authentication:** Required (`Bearer <access_token>`)
- **Status Code:** `200 OK`
- **Description:** Retrieves user-specific metrics including total paper corpus count, personal search query count, user's 5 most recent queries, and overview metrics.

**Response Payload:**
```json
{
  "total_papers": 1500,
  "total_searches": 24,
  "recent_searches": [
    {
      "id": 89,
      "query": "contrastive learning self-supervised",
      "searched_at": "2026-10-24T09:45:00Z"
    }
  ],
  "insights": {
    "publication_trends": [...],
    "candidate_gaps": [...]
  }
}
```

---

### 3.2 Research Insights
- **Method / Path:** `GET /api/dashboard/insights`
- **Authentication:** Optional
- **Query Parameters:**
  - `force_refresh` (boolean, default: `false`): Bypasses cached aggregation to recalculate statistics directly from the database.
- **Status Code:** `200 OK`
- **Description:** Returns corpus-grounded exploratory insights:
  - **Publication Trends:** Counts grouped by publication year and category.
  - **Candidate Research Gaps:** Abstract-derived candidate open questions with confidence indicators and excerpt citations.
  - **Technology Landscape:** Commonly identified tools, frameworks, and architectures across the corpus.
  - **Corpus Limitations:** Documented limitations and cautionary disclaimers.

> [!NOTE]
> Research Insights represent descriptive, exploratory analysis of local corpus metadata and abstracts. Candidate gaps are heuristic extractions from author limitation statements, not validated proofs of novel research voids.

---

## 4. Paper Details Endpoint (`/api/papers`)

### 4.1 Get Full Paper Details
- **Method / Path:** `GET /api/papers/{paper_id}`
- **Authentication:** Required (`Bearer <access_token>`)
- **Path Parameters:**
  - `paper_id` (integer, required, positive ID)
- **Status Code:** `200 OK` (or `404 Not Found`)
- **Description:** Returns complete metadata and abstract for a local corpus paper.

---

## 5. System Health Endpoints

- `GET /` — Returns service metadata, name, and version (`0.1.0`).
- `GET /health` — Returns `{"status": "healthy"}` for load balancer / container health probes.
