import argparse
import json
import logging
import os
import sys
import time
from pathlib import Path
from typing import List

import numpy as np

# Add backend directory to sys.path
backend_dir = Path(__file__).resolve().parent.parent
if str(backend_dir) not in sys.path:
    sys.path.insert(0, str(backend_dir))

from dotenv import load_dotenv
load_dotenv(dotenv_path=backend_dir / ".env")

from app.database.connection import SessionLocal
from app.models.paper import Paper
from app.services.faiss_index import (
    DEFAULT_INDEX_DIM,
    build_faiss_index,
    save_faiss_index,
    load_faiss_index,
    search_faiss_index,
    map_faiss_results
)
from app.services.corpus_embeddings import load_corpus_embedding_artifacts
from sentence_transformers import SentenceTransformer

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s"
)
logger = logging.getLogger("build_faiss_index")

PROJECT_ROOT = backend_dir.parent
DEFAULT_EMBEDDINGS_PATH = PROJECT_ROOT / "data" / "processed" / "paper_embeddings.npy"
DEFAULT_METADATA_PATH = PROJECT_ROOT / "data" / "processed" / "paper_embedding_metadata.json"
DEFAULT_FAISS_INDEX_PATH = PROJECT_ROOT / "data" / "processed" / "paper_embeddings.faiss"

SANITY_TEST_QUERIES = [
    "transformer models for medical image classification",
    "natural language processing for healthcare",
    "graph neural networks for node classification",
    "transformer-based approaches for medical image classification"
]

def run_build(
    embeddings_path: Path = DEFAULT_EMBEDDINGS_PATH,
    metadata_path: Path = DEFAULT_METADATA_PATH,
    index_path: Path = DEFAULT_FAISS_INDEX_PATH,
    overwrite: bool = False
):
    print("=" * 70)
    print("FAISS INDEX CONSTRUCTION")
    print("=" * 70)
    print(f"Reading Embeddings : {embeddings_path}")
    print(f"Reading Metadata   : {metadata_path}")
    print(f"Output Index Path  : {index_path}")
    print(f"Overwrite Flag     : {overwrite}")

    if index_path.exists() and not overwrite:
        print(f"\nERROR: FAISS index artifact already exists at:\n  {index_path}")
        print("To replace the existing index, run with the --overwrite flag.")
        sys.exit(1)

    print("\n1. Loading and validating corpus embedding artifact...")
    embeddings, metadata, diagnostics = load_corpus_embedding_artifacts(
        embeddings_path=embeddings_path,
        metadata_path=metadata_path,
        validate=True
    )
    print(f"  Loaded matrix shape : {embeddings.shape}")
    print(f"  Matrix dtype        : {embeddings.dtype}")
    print(f"  Number of paper IDs : {len(metadata['paper_ids'])}")
    print(f"  L2 Norm range       : [{diagnostics['norm_min']:.6f}, {diagnostics['norm_max']:.6f}]")

    print("\n2. Constructing faiss.IndexFlatIP index...")
    start_time = time.time()
    index = build_faiss_index(
        embeddings=embeddings,
        validate=True,
        expected_dim=DEFAULT_INDEX_DIM
    )
    build_time = time.time() - start_time
    print(f"  Index build completed in {build_time:.4f} seconds.")
    print(f"  Indexed vector count (ntotal): {index.ntotal}")
    print(f"  Index dimension (d)          : {index.d}")
    print(f"  Index metric type            : METRIC_INNER_PRODUCT (faiss.IndexFlatIP)")

    print("\n3. Persisting FAISS index...")
    save_faiss_index(index=index, index_path=index_path, overwrite=overwrite)
    print(f"  Successfully saved FAISS index to: {index_path}")
    print("=" * 70)
    return index

def run_verify(
    index_path: Path = DEFAULT_FAISS_INDEX_PATH,
    metadata_path: Path = DEFAULT_METADATA_PATH,
    embeddings_path: Path = DEFAULT_EMBEDDINGS_PATH
):
    print("=" * 70)
    print("FAISS INDEX ARTIFACT VERIFICATION")
    print("=" * 70)
    print(f"FAISS Index Path : {index_path}")
    print(f"Metadata Path    : {metadata_path}")
    print(f"Embeddings Path  : {embeddings_path}")

    if not index_path.exists():
        print(f"\nERROR: FAISS index file not found: {index_path}")
        sys.exit(1)
    if not metadata_path.exists():
        print(f"\nERROR: Metadata file not found: {metadata_path}")
        sys.exit(1)
    if not embeddings_path.exists():
        print(f"\nERROR: Embeddings file not found: {embeddings_path}")
        sys.exit(1)

    # 1. Load metadata
    with open(metadata_path, "r", encoding="utf-8") as f:
        metadata = json.load(f)
    paper_ids = metadata.get("paper_ids", [])
    expected_count = len(paper_ids)

    # 2. Load embeddings to verify alignment
    embeddings = np.load(embeddings_path)
    emb_count, emb_dim = embeddings.shape

    # 3. Load FAISS index
    index = load_faiss_index(
        index_path=index_path,
        expected_dim=DEFAULT_INDEX_DIM,
        expected_ntotal=expected_count
    )

    # Consistency checks
    print("\n--- CONSISTENCY METRICS ---")
    print(f"  Embedding Matrix Row Count : {emb_count}")
    print(f"  Metadata Paper ID Count    : {expected_count}")
    print(f"  FAISS Index ntotal         : {index.ntotal}")
    print(f"  FAISS Index Dimension      : {index.d}")
    print(f"  Model Name                 : {metadata.get('model_name')}")

    assert emb_count == expected_count == index.ntotal, (
        f"Mismatch: embeddings ({emb_count}) != metadata ({expected_count}) != index ({index.ntotal})"
    )
    assert emb_dim == index.d == DEFAULT_INDEX_DIM, (
        f"Dimension mismatch: embeddings ({emb_dim}) != index ({index.d}) != expected ({DEFAULT_INDEX_DIM})"
    )

    print("\nSTATUS: ARTIFACT INTEGRITY & ROW ALIGNMENT VERIFIED.")
    print("=" * 70)
    return index, metadata

def run_query_validation(
    index_path: Path = DEFAULT_FAISS_INDEX_PATH,
    metadata_path: Path = DEFAULT_METADATA_PATH,
    top_k: int = 5
):
    print("=" * 70)
    print("INDEPENDENT FAISS SEMANTIC RETRIEVAL VALIDATION")
    print("=" * 70)

    index, metadata = run_verify(index_path=index_path, metadata_path=metadata_path)
    paper_ids = metadata.get("paper_ids", [])
    model_name = metadata.get("model_name", "BAAI/bge-base-en-v1.5")

    print(f"\nLoading SentenceTransformer model '{model_name}' for query encoding...")
    model = SentenceTransformer(model_name)

    db = SessionLocal()
    try:
        for q_idx, query_text in enumerate(SANITY_TEST_QUERIES, start=1):
            print(f"\n{'='*20} QUERY {q_idx}: \"{query_text}\" {'='*20}")
            
            # Encode query with L2-normalization (BGE prefix if applicable)
            formatted_query = f"Represent this sentence for searching relevant passages: {query_text}" if "bge" in model_name.lower() else query_text
            query_emb = model.encode(formatted_query, normalize_embeddings=True, convert_to_numpy=True).astype(np.float32)
            
            # Search FAISS index
            scores, indices = search_faiss_index(index=index, query_vector=query_emb, top_k=top_k)
            mapped_results = map_faiss_results(row_indices=indices, scores=scores, paper_ids=paper_ids)

            # Retrieve titles from DB for rich display
            for res in mapped_results:
                paper = db.query(Paper).filter(Paper.id == res["paper_id"]).first()
                title = paper.title if paper else "Title Not Found"
                categories = paper.keywords if paper else "N/A"
                print(
                    f"  Rank {res['rank']}: FAISS Row={res['row_index']:4d} | "
                    f"DB Paper.id={res['paper_id']:4d} | "
                    f"Score={res['score']:.4f} | "
                    f"Cats=[{categories}] | "
                    f"Title: {title[:75]}..."
                )
            
            # Verify results
            assert len(mapped_results) == top_k, f"Expected {top_k} results"
            for res in mapped_results:
                assert np.isfinite(res["score"]), "Score must be finite"
                assert -1.0 <= res["score"] <= 1.01, f"Cosine similarity score out of range: {res['score']}"
                assert 0 <= res["row_index"] < index.ntotal, f"Row index out of range: {res['row_index']}"

        print("\n" + "=" * 70)
        print("ALL 4 SANITY QUERIES SUCCESSFULLY VALIDATED ON REAL FAISS INDEX.")
        print("=" * 70)
    finally:
        db.close()

def main():
    parser = argparse.ArgumentParser(
        description="FAISS Index Construction and Validation Tool for Paper Embeddings"
    )
    parser.add_argument(
        "--build",
        action="store_true",
        help="Build and persist FAISS index from existing corpus embedding artifact."
    )
    parser.add_argument(
        "--verify",
        action="store_true",
        help="Verify persisted FAISS index against embeddings and metadata artifacts."
    )
    parser.add_argument(
        "--query-test",
        action="store_true",
        help="Execute the 4 semantic sanity test queries on the persisted FAISS index."
    )
    parser.add_argument(
        "--overwrite",
        action="store_true",
        help="Explicitly overwrite existing FAISS index artifact if present."
    )
    parser.add_argument(
        "--index-path",
        type=str,
        default=str(DEFAULT_FAISS_INDEX_PATH),
        help=f"Path for FAISS index file (default: {DEFAULT_FAISS_INDEX_PATH})"
    )
    parser.add_argument(
        "--embeddings-path",
        type=str,
        default=str(DEFAULT_EMBEDDINGS_PATH),
        help=f"Path to embeddings .npy file (default: {DEFAULT_EMBEDDINGS_PATH})"
    )
    parser.add_argument(
        "--metadata-path",
        type=str,
        default=str(DEFAULT_METADATA_PATH),
        help=f"Path to metadata .json file (default: {DEFAULT_METADATA_PATH})"
    )

    args = parser.parse_args()

    index_p = Path(args.index_path)
    embeddings_p = Path(args.embeddings_path)
    metadata_p = Path(args.metadata_path)

    if args.query_test:
        run_query_validation(index_path=index_p, metadata_path=metadata_p)
    elif args.verify:
        run_verify(index_path=index_p, metadata_path=metadata_p, embeddings_path=embeddings_p)
    else:
        # Default action is build
        run_build(
            embeddings_path=embeddings_p,
            metadata_path=metadata_p,
            index_path=index_p,
            overwrite=args.overwrite
        )

if __name__ == "__main__":
    main()
