import logging
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple, Union

import faiss
import numpy as np

from app.core.config import DEFAULT_EMBEDDING_DIM

logger = logging.getLogger(__name__)

DEFAULT_INDEX_DIM = DEFAULT_EMBEDDING_DIM

def build_faiss_index(
    embeddings: np.ndarray,
    validate: bool = True,
    expected_dim: int = DEFAULT_INDEX_DIM
) -> faiss.IndexFlatIP:
    """
    Constructs a deterministic exact Flat Inner Product (IndexFlatIP) FAISS index
    from an L2-normalized float32 embedding matrix.

    For L2-normalized vectors, inner product corresponds directly to cosine similarity.
    """
    if not isinstance(embeddings, np.ndarray):
        raise ValueError(f"Embeddings must be a numpy.ndarray, got {type(embeddings)}")

    if embeddings.ndim != 2:
        raise ValueError(f"Embeddings must be 2D matrix (num_rows, dim), got ndim={embeddings.ndim}")

    num_rows, dim = embeddings.shape

    if dim != expected_dim:
        raise ValueError(f"Expected embedding dimension {expected_dim}, got {dim}")

    if embeddings.dtype != np.float32:
        raise ValueError(f"Expected dtype float32, got {embeddings.dtype}")

    if not np.all(np.isfinite(embeddings)):
        raise ValueError("Embedding matrix contains non-finite values (NaN or Inf).")

    if validate:
        norms = np.linalg.norm(embeddings, axis=1)
        if not np.allclose(norms, 1.0, atol=1e-3):
            raise ValueError(
                f"Embeddings are not properly L2-normalized (min norm: {np.min(norms):.6f}, max norm: {np.max(norms):.6f})"
            )

    logger.info(f"Building faiss.IndexFlatIP with dimension {dim} for {num_rows} vectors...")
    index = faiss.IndexFlatIP(dim)
    index.add(embeddings)

    if index.ntotal != num_rows:
        raise ValueError(f"FAISS index.ntotal ({index.ntotal}) does not match input row count ({num_rows})")

    logger.info(f"Successfully constructed FAISS index containing {index.ntotal} vectors.")
    return index

def save_faiss_index(
    index: faiss.Index,
    index_path: Union[str, Path],
    overwrite: bool = False
) -> None:
    """
    Persists a FAISS index to disk with explicit overwrite protection.
    """
    index_path = Path(index_path)

    if index_path.exists() and not overwrite:
        raise FileExistsError(
            f"FAISS index artifact already exists at: {index_path}\n"
            f"Use overwrite=True (or CLI --overwrite) to replace the existing index."
        )

    index_path.parent.mkdir(parents=True, exist_ok=True)
    faiss.write_index(index, str(index_path))
    logger.info(f"Saved FAISS index to {index_path}")

def load_faiss_index(
    index_path: Union[str, Path],
    expected_dim: int = DEFAULT_INDEX_DIM,
    expected_ntotal: Optional[int] = None
) -> faiss.Index:
    """
    Loads a FAISS index from disk and verifies structural consistency.
    """
    index_path = Path(index_path)

    if not index_path.exists():
        raise FileNotFoundError(f"FAISS index artifact not found at: {index_path}")

    index = faiss.read_index(str(index_path))

    if index.d != expected_dim:
        raise ValueError(f"FAISS index dimension mismatch: expected {expected_dim}, got {index.d}")

    if expected_ntotal is not None and index.ntotal != expected_ntotal:
        raise ValueError(f"FAISS index vector count mismatch: expected {expected_ntotal}, got {index.ntotal}")

    logger.info(f"Loaded FAISS index from {index_path} (d={index.d}, ntotal={index.ntotal})")
    return index

def search_faiss_index(
    index: faiss.Index,
    query_vector: np.ndarray,
    top_k: int = 5
) -> Tuple[np.ndarray, np.ndarray]:
    """
    Searches the FAISS index for the top_k nearest neighbors of a query vector.

    Args:
        index: Loaded FAISS index.
        query_vector: 1D (dim,) or 2D (1, dim) float32 L2-normalized numpy array.
        top_k: Number of nearest neighbors to retrieve.

    Returns:
        scores: np.ndarray of shape (1, top_k) with inner product (cosine similarity) scores.
        indices: np.ndarray of shape (1, top_k) with FAISS row indices (0 to ntotal-1).
    """
    if not isinstance(query_vector, np.ndarray):
        raise ValueError(f"query_vector must be a numpy.ndarray, got {type(query_vector)}")

    if query_vector.dtype != np.float32:
        query_vector = query_vector.astype(np.float32)

    if query_vector.ndim == 1:
        if query_vector.shape[0] != index.d:
            raise ValueError(f"Query vector dimension ({query_vector.shape[0]}) does not match index dimension ({index.d})")
        query_vector = query_vector.reshape(1, -1)
    elif query_vector.ndim == 2:
        if query_vector.shape[1] != index.d:
            raise ValueError(f"Query vector dimension ({query_vector.shape[1]}) does not match index dimension ({index.d})")
    else:
        raise ValueError(f"query_vector must be 1D or 2D, got ndim={query_vector.ndim}")

    if not np.all(np.isfinite(query_vector)):
        raise ValueError("query_vector contains non-finite values (NaN or Inf).")

    # Perform nearest neighbor search
    scores, indices = index.search(query_vector, top_k)
    return scores, indices

def map_faiss_results(
    row_indices: np.ndarray,
    scores: np.ndarray,
    paper_ids: List[int]
) -> List[Dict[str, Any]]:
    """
    Translates FAISS zero-indexed row positions into database Paper IDs using the
    authoritative ordered paper_ids list from the embedding metadata artifact.

    Concept:
        FAISS row index i -> paper_ids[i] -> database Paper.id
    """
    if row_indices.ndim == 2:
        row_indices = row_indices[0]
    if scores.ndim == 2:
        scores = scores[0]

    num_paper_ids = len(paper_ids)
    results = []

    for rank, (row_idx, score) in enumerate(zip(row_indices, scores), start=1):
        row_idx_int = int(row_idx)
        score_float = float(score)

        if row_idx_int < 0 or row_idx_int >= num_paper_ids:
            raise IndexError(f"FAISS returned invalid row index {row_idx_int} (valid range: 0 to {num_paper_ids - 1})")

        paper_id = paper_ids[row_idx_int]
        results.append({
            "rank": rank,
            "row_index": row_idx_int,
            "paper_id": int(paper_id),
            "score": score_float
        })

    return results
