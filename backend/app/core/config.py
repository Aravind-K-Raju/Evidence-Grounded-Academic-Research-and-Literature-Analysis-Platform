import os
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
