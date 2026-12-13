from typing import List, Optional
from pydantic import BaseModel, ConfigDict, Field

class YearDistributionItem(BaseModel):
    year: int = Field(..., description="Publication year")
    count: int = Field(..., description="Number of papers published in this year")

class TopicDistributionItem(BaseModel):
    topic_code: str = Field(..., description="Topic or category code (e.g. cs.LG, cs.AI)")
    topic_name: str = Field(..., description="Human-readable category name")
    paper_count: int = Field(..., description="Number of papers tagged with this topic")

class VenueDistributionItem(BaseModel):
    venue_name: str = Field(..., description="Conference, journal, or repository venue")
    paper_count: int = Field(..., description="Number of papers associated with this venue")

class CorpusOverview(BaseModel):
    total_papers: int = Field(..., description="Total papers present in local database corpus")
    papers_with_abstracts: int = Field(..., description="Papers containing non-empty abstract text")
    papers_without_abstracts: int = Field(..., description="Papers missing abstract text")
    abstract_coverage_percentage: float = Field(..., description="Percentage of papers with usable abstracts")
    year_distribution: List[YearDistributionItem] = Field(default_factory=list)
    top_topics: List[TopicDistributionItem] = Field(default_factory=list)
    top_venues: List[VenueDistributionItem] = Field(default_factory=list)
    total_venues_represented: int = Field(..., description="Total unique venue strings recorded")

class SupportingPaperRef(BaseModel):
    paper_id: int = Field(..., description="Database ID of the supporting paper")
    title: str = Field(..., description="Title of the paper")
    publication_year: Optional[int] = None
    venue: Optional[str] = None

class ResearchGap(BaseModel):
    id: str = Field(..., description="Deterministic unique identifier for this gap insight")
    title: str = Field(..., description="Concise thematic label for the candidate research gap")
    description: str = Field(..., description="Synthesized description of what remains unresolved")
    supporting_papers: List[SupportingPaperRef] = Field(..., description="Actual papers evidencing this gap")
    abstract_excerpt: str = Field(..., description="Verbatim text excerpt from supporting paper abstract")
    gap_reasoning: str = Field(..., description="Explanation of why this excerpt indicates an open gap")
    confidence_score: float = Field(..., description="Defensible evidence strength score (0.0 - 1.0)")
    confidence_level: str = Field(..., description="'High', 'Moderate', or 'Exploratory'")
    confidence_rationale: str = Field(..., description="Justification for the assigned confidence score")
    limitation_notice: str = Field(..., description="Explicit disclaimer noting evidence bounds")

class TechnologyInsight(BaseModel):
    id: str = Field(..., description="Unique ID for technology/method insight")
    name: str = Field(..., description="Standardized technology, model family, or method name")
    category: str = Field(..., description="Taxonomy classification (Architecture, Paradigm, etc.)")
    paper_count: int = Field(..., description="Number of unique corpus papers discussing this technology")
    percentage_of_corpus: float = Field(..., description="Proportion of corpus mentioning this method")
    sample_papers: List[SupportingPaperRef] = Field(..., description="Traceable supporting papers")
    year_distribution: List[YearDistributionItem] = Field(
        default_factory=list,
        description="Unique supporting paper counts grouped by available publication year",
    )
    context_sample: str = Field(..., description="Verbatim excerpt illustrating contextual usage")
    cautionary_note: str = Field(..., description="Warning against interpreting mention as benchmark superiority")


class TechnologySupportingPapersResponse(BaseModel):
    id: str = Field(..., description="Unique ID for technology/method insight")
    name: str = Field(..., description="Standardized technology, model family, or method name")
    category: str = Field(..., description="Taxonomy classification")
    paper_count: int = Field(..., description="Total unique supporting papers matching this entry")
    papers: List[SupportingPaperRef] = Field(
        default_factory=list,
        description="Complete deduplicated list of matching corpus paper references",
    )

class ResearchLimitation(BaseModel):
    id: str = Field(..., description="Unique ID for limitation entry")
    limitation_type: str = Field(..., description="Category: Author-Stated, Empirical Scope, Generalization Boundary")
    summary: str = Field(..., description="Concise summary of the documented constraint")
    abstract_excerpt: str = Field(..., description="Verbatim excerpt containing author-stated limitation")
    paper_id: int = Field(..., description="ID of paper acknowledging this limitation")
    paper_title: str = Field(..., description="Title of paper acknowledging this limitation")
    publication_year: Optional[int] = None
    attribution_type: str = Field(..., description="'Author Stated' or 'Inferred Scope'")

class ResearchInsightsResponse(BaseModel):
    corpus_overview: CorpusOverview
    research_gaps: List[ResearchGap] = Field(default_factory=list)
    technologies_and_methods: List[TechnologyInsight] = Field(default_factory=list)
    research_limitations: List[ResearchLimitation] = Field(default_factory=list)
    methodology_note: str = Field(..., description="Corpus boundaries and analysis methodology disclaimer")
    generated_at: str = Field(..., description="ISO 8601 generation timestamp")

    model_config = ConfigDict(from_attributes=True)
