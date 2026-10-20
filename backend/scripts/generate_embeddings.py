import argparse
import logging
import os
import sys
import time
from pathlib import Path

# Add backend directory to sys.path
backend_dir = Path(__file__).resolve().parent.parent
if str(backend_dir) not in sys.path:
    sys.path.insert(0, str(backend_dir))

from dotenv import load_dotenv
load_dotenv(dotenv_path=backend_dir / ".env")

from app.database.connection import SessionLocal
from app.services.corpus_embeddings import (
    DEFAULT_BATCH_SIZE,
    DEFAULT_MODEL_NAME,
    DEFAULT_EMBEDDING_DIM,
    generate_corpus_embeddings,
    validate_corpus_embeddings,
    save_corpus_embedding_artifacts,
    load_corpus_embedding_artifacts
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s"
)
logger = logging.getLogger("generate_embeddings")

PROJECT_ROOT = backend_dir.parent
DEFAULT_EMBEDDINGS_PATH = PROJECT_ROOT / "data" / "processed" / "paper_embeddings.npy"
DEFAULT_METADATA_PATH = PROJECT_ROOT / "data" / "processed" / "paper_embedding_metadata.json"

def run_generate(
    batch_size: int = DEFAULT_BATCH_SIZE,
    model_name: str = DEFAULT_MODEL_NAME,
    embeddings_path: Path = DEFAULT_EMBEDDINGS_PATH,
    metadata_path: Path = DEFAULT_METADATA_PATH,
    overwrite: bool = False
):
    print("=" * 70)
    print("CORPUS EMBEDDING GENERATION")
    print("=" * 70)
    print(f"Model Name       : {model_name}")
    print(f"Batch Size       : {batch_size}")
    print(f"Embeddings Path  : {embeddings_path}")
    print(f"Metadata Path    : {metadata_path}")
    print(f"Overwrite Flag   : {overwrite}")

    # Check existence before executing heavyweight model inference
    if (embeddings_path.exists() or metadata_path.exists()) and not overwrite:
        print("\nERROR: Corpus embedding artifact already exists.")
        print(f"  Embeddings exists: {embeddings_path.exists()} -> {embeddings_path}")
        print(f"  Metadata exists  : {metadata_path.exists()} -> {metadata_path}")
        print("\nTo replace existing artifacts, run with the --overwrite flag.")
        sys.exit(1)

    db = SessionLocal()
    start_time = time.time()
    try:
        embeddings, metadata = generate_corpus_embeddings(
            db=db,
            model_name=model_name,
            batch_size=batch_size,
            show_progress=True
        )

        elapsed = time.time() - start_time
        print(f"\nEmbedding generation completed in {elapsed:.2f} seconds.")

        # Immediate validation
        print("\nValidating generated corpus embeddings...")
        diagnostics = validate_corpus_embeddings(
            embeddings=embeddings,
            metadata=metadata,
            expected_count=len(metadata["paper_ids"]),
            expected_dim=DEFAULT_EMBEDDING_DIM
        )

        print("\n--- VALIDATION DIAGNOSTICS ---")
        print(f"  Paper Count       : {diagnostics['paper_count']}")
        print(f"  Embedding Dim     : {diagnostics['embedding_dim']}")
        print(f"  Matrix Shape      : {embeddings.shape}")
        print(f"  Data Type         : {diagnostics['dtype']}")
        print(f"  Normalization     : {diagnostics['normalization']}")
        print(f"  L2 Norm (Min)     : {diagnostics['norm_min']:.6f}")
        print(f"  L2 Norm (Max)     : {diagnostics['norm_max']:.6f}")
        print(f"  L2 Norm (Mean)    : {diagnostics['norm_mean']:.6f}")
        print(f"  All Finite Values : {diagnostics['is_valid']}")

        # Persist artifacts
        save_corpus_embedding_artifacts(
            embeddings=embeddings,
            metadata=metadata,
            embeddings_path=embeddings_path,
            metadata_path=metadata_path,
            overwrite=overwrite
        )

        print("\nArtifacts successfully persisted:")
        print(f"  -> {embeddings_path}")
        print(f"  -> {metadata_path}")
        print("=" * 70)
        return diagnostics
    finally:
        db.close()

def run_verify(
    embeddings_path: Path = DEFAULT_EMBEDDINGS_PATH,
    metadata_path: Path = DEFAULT_METADATA_PATH
):
    print("=" * 70)
    print("CORPUS EMBEDDING ARTIFACT VERIFICATION")
    print("=" * 70)
    print(f"Embeddings Path : {embeddings_path}")
    print(f"Metadata Path   : {metadata_path}")

    if not embeddings_path.exists():
        print(f"\nERROR: Embeddings file not found: {embeddings_path}")
        sys.exit(1)

    if not metadata_path.exists():
        print(f"\nERROR: Metadata file not found: {metadata_path}")
        sys.exit(1)

    embeddings, metadata, diagnostics = load_corpus_embedding_artifacts(
        embeddings_path=embeddings_path,
        metadata_path=metadata_path,
        validate=True
    )

    print("\n--- ARTIFACT METRICS ---")
    print(f"  Model Name       : {metadata.get('model_name')}")
    print(f"  Generated At     : {metadata.get('generated_at_utc')}")
    print(f"  Number of Papers : {diagnostics['paper_count']}")
    print(f"  Embedding Dim    : {diagnostics['embedding_dim']}")
    print(f"  Matrix Shape     : {embeddings.shape}")
    print(f"  Data Type        : {diagnostics['dtype']}")
    print(f"  L2 Norm (Min)    : {diagnostics['norm_min']:.6f}")
    print(f"  L2 Norm (Max)    : {diagnostics['norm_max']:.6f}")
    print(f"  L2 Norm (Mean)   : {diagnostics['norm_mean']:.6f}")
    print(f"  First 3 Paper IDs: {metadata.get('paper_ids')[:3]}")
    print(f"  Last 3 Paper IDs : {metadata.get('paper_ids')[-3:]}")
    print(f"\nSTATUS: ALL VALIDATION CHECKS PASSED.")
    print("=" * 70)
    return diagnostics

def main():
    parser = argparse.ArgumentParser(
        description="Corpus Embedding Generation and Validation Tool"
    )
    parser.add_argument(
        "--generate",
        action="store_true",
        help="Generate corpus embeddings from database and persist artifacts."
    )
    parser.add_argument(
        "--verify",
        action="store_true",
        help="Verify and validate existing corpus embedding artifacts."
    )
    parser.add_argument(
        "--batch-size",
        type=int,
        default=DEFAULT_BATCH_SIZE,
        help=f"Batch size for embedding model inference (default: {DEFAULT_BATCH_SIZE})"
    )
    parser.add_argument(
        "--model-name",
        type=str,
        default=DEFAULT_MODEL_NAME,
        help=f"SentenceTransformer model identifier (default: {DEFAULT_MODEL_NAME})"
    )
    parser.add_argument(
        "--embeddings-path",
        type=str,
        default=str(DEFAULT_EMBEDDINGS_PATH),
        help=f"Output path for embeddings .npy file (default: {DEFAULT_EMBEDDINGS_PATH})"
    )
    parser.add_argument(
        "--metadata-path",
        type=str,
        default=str(DEFAULT_METADATA_PATH),
        help=f"Output path for metadata .json file (default: {DEFAULT_METADATA_PATH})"
    )
    parser.add_argument(
        "--overwrite",
        action="store_true",
        help="Explicitly overwrite existing embedding artifacts if present."
    )

    args = parser.parse_args()

    embeddings_p = Path(args.embeddings_path)
    metadata_p = Path(args.metadata_path)

    if args.verify:
        run_verify(embeddings_path=embeddings_p, metadata_path=metadata_p)
    else:
        # Default action is generate
        run_generate(
            batch_size=args.batch_size,
            model_name=args.model_name,
            embeddings_path=embeddings_p,
            metadata_path=metadata_p,
            overwrite=args.overwrite
        )

if __name__ == "__main__":
    main()
