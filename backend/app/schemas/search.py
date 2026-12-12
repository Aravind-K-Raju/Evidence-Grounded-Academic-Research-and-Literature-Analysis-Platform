from typing import List, Optional, Literal
from datetime import datetime
from pydantic import BaseModel, Field, field_validator, model_validator, ConfigDict
from app.schemas.paper import PaperSearchResult
from app.schemas.research_input import ResearchInput, ResearchInputType

class SearchRequest(BaseModel):
    query: Optional[str] = Field(default=None, max_length=5000, description="Search query or research text")
    text: Optional[str] = Field(default=None, max_length=5000, description="Alternative field for research text")
    input_type: Optional[ResearchInputType] = Field(
        default=None,
        description="Type of input: single_line or paragraph"
    )
    top_k: int = Field(default=5, ge=1, le=20, description="Number of top results to retrieve")
    mode: Literal["lexical", "semantic", "hybrid"] = Field(
        default="lexical",
        description="Retrieval mode: lexical (default), semantic, or hybrid."
    )

    @model_validator(mode="after")
    def validate_input_present(self):
        raw = self.query or self.text
        if raw is None or not raw.strip():
            raise ValueError("Search query cannot be empty or whitespace only")
        return self

    def get_raw_text(self) -> str:
        """Helper to return the non-empty query or text string."""
        return (self.query or self.text or "").strip()

class SearchResponse(BaseModel):
    query: str
    input_type: str = "single_line"
    mode: str = "lexical"
    result_count: int
    top_k: int
    papers: List[PaperSearchResult]

class SearchHistoryItem(BaseModel):
    id: int
    query: str
    mode: Optional[str] = "lexical"
    top_k: Optional[int] = 10
    input_type: Optional[str] = "single_line"
    searched_at: datetime

    model_config = ConfigDict(from_attributes=True)

from app.schemas.insights import ResearchInsightsResponse

class DashboardResponse(BaseModel):
    total_papers: int
    total_searches: int
    recent_searches: List[SearchHistoryItem]
    insights: Optional[ResearchInsightsResponse] = None

