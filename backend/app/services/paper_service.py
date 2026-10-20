from typing import Optional, List, Dict, Any, Union
from sqlalchemy.orm import Session
from sqlalchemy import func, desc

from app.models.paper import Paper, SearchHistory
from app.schemas.paper import PaperSearchResult
from app.schemas.search import DashboardResponse, SearchHistoryItem
from app.schemas.research_input import ResearchInput, ResearchInputType
from app.services.retrieval import execute_keyword_retrieval
from app.services.semantic_retrieval import execute_semantic_retrieval
from app.services.hybrid_retrieval import get_hybrid_retrieval_service
from app.services.input_processor import process_research_input

class PaperService:
    def __init__(self, db: Session):
        self.db = db

    def get_dashboard_data(self, recent_limit: int = 5) -> DashboardResponse:
        """Fetch summary statistics and recent search queries for the dashboard."""
        total_papers = self.db.query(func.count(Paper.id)).scalar() or 0
        total_searches = self.db.query(func.count(SearchHistory.id)).scalar() or 0
        
        recent_history_records = (
            self.db.query(SearchHistory)
            .order_by(desc(SearchHistory.searched_at))
            .limit(recent_limit)
            .all()
        )
        
        recent_searches = [
            SearchHistoryItem(
                id=item.id,
                query=item.query,
                searched_at=item.searched_at
            )
            for item in recent_history_records
        ]
        
        return DashboardResponse(
            total_papers=total_papers,
            total_searches=total_searches,
            recent_searches=recent_searches
        )

    def search_papers(
        self,
        research_input: Union[ResearchInput, str],
        top_k: int = 5,
        mode: str = "lexical"
    ) -> List[PaperSearchResult]:
        """
        Record search in history (safely bounded for MySQL storage),
        and execute retrieval based on mode ('lexical', 'semantic', or 'hybrid') using the complete research text.
        """
        # Ensure we have a valid ResearchInput instance
        if isinstance(research_input, str):
            processed_input = process_research_input(research_input)
        else:
            processed_input = research_input

        # 1. Record search history (bound to 500 chars for MySQL column safety)
        history_entry = SearchHistory(query=processed_input.text[:500])
        self.db.add(history_entry)
        self.db.commit()

        # 2. Execute retrieval based on mode
        if mode == "semantic":
            results = execute_semantic_retrieval(db=self.db, query=processed_input, top_k=top_k)
            for r in results:
                r.semantic_score = r.relevance_score
            return results
        elif mode == "hybrid":
            hybrid_service = get_hybrid_retrieval_service()
            hybrid_results = hybrid_service.search_hybrid(db=self.db, query=processed_input, top_k=top_k)
            results: List[PaperSearchResult] = []
            for item in hybrid_results:
                results.append(
                    PaperSearchResult(
                        id=item.paper.id,
                        source=item.paper.source,
                        external_id=item.paper.external_id,
                        title=item.paper.title,
                        authors=item.paper.authors,
                        abstract=item.paper.abstract,
                        publication_year=item.paper.publication_year,
                        venue=item.paper.venue,
                        doi=item.paper.doi,
                        url=item.paper.url,
                        keywords=item.paper.keywords,
                        created_at=item.paper.created_at,
                        relevance_score=None,
                        semantic_score=None,
                        hybrid_score=item.hybrid_score,
                        lexical_rank=item.lexical_rank,
                        semantic_rank=item.semantic_rank,
                        reranker_score=item.reranker_score,
                        abstract_snippet=item.abstract_snippet
                    )
                )
            return results
        else:
            all_papers = self.db.query(Paper).all()
            results = execute_keyword_retrieval(all_papers, query=processed_input, top_k=top_k)
            return results

    def get_paper_by_id(self, paper_id: int) -> Optional[Paper]:
        """Retrieve full details of a specific paper by its ID."""
        return self.db.query(Paper).filter(Paper.id == paper_id).first()
