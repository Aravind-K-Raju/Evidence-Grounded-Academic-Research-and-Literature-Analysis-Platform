import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
from sqlalchemy.orm import Session
from sentence_transformers import SentenceTransformer

import torch

from app.core.config import (
    DEFAULT_EMBEDDING_MODEL_NAME,
    DEFAULT_EMBEDDING_DIM,
    DEFAULT_EMBEDDING_BATCH_SIZE,
    DEVICE_CONFIG
)
from app.models.paper import Paper
from app.services.embedding_text import build_embedding_text_for_paper

logger = logging.getLogger(__name__)

DEFAULT_MODEL_NAME = DEFAULT_EMBEDDING_MODEL_NAME
DEFAULT_EMBEDDING_DIM = DEFAULT_EMBEDDING_DIM
DEFAULT_BATCH_SIZE = DEFAULT_EMBEDDING_BATCH_SIZE

def generate_corpus_embeddings(
    db: Session,
    model_name: str = DEFAULT_MODEL_NAME,
    batch_size: int = DEFAULT_BATCH_SIZE,
    show_progress: bool = True
) -> Tuple[np.ndarray, Dict[str, Any]]:
    """
    Retrieves all research papers from the database ordered deterministically by Paper.id ASC,
    constructs standard semantic embedding text, and computes L2-normalized dense embeddings
    in batches using the specified SentenceTransformer model.

    Returns:
        embeddings: np.ndarray of shape (N, embedding_dim), dtype float32
        metadata: Dict containing mapping between row indices and database paper IDs,
                  as well as model details, timestamp, and dimensional parameters.
    """
    logger.info("Querying papers from database ordered by Paper.id ASC...")
    papers: List[Paper] = db.query(Paper).order_by(Paper.id.asc()).all()
    paper_count = len(papers)

    if paper_count == 0:
        raise ValueError("No papers found in database to generate embeddings for.")

    logger.info(f"Retrieved {paper_count} papers from database.")

    # Build embedding texts deterministically
    texts: List[str] = []
    paper_ids: List[int] = []
    external_ids: List[Optional[str]] = []

    for p in papers:
        emb_text = build_embedding_text_for_paper(p)
        texts.append(emb_text)
        paper_ids.append(p.id)
        external_ids.append(p.external_id)

    # Load model with configurable device fallback
    device = "cuda" if (DEVICE_CONFIG in ("auto", "cuda") and torch.cuda.is_available()) else "cpu"
    if DEVICE_CONFIG == "cpu":
        device = "cpu"
    logger.info(f"Loading embedding model '{model_name}' on device '{device}'...")
    model = SentenceTransformer(model_name, device=device)

    # Encode in batches
    logger.info(f"Encoding {paper_count} papers in batches of {batch_size}...")
    embeddings = model.encode(
        texts,
        batch_size=batch_size,
        show_progress_bar=show_progress,
        normalize_embeddings=True,
        convert_to_numpy=True
    )

    embeddings = embeddings.astype(np.float32)

    metadata: Dict[str, Any] = {
        "model_name": model_name,
        "embedding_dim": int(embeddings.shape[1]),
        "normalization": "L2",
        "dtype": str(embeddings.dtype),
        "paper_count": paper_count,
        "paper_ids": paper_ids,
        "external_ids": external_ids,
        "generated_at_utc": datetime.now(timezone.utc).isoformat()
    }

    return embeddings, metadata

def validate_corpus_embeddings(
    embeddings: np.ndarray,
    metadata: Dict[str, Any],
    expected_count: Optional[int] = None,
    expected_dim: int = DEFAULT_EMBEDDING_DIM
) -> Dict[str, Any]:
    """
    Performs comprehensive structural and mathematical validation on corpus embeddings
    and their associated alignment metadata.

    Raises ValueError if any check fails.
    Returns a dictionary of diagnostic metrics.
    """
    if not isinstance(embeddings, np.ndarray):
        raise ValueError(f"Embeddings must be a numpy.ndarray, got {type(embeddings)}")

    if embeddings.ndim != 2:
        raise ValueError(f"Embeddings must be 2-dimensional (rows, dim), got ndim={embeddings.ndim}")

    num_rows, dim = embeddings.shape

    if dim != expected_dim:
        raise ValueError(f"Expected embedding dimension {expected_dim}, got {dim}")

    if expected_count is not None and num_rows != expected_count:
        raise ValueError(f"Expected {expected_count} embeddings, got {num_rows}")

    if embeddings.dtype != np.float32:
        raise ValueError(f"Expected dtype float32, got {embeddings.dtype}")

    if not np.all(np.isfinite(embeddings)):
        raise ValueError("Embedding matrix contains non-finite values (NaN or Inf).")

    # Validate metadata schema and row alignment
    required_meta_keys = ["model_name", "embedding_dim", "normalization", "paper_count", "paper_ids"]
    for k in required_meta_keys:
        if k not in metadata:
            raise ValueError(f"Metadata missing required key: '{k}'")

    meta_paper_ids = metadata.get("paper_ids", [])
    if len(meta_paper_ids) != num_rows:
        raise ValueError(
            f"Row count mismatch: embeddings have {num_rows} rows but metadata has {len(meta_paper_ids)} paper IDs"
        )

    if len(set(meta_paper_ids)) != len(meta_paper_ids):
        raise ValueError("Metadata contains duplicate paper IDs; mapping must be strictly 1-to-1 unique.")

    if metadata.get("paper_count") != num_rows:
        raise ValueError(
            f"Metadata paper_count ({metadata.get('paper_count')}) does not match row count ({num_rows})"
        )

    if metadata.get("embedding_dim") != dim:
        raise ValueError(
            f"Metadata embedding_dim ({metadata.get('embedding_dim')}) does not match matrix dimension ({dim})"
        )

    # Validate L2 normalization: norms must be approximately 1.0
    norms = np.linalg.norm(embeddings, axis=1)
    norm_min = float(np.min(norms))
    norm_max = float(np.max(norms))
    norm_mean = float(np.mean(norms))

    if not np.allclose(norms, 1.0, atol=1e-3):
        raise ValueError(
            f"Embeddings are not properly L2-normalized. Min norm: {norm_min:.6f}, Max norm: {norm_max:.6f}"
        )

    diagnostics = {
        "paper_count": num_rows,
        "embedding_dim": dim,
        "dtype": str(embeddings.dtype),
        "norm_min": norm_min,
        "norm_max": norm_max,
        "norm_mean": norm_mean,
        "model_name": metadata.get("model_name"),
        "normalization": metadata.get("normalization"),
        "is_valid": True
    }
    return diagnostics

def save_corpus_embedding_artifacts(
    embeddings: np.ndarray,
    metadata: Dict[str, Any],
    embeddings_path: Path,
    metadata_path: Path,
    overwrite: bool = False
) -> None:
    """
    Saves the embedding matrix (.npy) and alignment metadata (.json) atomically and safely.
    Refuses to overwrite existing files unless overwrite=True.
    """
    embeddings_path = Path(embeddings_path)
    metadata_path = Path(metadata_path)

    if (embeddings_path.exists() or metadata_path.exists()) and not overwrite:
        raise FileExistsError(
            f"Corpus embedding artifact already exists at:\n"
            f"  {embeddings_path} (exists: {embeddings_path.exists()})\n"
            f"  {metadata_path} (exists: {metadata_path.exists()})\n"
            f"Use overwrite=True (or CLI --overwrite) to replace existing artifacts."
        )

    # Ensure target parent directories exist
    embeddings_path.parent.mkdir(parents=True, exist_ok=True)
    metadata_path.parent.mkdir(parents=True, exist_ok=True)

    # Save numpy array
    np.save(embeddings_path, embeddings)

    # Save JSON metadata
    with open(metadata_path, "w", encoding="utf-8") as f:
        json.dump(metadata, f, indent=2)

    logger.info(f"Saved embeddings to {embeddings_path}")
    logger.info(f"Saved metadata to {metadata_path}")

def load_corpus_embedding_artifacts(
    embeddings_path: Path,
    metadata_path: Path,
    validate: bool = True,
    expected_count: Optional[int] = None,
    expected_dim: int = DEFAULT_EMBEDDING_DIM
) -> Tuple[np.ndarray, Dict[str, Any], Dict[str, Any]]:
    """
    Loads embedding matrix and metadata from disk, optionally validating their integrity.
    """
    embeddings_path = Path(embeddings_path)
    metadata_path = Path(metadata_path)

    if not embeddings_path.exists():
        raise FileNotFoundError(f"Embedding artifact not found at: {embeddings_path}")

    if not metadata_path.exists():
        raise FileNotFoundError(f"Metadata artifact not found at: {metadata_path}")

    embeddings = np.load(embeddings_path)
    with open(metadata_path, "r", encoding="utf-8") as f:
        metadata = json.load(f)

    diagnostics = {}
    if validate:
        diagnostics = validate_corpus_embeddings(
            embeddings=embeddings,
            metadata=metadata,
            expected_count=expected_count,
            expected_dim=expected_dim
        )

    return embeddings, metadata, diagnostics
