import argparse
import os
import sys
from pathlib import Path

# Add backend directory to sys.path
backend_dir = Path(__file__).resolve().parent
if str(backend_dir) not in sys.path:
    sys.path.insert(0, str(backend_dir))

from dotenv import load_dotenv
load_dotenv(dotenv_path=backend_dir / ".env")

from app.database.connection import SessionLocal
from app.services.dataset_normalizer import preprocess_arxiv_dataset
from app.services.dataset_importer import import_processed_corpus, remove_demo_records

RAW_DATASET_PATH = backend_dir.parent / "data" / "raw" / "arxiv-papers-scraper.jsonl"
PROCESSED_DATASET_PATH = backend_dir.parent / "data" / "processed" / "arxiv_ai_corpus.jsonl"

def run_preprocess():
    print("=" * 60)
    print("STAGE 1: PREPROCESSING & DETERMINISTIC CORPUS SELECTION")
    print("=" * 60)
    print(f"Raw dataset path       : {RAW_DATASET_PATH}")
    print(f"Processed output path  : {PROCESSED_DATASET_PATH}")

    if not RAW_DATASET_PATH.exists():
        print(f"ERROR: Raw dataset not found at {RAW_DATASET_PATH}")
        sys.exit(1)

    stats = preprocess_arxiv_dataset(
        raw_input_path=RAW_DATASET_PATH,
        processed_output_path=PROCESSED_DATASET_PATH,
        target_total=1350
    )

    print("\n--- PREPROCESSING METRICS ---")
    print(f"Raw records scanned        : {stats['raw_record_count']}")
    print(f"Valid JSON records         : {stats['valid_json_count']}")
    print(f"Malformed records          : {stats['malformed_count']}")
    print(f"Unique arXiv base IDs      : {stats['unique_raw_base_ids']}")
    print(f"Duplicate raw rows         : {stats['duplicate_raw_rows']}")
    print(f"Total eligible papers      : {stats['total_unique_eligible_papers']}")
    print(f"Final selected corpus size : {stats['final_corpus_size']}")
    print(f"Papers with DOIs           : {stats['final_doi_count']}")
    print(f"Papers with journalRef     : {stats['final_venue_count']}")
    print(f"Duplicate DOIs in raw data : {stats['duplicate_dois_in_raw']}")
    
    print("\n--- TARGET CATEGORY BREAKDOWN ---")
    for cat, count in sorted(stats['final_category_distribution'].items()):
        print(f"  {cat:10s}: {count:5d} papers")

    print("\n--- PUBLICATION YEAR BREAKDOWN ---")
    for year, count in stats['final_year_distribution'].items():
        print(f"  {year:6d}: {count:5d} papers")
        
    print(f"\nProcessed corpus saved to: {PROCESSED_DATASET_PATH}")
    return stats

def run_import():
    print("=" * 60)
    print("STAGE 2: DATABASE INGESTION")
    print("=" * 60)
    print(f"Reading from: {PROCESSED_DATASET_PATH}")

    if not PROCESSED_DATASET_PATH.exists():
        print(f"ERROR: Processed dataset not found at {PROCESSED_DATASET_PATH}")
        print("Please run with --preprocess first.")
        sys.exit(1)

    db = SessionLocal()
    try:
        stats = import_processed_corpus(
            processed_file_path=PROCESSED_DATASET_PATH,
            db=db,
            batch_size=250
        )
        print("\n--- INGESTION RESULTS ---")
        print(f"Records read from JSONL : {stats['records_read']}")
        print(f"Records inserted        : {stats['records_inserted']}")
        print(f"Records skipped (exist) : {stats['records_skipped']}")
        print(f"Records failed          : {stats['records_failed']}")
        print(f"Total papers in database: {stats['total_papers_in_db']}")
        return stats
    finally:
        db.close()

def run_clean_demo():
    print("=" * 60)
    print("CLEANUP: REMOVING ARTIFICIAL DEMO RECORDS")
    print("=" * 60)
    db = SessionLocal()
    try:
        deleted_count = remove_demo_records(db)
        print(f"Cleaned up {deleted_count} demo/fixture records from database.")
    finally:
        db.close()

def main():
    parser = argparse.ArgumentParser(
        description="Dataset preprocessing and ingestion tool for arXiv-derived research paper metadata."
    )
    parser.add_argument(
        "--preprocess",
        action="store_true",
        help="Stream raw JSONL, deduplicate, filter target categories, and generate processed corpus."
    )
    parser.add_argument(
        "--import",
        dest="do_import",
        action="store_true",
        help="Import processed corpus into MySQL database idempotently."
    )
    parser.add_argument(
        "--remove-demo-data",
        action="store_true",
        help="Explicitly remove initial artificial demo records from database."
    )
    parser.add_argument(
        "--all",
        action="store_true",
        help="Run preprocessing and database import sequentially."
    )

    args = parser.parse_args()

    if not (args.preprocess or args.do_import or args.remove_demo_data or args.all):
        # Default behavior if no flag passed: run --all
        args.all = True

    if args.remove_demo_data:
        run_clean_demo()

    if args.preprocess or args.all:
        run_preprocess()

    if args.do_import or args.all:
        run_import()

if __name__ == "__main__":
    main()
