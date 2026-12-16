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

from app.services.insight_service import InsightService

class PaperService:
    def __init__(self, db: Session):
        self.db = db

    def get_dashboard_data(
        self,
        user_id: Optional[int] = None,
        recent_limit: int = 5,
        include_insights: bool = True
    ) -> DashboardResponse:
        """Fetch summary statistics, recent search queries, and corpus research insights."""
        total_papers = self.db.query(func.count(Paper.id)).scalar() or 0
        
        if user_id is not None:
            total_searches = (
                self.db.query(func.count(SearchHistory.id))
                .filter(SearchHistory.user_id == user_id)
                .scalar()
                or 0
            )
            recent_history_records = (
                self.db.query(SearchHistory)
                .filter(SearchHistory.user_id == user_id)
                .order_by(desc(SearchHistory.searched_at))
                .limit(recent_limit)
                .all()
            )
        else:
            total_searches = 0
            recent_history_records = []
        
        recent_searches = [
            SearchHistoryItem(
                id=item.id,
                query=item.query,
                mode=getattr(item, "mode", "lexical") or "lexical",
                top_k=getattr(item, "top_k", 10) or 10,
                input_type=getattr(item, "input_type", "single_line") or "single_line",
                searched_at=item.searched_at
            )
            for item in recent_history_records
        ]

        insights = None
        if include_insights:
            try:
                insight_service = InsightService(self.db)
                insights = insight_service.get_insights()
            except Exception as e:
                # Graceful degradation: never fail the primary dashboard if insights fail
                insights = None
        
        return DashboardResponse(
            total_papers=total_papers,
            total_searches=total_searches,
            recent_searches=recent_searches,
            insights=insights
        )

    def search_papers(
        self,
        research_input: Union[ResearchInput, str],
        user_id: Optional[int] = None,
        top_k: int = 5,
        mode: str = "lexical",
        rerank_query: Optional[str] = None,
    ) -> List[PaperSearchResult]:
        """
        Record search in user's history (safely bounded for MySQL storage),
        and execute retrieval based on mode ('lexical', 'semantic', or 'hybrid') using the complete research text.
        """
        # Ensure we have a valid ResearchInput instance
        if isinstance(research_input, str):
            processed_input = process_research_input(research_input)
        else:
            processed_input = research_input

        # 1. Record search history linked to user_id if authenticated
        if user_id is not None:
            input_type_val = (
                processed_input.input_type.value
                if hasattr(processed_input, "input_type") and hasattr(processed_input.input_type, "value")
                else "single_line"
            )
            history_entry = SearchHistory(
                user_id=user_id,
                query=processed_input.text[:500],
                mode=mode,
                top_k=top_k,
                input_type=input_type_val
            )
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
            if rerank_query:
                hybrid_results = hybrid_service.search_hybrid(
                    db=self.db,
                    query=processed_input,
                    top_k=top_k,
                    rerank_query=rerank_query,
                )
            else:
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

    def get_papers(self, limit: int = 10) -> List[Paper]:
        """Retrieve a list of papers from the local corpus."""
        return self.db.query(Paper).order_by(Paper.id.asc()).limit(limit).all()
