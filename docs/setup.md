# Environment Setup & Installation Guide

This guide provides step-by-step instructions for configuring, initializing, and running the **Research Paper Discovery and Analysis System** across the backend and frontend.

---

## 1. Prerequisites

Verify that the following tools are installed on your workstation:

| Component | Verified Version | Notes |
|---|---|---|
| **Python** | 3.10 – 3.12 (verified on 3.12.5) | Required for FastAPI backend and ML embeddings. |
| **MySQL Server** | 8.0+ | Relational store for paper corpus, user accounts, and sessions. |
| **Flutter SDK** | 3.32+ (Dart 3.8+) | Required to build and run the frontend client. |
| **Git** | 2.x+ | Version control. |
| **C++ Build Tools** | Visual Studio Build Tools / GCC | Required by `argon2-cffi` and `faiss-cpu` during pip build if wheels are not cached. |

---

## 2. Backend Setup

### Step 2.1: Create and Activate Python Virtual Environment

From the project root:

**On Windows (PowerShell):**
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

**On Linux / macOS (Bash):**
```bash
python3 -m venv .venv
source .venv/bin/activate
```

### Step 2.2: Install Backend Dependencies

Install the verified dependencies from `backend/requirements.txt`:
```bash
pip install --upgrade pip
pip install -r backend/requirements.txt
```

### Step 2.3: Configure Environment Variables

Create your local `.env` configuration file inside the `backend/` directory by copying the example template:

**On Windows (PowerShell):**
```powershell
Copy-Item backend\.env.example backend\.env
```

**On Linux / macOS:**
```bash
cp backend/.env.example backend/.env
```

Open `backend/.env` and update the parameters for your local environment:

```ini
# Database Connection Settings
DB_HOST=localhost
DB_PORT=3306
DB_USER=root
DB_PASSWORD=your_mysql_password_here
DB_NAME=research_paper_system

# Server Configuration
API_HOST=127.0.0.1
API_PORT=8000

# Authentication & Security
# Generate a secure 64-char hex secret (e.g., via: python -c "import secrets; print(secrets.token_hex(32))")
JWT_SECRET_KEY=your_jwt_secret_key_here
JWT_ALGORITHM=HS256
ACCESS_TOKEN_EXPIRE_MINUTES=15
REFRESH_TOKEN_EXPIRE_DAYS=7

# External Academic API (OpenAlex)
# Optional: providing an email or API key unlocks faster rate limits and higher quotas
OPENALEX_API_KEY=your_openalex_api_key_or_email_here
OPENALEX_BASE_URL=https://api.openalex.org
OPENALEX_DEFAULT_LIMIT=10
OPENALEX_MAX_LIMIT=50
OPENALEX_TIMEOUT=15
OPENALEX_CACHE_TTL_SECONDS=3600
OPENALEX_CACHE_MAX_ENTRIES=200

# Semantic & Reranking Models (Defaults download automatically from HuggingFace on first use)
EMBEDDING_MODEL_NAME=BAAI/bge-base-en-v1.5
EMBEDDING_DIM=768
EMBEDDING_BATCH_SIZE=32
RERANKER_MODEL_NAME=BAAI/bge-reranker-base
RERANKER_POOL_SIZE=30
RERANKER_BATCH_SIZE=16
RETRIEVAL_DEVICE=auto

# Hybrid Fusion & Candidate Pool
RRF_K=60
RRF_LEXICAL_WEIGHT=1.0
RRF_SEMANTIC_WEIGHT=1.0
MIN_CANDIDATE_POOL_SIZE=20
CANDIDATE_POOL_MULTIPLIER=4
FEDERATED_CANDIDATE_POOL=20
```

> [!WARNING]
> Never commit `backend/.env` or expose real passwords and secrets. `backend/.env` is ignored by `.gitignore`.

---

## 3. Database Initialization

Ensure that your MySQL server is running on the configured port (default: 3306).

Execute the verified database setup script from the project root:
```bash
python backend/init_db.py
```

This script:
1. Connects to MySQL and creates the `research_paper_system` database if it does not exist.
2. Applies the table schemas defined in `database/schema.sql` (`papers` and `search_history`).
3. Ensures all required columns and constraints (such as `source`, `external_id`, and `uq_source_external_id`) exist.
4. Checks if the `papers` table is empty. If empty, it automatically seeds initial paper metadata from `database/seed_data.sql`.
5. Initializes user authentication tables (`users` and `user_sessions`) via SQLAlchemy.

---

## 4. Semantic Embeddings & FAISS Index (Optional / Rebuilding)

The project includes pre-built metadata and FAISS index files in `data/processed/`. If you ingest new papers and need to regenerate embeddings and rebuild the FAISS vector index, run:

```bash
# 1. Generate dense embeddings for corpus
python backend/scripts/generate_embeddings.py

# 2. Build normalized FAISS cosine index
python backend/scripts/build_faiss_index.py
```

---

## 5. Starting the FastAPI Backend

Start the development server with hot-reload enabled.

**On Windows (PowerShell):**
```powershell
$env:PYTHONPATH="backend"
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

**Alternative command (Cross-Platform):**
```bash
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload --app-dir backend
```

Once running:
- **API Base URL:** `http://127.0.0.1:8000`
- **Interactive OpenAPI Documentation (Swagger UI):** `http://127.0.0.1:8000/docs`
- **Alternative Documentation (ReDoc):** `http://127.0.0.1:8000/redoc`
- **Health Check Endpoint:** `http://127.0.0.1:8000/health`

---

## 6. Frontend Setup & Startup

### Step 6.1: Install Dependencies
Navigate into the `frontend/` directory and install Flutter packages:
```bash
cd frontend
flutter pub get
```

### Step 6.2: Configure API Base URL
The client communicates with the backend via the URL declared in `frontend/lib/config/api_config.dart`.

By default, it is configured for desktop and web testing:
```dart
class ApiConfig {
  static const String baseUrl = 'http://127.0.0.1:8000';
  // ...
}
```

Adjust this value depending on your development environment:
- **Desktop (Windows / macOS / Linux) or Web (Chrome):** `http://127.0.0.1:8000`
- **Android Emulator:** `http://10.0.2.2:8000` (maps to host localhost)
- **iOS Simulator:** `http://127.0.0.1:8000`
- **Physical Mobile Device:** `http://<YOUR_LAN_IP>:8000` (e.g. `http://192.168.1.100:8000`)

### Step 6.3: Launch the Application

Run the Flutter app in debug mode on your preferred device:

**Web (Chrome):**
```bash
flutter run -d chrome
```

**Windows Desktop:**
```bash
flutter run -d windows
```

**macOS Desktop:**
```bash
flutter run -d macos
```

**List Available Devices:**
```bash
flutter devices
```
