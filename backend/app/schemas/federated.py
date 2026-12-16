from typing import List, Optional
from pydantic import BaseModel, Field, field_validator, ConfigDict


class FederatedPaperResult(BaseModel):
    """
    Unified in-memory representation of a research paper retrieved from
    the local corpus, OpenAlex, or both (deduplicated).
    """
    title: str = Field(..., description="Title of the research paper")
    abstract: Optional[str] = Field(default=None, description="Paper abstract text")
    authors: Optional[str] = Field(default=None, description="Formatted author names string")
    publication_year: Optional[int] = Field(default=None, description="Year of publication")
    venue: Optional[str] = Field(default=None, description="Journal, conference, or repository host")
    doi: Optional[str] = Field(default=None, description="Digital Object Identifier")
    source_url: Optional[str] = Field(default=None, description="Direct URL to landing page or source")
    keywords: Optional[str] = Field(default=None, description="Associated academic keywords or topics")
    citation_count: Optional[int] = Field(default=None, description="Citation count if known")
    source: str = Field(
        ...,
        description="Originating source provenance: 'local', 'openalex', or 'both' (deduplicated)"
    )
    local_paper_id: Optional[int] = Field(
        default=None,
        description="Genuine local database primary key ID, populated ONLY when a local DB record exists"
    )
    openalex_id: Optional[str] = Field(
        default=None,
        description="OpenAlex canonical ID, populated ONLY when an OpenAlex record exists"
    )
    reranker_score: Optional[float] = Field(
        default=None,
        description="Relevance score assigned by the cross-encoder reranker (higher indicates higher relevance)"
    )

    model_config = ConfigDict(from_attributes=True)


class FederatedSearchRequest(BaseModel):
    """Request payload for federated paper search across local corpus and OpenAlex."""
    query: str = Field(
        ...,
        min_length=1,
        max_length=5000,
        description="Search query, research topic, or research description"
    )
    limit: int = Field(
        default=10,
        ge=1,
        le=50,
        description="Maximum number of federated results to return (1-50)"
    )

    @field_validator("query")
    @classmethod
    def validate_query_not_blank(cls, v: str) -> str:
        clean = v.strip()
        if not clean:
            raise ValueError("Search query cannot be empty or contain only whitespace.")
        return clean


class FederatedSearchResponse(BaseModel):
    """Response payload containing unified, deduplicated, and reranked federated results."""
    query: str = Field(..., description="Original search query searched across sources")
    result_count: int = Field(..., ge=0, description="Total number of final reranked results returned")
    limit: int = Field(..., ge=1, le=50, description="Requested result limit")
    sources_searched: List[str] = Field(
        default_factory=list,
        description="List of sources queried (e.g. ['local', 'openalex'])"
    )
    local_count: int = Field(
        default=0,
        ge=0,
        description="Number of raw candidates retrieved from local corpus"
    )
    openalex_count: int = Field(
        default=0,
        ge=0,
        description="Number of raw candidates retrieved from OpenAlex (primary + fallback)"
    )
    openalex_primary_count: int = Field(
        default=0,
        ge=0,
        description="Number of raw OpenAlex candidates returned by the primary query"
    )
    openalex_fallback_count: int = Field(
        default=0,
        ge=0,
        description="Number of raw OpenAlex candidates returned by the low-recall fallback query"
    )
    openalex_fallback_triggered: bool = Field(
        default=False,
        description="Whether a single broader OpenAlex fallback query was executed due to low eligible primary recall"
    )
    openalex_excluded_self_count: int = Field(
        default=0,
        ge=0,
        description="Number of OpenAlex candidates excluded as exact uploaded-paper self-matches"
    )
    eligible_openalex_count: int = Field(
        default=0,
        ge=0,
        description="Eligible OpenAlex-backed candidates remaining after deduplication and self-match exclusion"
    )
    eligible_local_count: int = Field(
        default=0,
        ge=0,
        description="Eligible local-backed candidates remaining after deduplication and self-match exclusion"
    )
    reranked_count: int = Field(
        default=0,
        ge=0,
        description="Number of combined eligible candidates evaluated by the cross-encoder reranker"
    )
    deduplicated_count: int = Field(
        default=0,
        ge=0,
        description="Number of duplicate records detected and merged across sources"
    )
    warnings: List[str] = Field(
        default_factory=list,
        description="Safe diagnostic warnings (e.g. if one source experienced a partial failure)"
    )
    papers: List[FederatedPaperResult] = Field(
        default_factory=list,
        description="Unified, deduplicated, and reranked research papers"
    )
