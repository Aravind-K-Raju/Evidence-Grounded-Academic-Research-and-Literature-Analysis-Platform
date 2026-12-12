from typing import List, Optional
from pydantic import BaseModel, Field, field_validator, ConfigDict


class OpenAlexPaperResult(BaseModel):
    """Normalized research paper metadata retrieved live from OpenAlex."""
    openalex_id: str = Field(..., description="OpenAlex canonical identifier URL or ID")
    title: str = Field(..., description="Title of the research paper")
    abstract: str = Field(..., description="Reconstructed text abstract of the paper")
    authors: List[str] = Field(default_factory=list, description="List of author full names")
    authors_display: Optional[str] = Field(default=None, description="Formatted author names string")
    publication_year: Optional[int] = Field(default=None, description="Year of publication")
    doi: Optional[str] = Field(default=None, description="Digital Object Identifier URL or code")
    venue: Optional[str] = Field(default=None, description="Journal, conference, or repository host")
    topics: List[str] = Field(default_factory=list, description="Academic topics assigned to the paper")
    keywords: List[str] = Field(default_factory=list, description="Associated academic keywords")
    citation_count: int = Field(default=0, ge=0, description="Number of times cited in scholarly works")
    source_url: Optional[str] = Field(default=None, description="Direct URL to original paper landing page or DOI")
    pdf_url: Optional[str] = Field(default=None, description="Open access direct PDF URL if available")
    source: str = Field(default="OpenAlex", description="Scholarly data source provider")

    model_config = ConfigDict(from_attributes=True)


class LiveSearchRequest(BaseModel):
    """Request payload for live scholarly search."""
    query: str = Field(
        ...,
        min_length=1,
        max_length=5000,
        description="Search query, research keywords, or topic description"
    )
    limit: int = Field(
        default=10,
        ge=1,
        le=50,
        description="Maximum number of works with usable abstracts to retrieve (1-50)"
    )

    @field_validator("query")
    @classmethod
    def validate_query_not_blank(cls, v: str) -> str:
        stripped = v.strip()
        if not stripped:
            raise ValueError("Search query cannot be empty or contain only whitespace.")
        return stripped


class LiveSearchResponse(BaseModel):
    """Response payload containing normalized live search results from OpenAlex."""
    query: str = Field(..., description="Original search query searched against OpenAlex")
    source: str = Field(default="OpenAlex", description="Originating academic database provider")
    result_count: int = Field(..., ge=0, description="Number of normalized works returned")
    limit: int = Field(..., ge=1, le=50, description="Requested result limit")
    total_matching_catalog: Optional[int] = Field(
        default=None,
        description="Total estimated matching works in the OpenAlex catalog"
    )
    papers: List[OpenAlexPaperResult] = Field(
        default_factory=list,
        description="Normalized research papers with validated abstracts"
    )
