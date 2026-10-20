import tempfile
from pathlib import Path
import faiss
import numpy as np
import pytest

from app.services.faiss_index import (
    DEFAULT_INDEX_DIM,
    build_faiss_index,
    save_faiss_index,
    load_faiss_index,
    search_faiss_index,
    map_faiss_results
)

def create_synthetic_embeddings(n: int = 10, dim: int = DEFAULT_INDEX_DIM) -> np.ndarray:
    rng = np.random.default_rng(42)
    raw = rng.standard_normal((n, dim)).astype(np.float32)
    norms = np.linalg.norm(raw, axis=1, keepdims=True)
    return raw / norms

def test_build_faiss_index_structure():
    emb = create_synthetic_embeddings(n=8, dim=DEFAULT_INDEX_DIM)
    index = build_faiss_index(emb, validate=True, expected_dim=DEFAULT_INDEX_DIM)

    assert isinstance(index, faiss.IndexFlatIP)
    assert index.d == DEFAULT_INDEX_DIM
    assert index.ntotal == 8
    assert index.is_trained is True

def test_build_faiss_index_dimension_mismatch():
    emb = create_synthetic_embeddings(n=5, dim=128)
    with pytest.raises(ValueError, match=f"Expected embedding dimension {DEFAULT_INDEX_DIM}"):
        build_faiss_index(emb, validate=True, expected_dim=DEFAULT_INDEX_DIM)

def test_build_faiss_index_non_float32():
    emb = create_synthetic_embeddings(n=5, dim=DEFAULT_INDEX_DIM).astype(np.float64)
    with pytest.raises(ValueError, match="Expected dtype float32"):
        build_faiss_index(emb, validate=False, expected_dim=DEFAULT_INDEX_DIM)

def test_build_faiss_index_non_finite():
    emb = create_synthetic_embeddings(n=5, dim=DEFAULT_INDEX_DIM)
    emb[1, 5] = np.nan
    with pytest.raises(ValueError, match="Embedding matrix contains non-finite values"):
        build_faiss_index(emb, validate=False)

def test_build_faiss_index_unnormalized():
    emb = create_synthetic_embeddings(n=5, dim=DEFAULT_INDEX_DIM)
    emb[0] = emb[0] * 3.0
    with pytest.raises(ValueError, match="Embeddings are not properly L2-normalized"):
        build_faiss_index(emb, validate=True)

def test_save_and_load_faiss_index_with_overwrite_protection():
    emb = create_synthetic_embeddings(n=6, dim=DEFAULT_INDEX_DIM)
    index = build_faiss_index(emb)

    with tempfile.TemporaryDirectory() as tmpdir:
        index_path = Path(tmpdir) / "test_index.faiss"

        # First save succeeds
        save_faiss_index(index, index_path, overwrite=False)
        assert index_path.exists()

        # Save again without overwrite raises FileExistsError
        with pytest.raises(FileExistsError, match="FAISS index artifact already exists"):
            save_faiss_index(index, index_path, overwrite=False)

        # Save with overwrite=True succeeds
        save_faiss_index(index, index_path, overwrite=True)

        # Load index
        loaded = load_faiss_index(index_path, expected_dim=DEFAULT_INDEX_DIM, expected_ntotal=6)
        assert loaded.d == DEFAULT_INDEX_DIM
        assert loaded.ntotal == 6

def test_search_faiss_index_and_mapping():
    emb = create_synthetic_embeddings(n=10, dim=DEFAULT_INDEX_DIM)
    index = build_faiss_index(emb)
    paper_ids = [101, 102, 103, 104, 105, 106, 107, 108, 109, 110]

    # Query vector is the exact 3rd vector (row index 2)
    query_vec = emb[2].copy()

    scores, indices = search_faiss_index(index=index, query_vector=query_vec, top_k=3)

    assert scores.shape == (1, 3)
    assert indices.shape == (1, 3)

    # Top match should be row 2 with score ~ 1.0 (exact match)
    assert indices[0, 0] == 2
    assert pytest.approx(scores[0, 0], 1e-4) == 1.0
    assert np.all(np.isfinite(scores))

    # Map results
    mapped = map_faiss_results(row_indices=indices, scores=scores, paper_ids=paper_ids)
    assert len(mapped) == 3
    assert mapped[0]["rank"] == 1
    assert mapped[0]["row_index"] == 2
    assert mapped[0]["paper_id"] == 103  # paper_ids[2] is 103
    assert pytest.approx(mapped[0]["score"], 1e-4) == 1.0

def test_map_faiss_results_out_of_bounds_raises():
    paper_ids = [10, 20, 30]
    indices = np.array([[0, 5]])  # 5 is out of bounds for 3 paper IDs
    scores = np.array([[0.9, 0.5]])

    with pytest.raises(IndexError, match="invalid row index 5"):
        map_faiss_results(row_indices=indices, scores=scores, paper_ids=paper_ids)
