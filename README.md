# Research Paper Discovery and Analysis System

Academic research-paper discovery and analysis platform developed for progressive search, retrieval, and structured knowledge extraction.

---

## 1. System Architecture

```text
                    ┌────────────────────────┐
                    │     FLUTTER CLIENT     │
                    │  (Dashboard / Search / │
                    │   Results / Details)   │
                    └───────────┬────────────┘
                                │  REST API (JSON)
                                ↓
                    ┌────────────────────────┐
                    │    FASTAPI BACKEND     │
                    │  (Routes / Validation /│
                    │   Services / Scoring)  │
                    └───────────┬────────────┘
                                │  SQLAlchemy ORM
                                ↓
                    ┌────────────────────────┐
                    │     MYSQL DATABASE     │
                    │  (`research_paper_     │
                    │       system`)         │
                    └────────────────────────┘
```

---

## 2. Directory Structure

```text
project/
├── backend/
│   ├── app/
│   │   ├── api/
│   │   │   ├── dashboard.py       # GET /api/dashboard
│   │   │   ├── search.py          # POST /api/search
│   │   │   └── papers.py          # GET /api/papers/{id}
│   │   ├── database/
│   │   │   └── connection.py      # SQLAlchemy engine & session dependency
│   │   ├── models/
│   │   │   └── paper.py           # Paper & SearchHistory ORM models
│   │   ├── schemas/
│   │   │   ├── paper.py           # Paper Pydantic schemas
│   │   │   └── search.py          # Search request/response schemas
│   │   ├── services/
│   │   │   ├── paper_service.py   # Business logic & stats aggregation
│   │   │   └── retrieval.py       # Normalized weighted keyword retrieval engine
│   │   └── main.py                # FastAPI app & CORS middleware
│   ├── tests/
│   │   ├── test_api.py            # API endpoint & validation tests
│   │   └── test_e2e_flow.py       # End-to-End acceptance flow tests
│   ├── init_db.py                 # Safe database initialization script
│   ├── requirements.txt           # Minimal backend dependencies
│   ├── .env                       # Local environment configuration
│   ├── .env.example               # Environment template
│   └── .gitignore
│
├── database/
│   ├── schema.sql                 # Database and table definitions
│   └── seed_data.sql              # Development/test paper metadata
│
├── data/
│   └── papers/                    # Local paper documents/cache directory
│
└── frontend/                      # Flutter UI Application
    ├── lib/
    │   ├── config/
    │   │   └── api_config.dart    # API endpoint configuration
    │   ├── models/
    │   │   ├── dashboard_data.dart
    │   │   ├── paper.dart
    │   │   └── search_result.dart
    │   ├── services/
    │   │   └── api_service.dart   # HTTP client service
    │   ├── views/
    │   │   ├── dashboard_view.dart      # Dashboard with overview metrics & history
    │   │   ├── search_view.dart         # Query input & Top-K selector
    │   │   ├── results_view.dart        # Ranked papers list with scores
    │   │   └── paper_details_view.dart  # Full paper metadata display
    │   └── main.dart              # Flutter Material 3 app entry
    └── pubspec.yaml
```

---

## 3. Running Locally

### Step 1: Initialize Database (If needed)
Ensure MySQL Server is running locally on port 3306, then execute:
```bash
python backend/init_db.py
```

### Step 2: Start the FastAPI Backend
```bash
# In Windows PowerShell from project root:
$env:PYTHONPATH="backend"
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```
Interactive API documentation will be available at `http://127.0.0.1:8000/docs`.

### Step 3: Run the Flutter Frontend
```bash
cd frontend
flutter run -d chrome  # or -d windows
```

---

## 4. Running Backend Tests
```bash
$env:PYTHONPATH="backend"
python -m pytest backend/tests -v
```

## 5. Running Frontend Tests
```bash
cd frontend
flutter test
```
