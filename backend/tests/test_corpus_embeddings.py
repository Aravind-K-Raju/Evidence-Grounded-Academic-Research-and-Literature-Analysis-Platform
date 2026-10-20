import json
import tempfile
from pathlib import Path
import numpy as np
import pytest

from app.core.config import DEFAULT_EMBEDDING_DIM, DEFAULT_EMBEDDING_MODEL_NAME
from app.services.corpus_embeddings import (
    validate_corpus_embeddings,
    save_corpus_embedding_artifacts,
    load_corpus_embedding_artifacts
)

def create_synthetic_embeddings(n: int = 5, dim: int = DEFAULT_EMBEDDING_DIM):
    rng = np.random.default_rng(42)
    raw = rng.standard_normal((n, dim)).astype(np.float32)
    # L2 normalize
    norms = np.linalg.norm(raw, axis=1, keepdims=True)
    normalized = raw / norms
    return normalized

def create_synthetic_metadata(n: int = 5, dim: int = DEFAULT_EMBEDDING_DIM):
    return {
        "model_name": DEFAULT_EMBEDDING_MODEL_NAME,
        "embedding_dim": dim,
        "normalization": "L2",
        "dtype": "float32",
        "paper_count": n,
        "paper_ids": list(range(1, n + 1)),
        "external_ids": [f"2607.{10000 + i}" for i in range(n)],
        "generated_at_utc": "2026-07-30T12:00:00+00:00"
    }

def test_validate_corpus_embeddings_valid():
    emb = create_synthetic_embeddings(n=10, dim=DEFAULT_EMBEDDING_DIM)
    meta = create_synthetic_metadata(n=10, dim=DEFAULT_EMBEDDING_DIM)

    diag = validate_corpus_embeddings(emb, meta, expected_count=10, expected_dim=DEFAULT_EMBEDDING_DIM)
    assert diag["paper_count"] == 10
    assert diag["embedding_dim"] == DEFAULT_EMBEDDING_DIM
    assert diag["dtype"] == "float32"
    assert pytest.approx(diag["norm_mean"], 1e-4) == 1.0
    assert diag["is_valid"] is True

def test_validate_corpus_embeddings_dtype_mismatch():
    emb = create_synthetic_embeddings(n=5, dim=DEFAULT_EMBEDDING_DIM).astype(np.float64)
    meta = create_synthetic_metadata(n=5, dim=DEFAULT_EMBEDDING_DIM)

    with pytest.raises(ValueError, match="Expected dtype float32"):
        validate_corpus_embeddings(emb, meta)

def test_validate_corpus_embeddings_dim_mismatch():
    emb = create_synthetic_embeddings(n=5, dim=128)
    meta = create_synthetic_metadata(n=5, dim=128)

    with pytest.raises(ValueError, match=f"Expected embedding dimension {DEFAULT_EMBEDDING_DIM}"):
        validate_corpus_embeddings(emb, meta, expected_dim=DEFAULT_EMBEDDING_DIM)

def test_validate_corpus_embeddings_nan_inf_detection():
    emb = create_synthetic_embeddings(n=5, dim=DEFAULT_EMBEDDING_DIM)
    emb[2, 10] = np.nan
    meta = create_synthetic_metadata(n=5, dim=DEFAULT_EMBEDDING_DIM)

    with pytest.raises(ValueError, match="Embedding matrix contains non-finite values"):
        validate_corpus_embeddings(emb, meta)

    emb[2, 10] = np.inf
    with pytest.raises(ValueError, match="Embedding matrix contains non-finite values"):
        validate_corpus_embeddings(emb, meta)

def test_validate_corpus_embeddings_unnormalized():
    emb = create_synthetic_embeddings(n=5, dim=DEFAULT_EMBEDDING_DIM)
    emb[0] = emb[0] * 2.5  # break normalization
    meta = create_synthetic_metadata(n=5, dim=DEFAULT_EMBEDDING_DIM)

    with pytest.raises(ValueError, match="Embeddings are not properly L2-normalized"):
        validate_corpus_embeddings(emb, meta)

def test_validate_corpus_embeddings_row_metadata_mismatch():
    emb = create_synthetic_embeddings(n=5, dim=DEFAULT_EMBEDDING_DIM)
    meta = create_synthetic_metadata(n=4, dim=DEFAULT_EMBEDDING_DIM)  # 4 paper IDs vs 5 rows

    with pytest.raises(ValueError, match="Row count mismatch"):
        validate_corpus_embeddings(emb, meta)

def test_validate_corpus_embeddings_duplicate_paper_ids():
    emb = create_synthetic_embeddings(n=4, dim=DEFAULT_EMBEDDING_DIM)
    meta = {
        "model_name": DEFAULT_EMBEDDING_MODEL_NAME,
        "embedding_dim": DEFAULT_EMBEDDING_DIM,
        "normalization": "L2",
        "dtype": "float32",
        "paper_count": 4,
        "paper_ids": [1, 2, 2, 4],  # duplicate ID 2
    }

    with pytest.raises(ValueError, match="duplicate paper IDs"):
        validate_corpus_embeddings(emb, meta)

def test_save_and_load_artifacts_with_overwrite_protection():
    emb = create_synthetic_embeddings(n=3, dim=DEFAULT_EMBEDDING_DIM)
    meta = create_synthetic_metadata(n=3, dim=DEFAULT_EMBEDDING_DIM)

    with tempfile.TemporaryDirectory() as tmpdir:
        emb_path = Path(tmpdir) / "test_embeddings.npy"
        meta_path = Path(tmpdir) / "test_metadata.json"

        # First save succeeds
        save_corpus_embedding_artifacts(emb, meta, emb_path, meta_path, overwrite=False)
        assert emb_path.exists()
        assert meta_path.exists()

        # Second save without overwrite raises FileExistsError
        with pytest.raises(FileExistsError, match="Corpus embedding artifact already exists"):
            save_corpus_embedding_artifacts(emb, meta, emb_path, meta_path, overwrite=False)

        # Second save with overwrite=True succeeds
        save_corpus_embedding_artifacts(emb, meta, emb_path, meta_path, overwrite=True)

        # Load and validate
        loaded_emb, loaded_meta, diag = load_corpus_embedding_artifacts(emb_path, meta_path, validate=True)
        np.testing.assert_allclose(loaded_emb, emb, atol=1e-6)
        assert loaded_meta["paper_ids"] == meta["paper_ids"]
        assert diag["is_valid"] is True
