import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from app.database.connection import SessionLocal
from app.services.hybrid_retrieval import get_hybrid_retrieval_service, compute_candidate_pool_size
from app.services.retrieval import execute_keyword_retrieval
from app.services.semantic_retrieval import execute_semantic_retrieval
from app.models.paper import Paper


def main():
    query = sys.argv[1] if len(sys.argv) > 1 else "graph neural networks for node classification"
    top_k = int(sys.argv[2]) if len(sys.argv) > 2 else 5
    candidate_k = compute_candidate_pool_size(top_k)

    print("=" * 80)
    print("HYBRID RETRIEVAL VERIFICATION (RRF k=60)")
    print("=" * 80)
    print(f"Query:        '{query}'")
    print(f"Top-K:        {top_k}")
    print(f"Candidate-K:  {candidate_k}")
    print("-" * 80)

    db = SessionLocal()
    try:
        # 1. Candidate lists inspection
        all_papers = db.query(Paper).all()
        lexical_candidates = execute_keyword_retrieval(all_papers, query=query, top_k=candidate_k)
        semantic_candidates = execute_semantic_retrieval(db, query=query, top_k=candidate_k)

        print(f"Lexical candidates retrieved:  {len(lexical_candidates)}")
        print(f"Semantic candidates retrieved: {len(semantic_candidates)}")
        print("-" * 80)

        # 2. Hybrid Search
        service = get_hybrid_retrieval_service()
        results = service.search_hybrid(db, query=query, top_k=top_k)

        print(f"{'Rank':<5} {'ID':<6} {'Hybrid':<10} {'Lex Rank':<10} {'Sem Rank':<10} {'Title'}")
        print("-" * 80)
        for rank, res in enumerate(results, start=1):
            lex_str = str(res.lexical_rank) if res.lexical_rank is not None else "-"
            sem_str = str(res.semantic_rank) if res.semantic_rank is not None else "-"
            print(f"#{rank:<4} {res.id:<6} {res.hybrid_score:<10.6f} {lex_str:<10} {sem_str:<10} {res.title[:45]}...")

        print("=" * 80)
    finally:
        db.close()


if __name__ == "__main__":
    main()
