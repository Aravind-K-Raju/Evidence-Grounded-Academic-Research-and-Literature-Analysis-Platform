import os
import secrets
from pathlib import Path
from dotenv import load_dotenv

# Path setup
BACKEND_DIR = Path(__file__).resolve().parent.parent.parent
PROJECT_ROOT = BACKEND_DIR.parent
ENV_PATH = BACKEND_DIR / ".env"
load_dotenv(dotenv_path=ENV_PATH)

# Data paths
DATA_DIR = PROJECT_ROOT / "data" / "processed"
DEFAULT_EMBEDDINGS_PATH = DATA_DIR / "paper_embeddings.npy"
DEFAULT_METADATA_PATH = DATA_DIR / "paper_embedding_metadata.json"
DEFAULT_FAISS_INDEX_PATH = DATA_DIR / "paper_embeddings.faiss"

# Semantic Model Configuration (BAAI/bge-base-en-v1.5)
DEFAULT_EMBEDDING_MODEL_NAME = os.getenv("EMBEDDING_MODEL_NAME", "BAAI/bge-base-en-v1.5")
DEFAULT_EMBEDDING_DIM = int(os.getenv("EMBEDDING_DIM", "768"))
DEFAULT_EMBEDDING_BATCH_SIZE = int(os.getenv("EMBEDDING_BATCH_SIZE", "32"))
BGE_QUERY_PREFIX = "Represent this sentence for searching relevant passages: "

# Cross-Encoder Reranker Configuration (BAAI/bge-reranker-base)
DEFAULT_RERANKER_MODEL_NAME = os.getenv("RERANKER_MODEL_NAME", "BAAI/bge-reranker-base")
DEFAULT_RERANKER_POOL_SIZE = int(os.getenv("RERANKER_POOL_SIZE", "30"))
DEFAULT_RERANKER_BATCH_SIZE = int(os.getenv("RERANKER_BATCH_SIZE", "16"))

# Device configuration (auto / cuda / cpu)
DEVICE_CONFIG = os.getenv("RETRIEVAL_DEVICE", "auto")

# RRF Configuration
DEFAULT_RRF_K = int(os.getenv("RRF_K", "60"))
DEFAULT_LEXICAL_WEIGHT = float(os.getenv("RRF_LEXICAL_WEIGHT", "1.0"))
DEFAULT_SEMANTIC_WEIGHT = float(os.getenv("RRF_SEMANTIC_WEIGHT", "1.0"))
MIN_CANDIDATE_POOL_SIZE = int(os.getenv("MIN_CANDIDATE_POOL_SIZE", "20"))
CANDIDATE_POOL_MULTIPLIER = int(os.getenv("CANDIDATE_POOL_MULTIPLIER", "4"))

MAX_QUERY_LENGTH = 5000


# Authentication Configuration
JWT_SECRET_KEY = os.getenv("JWT_SECRET_KEY")
if not JWT_SECRET_KEY:
    # Generate an ephemeral per-process secret when JWT_SECRET_KEY is not set in .env
    # instead of shipping a static fallback secret in source control.
    JWT_SECRET_KEY = secrets.token_hex(32)
JWT_ALGORITHM = os.getenv("JWT_ALGORITHM", "HS256")
ACCESS_TOKEN_EXPIRE_MINUTES = int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "15"))
REFRESH_TOKEN_EXPIRE_DAYS = int(os.getenv("REFRESH_TOKEN_EXPIRE_DAYS", "7"))

# OpenAlex Configuration
OPENALEX_API_KEY = os.getenv("OPENALEX_API_KEY")
OPENALEX_BASE_URL = os.getenv("OPENALEX_BASE_URL", "https://api.openalex.org")
DEFAULT_OPENALEX_LIMIT = int(os.getenv("OPENALEX_DEFAULT_LIMIT", "10"))
MAX_OPENALEX_LIMIT = int(os.getenv("OPENALEX_MAX_LIMIT", "50"))
OPENALEX_REQUEST_TIMEOUT = int(os.getenv("OPENALEX_TIMEOUT", "15"))
OPENALEX_CACHE_TTL_SECONDS = int(os.getenv("OPENALEX_CACHE_TTL_SECONDS", "3600"))
OPENALEX_CACHE_MAX_ENTRIES = int(os.getenv("OPENALEX_CACHE_MAX_ENTRIES", "200"))

# Federated Search Configuration
DEFAULT_FEDERATED_CANDIDATE_POOL = int(os.getenv("FEDERATED_CANDIDATE_POOL", "20"))
DEFAULT_FEDERATED_RERANK_POOL = int(os.getenv("FEDERATED_RERANK_POOL", "100"))
DEFAULT_OPENALEX_MIN_ELIGIBLE = int(os.getenv("OPENALEX_MIN_ELIGIBLE", "5"))

# Temporary PDF Search Extraction Configuration
MAX_PDF_FILE_SIZE_BYTES = int(os.getenv("MAX_PDF_FILE_SIZE_BYTES", str(15 * 1024 * 1024)))
MAX_PDF_PAGE_COUNT = int(os.getenv("MAX_PDF_PAGE_COUNT", "60"))
MAX_PDF_EXTRACT_SECONDS = float(os.getenv("MAX_PDF_EXTRACT_SECONDS", "15.0"))
MIN_PDF_TEXT_CHARS = int(os.getenv("MIN_PDF_TEXT_CHARS", "150"))
MAX_LLM_INPUT_CHARS = int(os.getenv("MAX_LLM_INPUT_CHARS", "8000"))
DEFAULT_PDF_SEARCH_TOP_K = int(os.getenv("DEFAULT_PDF_SEARCH_TOP_K", "15"))

# Optional Gemini LLM Configuration for Research-Topic/Problem Query Preparation
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")
GEMINI_MODEL_NAME = os.getenv("GEMINI_MODEL_NAME", "gemini-2.5-flash")
GEMINI_TIMEOUT_SECONDS = int(os.getenv("GEMINI_TIMEOUT_SECONDS", "15"))


