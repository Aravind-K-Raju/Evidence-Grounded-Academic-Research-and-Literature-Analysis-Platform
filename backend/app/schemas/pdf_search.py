from typing import List, Literal, Optional
from pydantic import BaseModel, Field
from app.schemas.federated import FederatedPaperResult


class TopicProblemRepresentation(BaseModel):
    """Structured method-agnostic representation of the uploaded paper's topic and problem."""

    research_topic: str = Field(..., min_length=2, max_length=250)
    central_problem: str = Field(..., min_length=5, max_length=600)
    research_objective: str = Field(..., min_length=5, max_length=600)
    research_context: str = Field(default="", max_length=400)
    search_query: str = Field(..., min_length=3, max_length=400)
    broad_search_query: str = Field(default="", max_length=400)
    paper_title: str = Field(default="", max_length=400)


class PreparedPdfQuery(BaseModel):
    """Prepared search query along with transparency metadata for LLM or fallback mode."""

    research_topic: str
    research_problem: str
    research_objective: str
    research_context: str = ""
    search_query: str
    broad_search_query: str = ""
    rerank_query: str = ""
    preparation_method: Literal["llm_gemini", "fallback_extractive"]
    fallback_reason: Optional[str] = None
    model_used: Optional[str] = None
    transient_paper_title: Optional[str] = Field(default=None, exclude=True)


class PdfSearchResponse(BaseModel):
    """Unified response payload returned by POST /api/search/pdf."""

    query: str
    prepared_query: str
    research_topic: str
    research_problem: str
    research_objective: str
    research_context: str = ""
    preparation_method: Literal["llm_gemini", "fallback_extractive"]
    fallback_reason: Optional[str] = None
    source_filename: str
    extracted_page_count: int = Field(..., ge=1)
    input_type: str = "pdf"
    mode: str = "federated"
    top_k: int = Field(..., ge=1, le=50)
    result_count: int = Field(..., ge=0)
    sources_searched: List[str] = Field(default_factory=list)
    local_count: int = Field(default=0, ge=0)
    openalex_count: int = Field(default=0, ge=0)
    openalex_primary_count: int = Field(default=0, ge=0)
    openalex_fallback_count: int = Field(default=0, ge=0)
    openalex_fallback_triggered: bool = Field(default=False)
    openalex_excluded_self_count: int = Field(default=0, ge=0)
    eligible_openalex_count: int = Field(default=0, ge=0)
    eligible_local_count: int = Field(default=0, ge=0)
    reranked_count: int = Field(default=0, ge=0)
    deduplicated_count: int = Field(default=0, ge=0)
    warnings: List[str] = Field(default_factory=list)
    papers: List[FederatedPaperResult] = Field(default_factory=list)
