# System Architecture & Technical Design

This document details the architecture, retrieval pipeline, data flow, and database models of the **Research Paper Discovery and Analysis System**.

---

## 1. High-Level Architecture Overview

The system is built as a decoupled, multi-tier research exploration platform consisting of:

1. **Frontend (Client Tier):** A cross-platform Flutter application (targeting Desktop, Web, and Mobile) utilizing Material 3, reactive state notifiers (`ValueNotifier`), and platform-level secure credential storage.
2. **Backend (Application Tier):** A high-performance FastAPI service coordinating input preprocessing, authentication, local hybrid retrieval, OpenAlex live queries, cross-source deduplication, reranking, and research insights.
3. **Database (Data Tier):** A MySQL relational database managing paper metadata, user accounts, rotated session families, and user-scoped query history via SQLAlchemy ORM.
4. **Retrieval & ML Tier:** A dual-engine local retrieval pipeline combining an inverted-index BM25 lexical engine and dense semantic vector search (`BAAI/bge-base-en-v1.5` embeddings via FAISS), fused using Reciprocal Rank Fusion (RRF) and scored with a Cross-Encoder Reranker (`BAAI/bge-reranker-base`).
5. **External Academic Services:** Integration with the **OpenAlex REST API** for live queries across global academic literature, with local memory caching.

```text
┌────────────────────────────────────────────────────────────────────────┐
│                        FLUTTER CLIENT TIER                             │
│   AuthGate ──► Login / Register View                                  │
│   Dashboard View (5 Tabs) ──► Search View (Dual Input: Title/Abstract) │
│   Results View (Provenance Badges) ──► Paper Details View (DOIs/URLs) │
│   SecureSessionStorage (EncryptedSharedPreferences / Keychain / DPAPI)  │
└───────────────────────────────────┬────────────────────────────────────┘
                                    │ HTTPS / REST (JSON)
                                    ▼
┌────────────────────────────────────────────────────────────────────────┐
│                        FASTAPI BACKEND TIER                            │
│  ┌───────────────────────┐  ┌──────────────────────────────────────┐  │
│  │     Auth Service      │  │        Input Processor Layer         │  │
│  │ Argon2id / JWT Tokens │  │   Single-line & Paragraph Cleaning   │  │
│  └───────────┬───────────┘  └──────────────────┬───────────────────┘  │
│              │                                 │                      │
│              │                     ┌───────────┴────────────┐         │
│              │                     │                        │         │
│              ▼                     ▼                        ▼         │
│  ┌───────────────────────┐ ┌───────────────┐  ┌─────────────────────┐ │
│  │   MySQL Database      │ │ Local Hybrid  │  │   OpenAlex Live     │ │
│  │ papers, users,        │ │ Retrieval     │  │   Works Client      │ │
│  │ user_sessions,        │ │ Service       │  │ (TTL In-Mem Cache)  │ │
│  │ search_history        │ └───────┬───────┘  └──────────┬──────────┘ │
│  └───────────────────────┘         │                     │            │
│                                    └──────────┬──────────┘            │
│                                               ▼                       │
│                                    ┌─────────────────────┐            │
│                                    │ Cross-Source        │            │
│                                    │ Deduplication       │            │
│                                    │ (DOI / arXiv / Title│            │
│                                    └──────────┬──────────┘            │
│                                               ▼                       │
│                                    ┌─────────────────────┐            │
│                                    │ Cross-Encoder       │            │
│                                    │ Reranker (BGE)      │            │
│                                    └─────────────────────┘            │
└────────────────────────────────────────────────────────────────────────┘
```

---

## 2. Retrieval Pipeline Architecture

The platform supports **4 distinct search modes** selectable by the user:

```text
User Query ──► Input Processor (Length validation, whitespace normalization)
                     │
     ┌───────────────┼───────────────────────┬────────────────────────┐
     ▼               ▼                       ▼                        ▼
[1. Lexical]   [2. Semantic]          [3. Hybrid]              [4. Federated]
  BM25 Engine    BGE Embeddings          BM25 + Dense FAISS       Local Hybrid + OpenAlex
  on Title &     (768-dim) on            Candidates Pool          Live Search
  Abstract       Normalized Text             │                        │
     │               │                   RRF Fusion                   │
     │               │                   (k=60)                   Deduplication
     │               │                       │                    (DOI/arXiv/Title)
     │               │                       │                        │
     │               │                       │                    BGE Cross-Encoder
     │               │                       │                    Reranker
     ▼               ▼                       ▼                        ▼
 Ranked Output   Ranked Output          Ranked Output            Ranked Output
```

### 1. Lexical Search (`mode: "lexical"`)
- Uses normalized term-frequency BM25 retrieval over paper titles, abstracts, and metadata.
- Operates on the local database corpus and assigns a normalized relevance score in `[0.0, 1.0]`.

### 2. Semantic Search (`mode: "semantic"`)
- Generates 768-dimensional dense embeddings for queries using `BAAI/bge-base-en-v1.5`.
- Applies the BGE instruction prefix: `"Represent this sentence for searching relevant passages: "`.
- Executes cosine similarity queries against precomputed embeddings in an inner-product FAISS index (`IndexFlatIP`).
- Returns semantic similarity scores.

### 3. Hybrid Search (`mode: "hybrid"`)
- Simultaneously queries both the BM25 lexical engine and the FAISS dense semantic engine.
- Retrieves a candidate pool of `k * multiplier` documents from each source.
- Fuses rankings using **Reciprocal Rank Fusion (RRF)**:
  $$\text{RRF Score}(d) = \sum_{m \in \{\text{lexical}, \text{semantic}\}} \frac{w_m}{k + \text{rank}_m(d)}$$
  where default $k = 60$, $w_{\text{lexical}} = 1.0$, and $w_{\text{semantic}} = 1.0$.
- Retains distinct ranks (`lexical_rank`, `semantic_rank`) and combined `hybrid_score`.

### 4. Federated Search (`mode: "federated"` or `/api/search/federated`)
- Executes local hybrid retrieval and concurrent OpenAlex live search queries.
- Combines candidates into a unified pool without inserting unvetted external papers into the local database.
- **Deduplication:**
  - Normalized DOI matching (e.g. `10.48550/arXiv.2301.00001`).
  - Canonical arXiv ID matching (e.g. `2301.00001`).
  - High-threshold normalized title similarity ($\ge 0.90$ Levenshtein ratio).
  - Merges duplicates into a single record with provenance `source: "both"`.
- **Cross-Encoder Reranking:**
  - Evaluates candidate `(query, text)` pairs using `BAAI/bge-reranker-base`.
  - Produces cross-encoder relevance scores in `[0.0, 1.0]` across both local and live external candidates.

---

## 3. Database Schema & Entities

The relational database is implemented in MySQL 8.0+ using SQLAlchemy 2.0 ORM.

### Tables

```text
 ┌──────────────────────────────────────┐        ┌──────────────────────────────────────┐
 │                users                 │        │            user_sessions             │
 ├──────────────────────────────────────┤        ├──────────────────────────────────────┤
 │ id: INT PK AUTO_INCREMENT            │◄───┐   │ id: INT PK AUTO_INCREMENT            │
 │ email: VARCHAR(255) UNIQUE           │    └───┤ user_id: INT FK (CASCADE)            │
 │ password_hash: VARCHAR(255)          │        │ token_hash: VARCHAR(64) UNIQUE       │
 │ full_name: VARCHAR(255) NULL         │        │ family_id: VARCHAR(64) INDEX         │
 │ is_active: BOOLEAN                   │        │ expires_at: DATETIME INDEX           │
 │ created_at: DATETIME                 │        │ is_revoked: BOOLEAN                  │
 │ updated_at: DATETIME                 │        │ created_at: DATETIME                 │
 └──────────────────┬───────────────────┘        └──────────────────────────────────────┘
                    │
                    │                            ┌──────────────────────────────────────┐
                    │                            │                papers                │
                    │                            ├──────────────────────────────────────┤
                    │                            │ id: INT PK AUTO_INCREMENT            │
                    │                            │ source: VARCHAR(50) DEFAULT 'arXiv'  │
                    │                            │ external_id: VARCHAR(100) NULL       │
                    │                            │ title: TEXT NOT NULL                 │
                    │                            │ authors: TEXT NULL                   │
                    │                            │ abstract: TEXT NULL                  │
                    │                            │ publication_year: INT NULL           │
                    │                            │ venue: VARCHAR(255) NULL             │
                    │                            │ doi: VARCHAR(255) NULL               │
                    │                            │ url: TEXT NULL                       │
                    │                            │ keywords: TEXT NULL                  │
                    │                            │ created_at: DATETIME                 │
                    │                            │ UNIQUE(source, external_id)          │
                    │                            └──────────────────────────────────────┘
                    ▼
 ┌──────────────────────────────────────┐
 │            search_history            │
 ├──────────────────────────────────────┤
 │ id: INT PK AUTO_INCREMENT            │
 │ user_id: INT FK (CASCADE)            │
 │ query: VARCHAR(500) NOT NULL         │
 │ searched_at: DATETIME                │
 └──────────────────────────────────────┘
```

---

## 4. Security & Authentication Architecture

1. **Password Hashing:** Passwords are hashed using the state-of-the-art **Argon2id** algorithm (`argon2-cffi`) with secure salt generation. Plain-text passwords are never stored or logged.
2. **JWT Access Tokens:** Short-lived JSON Web Tokens (default expiry: 15 minutes) signed with HMAC-SHA256 (`HS256`) using `JWT_SECRET_KEY`.
3. **Refresh Tokens with Rotation & Reuse Detection:**
   - Cryptographically random 64-character hex refresh tokens (default expiry: 7 days).
   - Saved in the database as SHA-256 hashes (`token_hash`).
   - Grouped into cryptographic **token families** (`family_id`).
   - When a refresh token is used, it is revoked and replaced with a new pair.
   - If a revoked refresh token is presented again (indicating token theft or replay), **all sessions in the entire family are immediately revoked** to protect the account.
4. **Client Session Storage:**
   - Tokens are stored locally using `flutter_secure_storage`.
   - Android: `EncryptedSharedPreferences` backed by Android Keystore.
   - iOS / macOS: OS Keychain (`first_unlock` accessibility).
   - Windows: Data Protection API (DPAPI).
   - Linux: `libsecret` keyring service.
   - Web: Secure encrypted browser vault.
5. **In-Flight Refresh Coordination:**
   - Client-side `AuthService` manages a shared in-flight refresh mutex (`_inFlightRefresh`).
   - If multiple parallel API calls receive HTTP 401 simultaneously, only one refresh request is dispatched to the backend. All waiting callers await the same rotation result, preventing accidental family invalidation.
