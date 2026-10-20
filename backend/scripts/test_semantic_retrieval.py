import logging
import os
import sys
import time
from pathlib import Path
from typing import List

# Add backend directory to sys.path
backend_dir = Path(__file__).resolve().parent.parent
if str(backend_dir) not in sys.path:
    sys.path.insert(0, str(backend_dir))

from dotenv import load_dotenv
load_dotenv(dotenv_path=backend_dir / ".env")

from app.database.connection import SessionLocal
from app.models.paper import Paper
from app.services.semantic_retrieval import (
    SemanticRetrievalService,
    get_semantic_retrieval_service,
    MAX_QUERY_LENGTH
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s"
)
logger = logging.getLogger("test_semantic_retrieval")

TEST_QUERIES = [
    ("A. Specific technical query", "transformer models for medical image classification"),
    ("B. Natural-language research query", "I am interested in transformer-based approaches for medical image classification, especially methods that improve classification performance when only a limited amount of labelled medical data is available."),
    ("C. NLP query", "natural language processing for healthcare"),
    ("D. Graph query", "graph neural networks for node classification"),
    ("E. Broader research query", "deep learning methods for analyzing medical data"),
    ("F. Cross-domain query", "machine learning methods for scientific discovery"),
]

def run_semantic_retrieval_suite():
    print("=" * 80)
    print("INDEPENDENT END-TO-END SEMANTIC RETRIEVAL TEST ON REAL 1,350-PAPER CORPUS")
    print("=" * 80)

    db = SessionLocal()
    try:
        service = get_semantic_retrieval_service()
        paper_ids = service.paper_ids
        print(f"Total Papers in Semantic Index : {len(paper_ids)}")
        print(f"Embedding Model                : {service.model_name}")
        print(f"Index Dimension                : {service.index.d}")
        print(f"Index Total Vectors            : {service.index.ntotal}")

        # 1. Test 6 Query Categories (top_k=5)
        print("\n" + "#" * 80)
        print("STAGE 1: EVALUATING 6 DIVERSE QUERY CATEGORIES (top_k=5)")
        print("#" * 80)

        for category_name, query_text in TEST_QUERIES:
            print(f"\n--- {category_name} ---")
            print(f"Query: \"{query_text}\"")

            start_t = time.time()
            results = service.search_semantic(db=db, query=query_text, top_k=5)
            elapsed_ms = (time.time() - start_t) * 1000.0

            assert len(results) == 5, f"Expected 5 results, got {len(results)}"

            returned_ids = set()
            prev_score = float("inf")

            for rank, item in enumerate(results, start=1):
                # Assertions for integrity
                assert item.id not in returned_ids, f"Duplicate paper ID {item.id} returned!"
                returned_ids.add(item.id)
                assert item.relevance_score <= prev_score + 1e-5, f"Scores not descending: {prev_score} -> {item.relevance_score}"
                prev_score = item.relevance_score
                assert -1.0 <= item.relevance_score <= 1.01, f"Score out of bounds: {item.relevance_score}"
                assert item.title and len(item.title) > 0, "Missing paper title!"

                # Verify against database record
                db_paper = db.query(Paper).filter(Paper.id == item.id).first()
                assert db_paper is not None, f"Paper ID {item.id} does not exist in MySQL database!"
                assert db_paper.title == item.title, "Title mismatch between service and database!"

                print(
                    f"  Rank {rank}: DB Paper.id={item.id:4d} | "
                    f"Score={item.relevance_score:.4f} | "
                    f"Year={item.publication_year or 'N/A'} | "
                    f"Cats=[{item.keywords or 'N/A'}]\n"
                    f"         Title: {item.title[:85]}..."
                )
            print(f"  Retrieval latency: {elapsed_ms:.2f} ms | All 5 results verified against MySQL.")

        # 2. Test top_k Behavior
        print("\n" + "#" * 80)
        print("STAGE 2: TESTING top_k BEHAVIOR (top_k = 1, 5, 10)")
        print("#" * 80)
        test_q = "transformer models for medical image classification"

        results_k1 = service.search_semantic(db=db, query=test_q, top_k=1)
        results_k5 = service.search_semantic(db=db, query=test_q, top_k=5)
        results_k10 = service.search_semantic(db=db, query=test_q, top_k=10)

        print(f"  top_k = 1  returned {len(results_k1)} result(s). Top ID: {results_k1[0].id}, Score: {results_k1[0].relevance_score}")
        print(f"  top_k = 5  returned {len(results_k5)} result(s). Top ID: {results_k5[0].id}, Score: {results_k5[0].relevance_score}")
        print(f"  top_k = 10 returned {len(results_k10)} result(s). Top ID: {results_k10[0].id}, Score: {results_k10[0].relevance_score}")

        assert len(results_k1) == 1
        assert len(results_k5) == 5
        assert len(results_k10) == 10

        # Verify top 1 is identical across all k
        assert results_k1[0].id == results_k5[0].id == results_k10[0].id
        assert results_k1[0].relevance_score == results_k5[0].relevance_score == results_k10[0].relevance_score

        # Verify top 5 matches top 5 of top 10
        for i in range(5):
            assert results_k5[i].id == results_k10[i].id
            assert results_k5[i].relevance_score == results_k10[i].relevance_score
        print("  top_k consistency verified: Rank ordering is strictly stable.")

        # 3. Test Empty and Invalid Inputs
        print("\n" + "#" * 80)
        print("STAGE 3: TESTING INPUT VALIDATION (empty, whitespace, max length)")
        print("#" * 80)

        try:
            service.search_semantic(db=db, query="")
            assert False, "Empty query should have raised ValueError!"
        except ValueError as e:
            print(f"  [PASS] Empty query correctly rejected: {e}")

        try:
            service.search_semantic(db=db, query="   \n\t  ")
            assert False, "Whitespace query should have raised ValueError!"
        except ValueError as e:
            print(f"  [PASS] Whitespace-only query correctly rejected: {e}")

        try:
            service.search_semantic(db=db, query="a" * (MAX_QUERY_LENGTH + 1))
            assert False, "Over-length query should have raised ValueError!"
        except ValueError as e:
            print(f"  [PASS] Query exceeding {MAX_QUERY_LENGTH} chars correctly rejected: {e}")

        try:
            service.search_semantic(db=db, query="valid query", top_k=0)
            assert False, "top_k=0 should have raised ValueError!"
        except ValueError as e:
            print(f"  [PASS] Invalid top_k (< 1) correctly rejected: {e}")

        print("\n" + "=" * 80)
        print("ALL REAL-CORPUS SEMANTIC RETRIEVAL VALIDATION TESTS PASSED.")
        print("=" * 80)

    finally:
        db.close()

if __name__ == "__main__":
    run_semantic_retrieval_suite()
