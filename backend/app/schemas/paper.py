from typing import Optional
from datetime import datetime
from pydantic import BaseModel, ConfigDict

class PaperBase(BaseModel):
    title: str
    source: Optional[str] = None
    external_id: Optional[str] = None
    authors: Optional[str] = None
    abstract: Optional[str] = None
    publication_year: Optional[int] = None
    venue: Optional[str] = None
    doi: Optional[str] = None
    url: Optional[str] = None
    keywords: Optional[str] = None

class PaperCreate(PaperBase):
    pass

class PaperResponse(PaperBase):
    id: int
    created_at: Optional[datetime] = None

    model_config = ConfigDict(from_attributes=True)

class PaperSearchResult(PaperResponse):
    relevance_score: Optional[float] = None
    semantic_score: Optional[float] = None
    hybrid_score: Optional[float] = None
    lexical_rank: Optional[int] = None
    semantic_rank: Optional[int] = None
    reranker_score: Optional[float] = None
    abstract_snippet: Optional[str] = None
