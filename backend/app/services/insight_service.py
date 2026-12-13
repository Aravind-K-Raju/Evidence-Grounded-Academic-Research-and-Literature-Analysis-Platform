import re
import logging
from datetime import datetime, timezone
from typing import Dict, List, Optional, Tuple
from sqlalchemy.orm import Session
from sqlalchemy import func, desc

from app.models.paper import Paper
from app.schemas.insights import (
    CorpusOverview,
    YearDistributionItem,
    TopicDistributionItem,
    VenueDistributionItem,
    SupportingPaperRef,
    ResearchGap,
    TechnologyInsight,
    TechnologySupportingPapersResponse,
    ResearchLimitation,
    ResearchInsightsResponse,
)

logger = logging.getLogger(__name__)

ARXIV_CATEGORY_MAP = {
    "cs.LG": "Machine Learning",
    "cs.AI": "Artificial Intelligence",
    "cs.CL": "Computation and Language (NLP)",
    "cs.CV": "Computer Vision",
    "cs.CR": "Cryptography and Security",
    "cs.IR": "Information Retrieval",
    "stat.ML": "Machine Learning (Statistics)",
    "cs.SE": "Software Engineering",
    "cs.NE": "Neural and Evolutionary Computing",
    "cs.RO": "Robotics",
    "cs.HC": "Human-Computer Interaction",
    "cs.CY": "Computers and Society",
    "cs.MA": "Multiagent Systems",
    "cs.DB": "Databases",
    "stat.ME": "Methodology (Statistics)",
    "q-bio.QM": "Quantitative Methods (Biology)",
    "math.NA": "Numerical Analysis",
    "cs.MM": "Multimedia",
    "math.OC": "Optimization and Control",
    "cs.SD": "Sound and Audio Processing",
}

TECHNOLOGY_CATALOG = [
    {
        "name": "Reinforcement Learning",
        "category": "Learning Paradigm",
        "pattern": r"\breinforcement learning\b",
    },
    {
        "name": "Transformer",
        "category": "Neural Architecture",
        "pattern": r"\btransformers?\b",
    },
    {
        "name": "Large Language Model",
        "category": "Foundation Model",
        "pattern": r"\b(?:large language models?|llms?)\b",
    },
    {
        "name": "Retrieval-Augmented Generation",
        "category": "Architecture / Retrieval",
        "pattern": r"\b(?:retrieval-augmented generation|rag)\b",
    },
    {
        "name": "LoRA & PEFT",
        "category": "Fine-Tuning Method",
        "pattern": r"\b(?:lora|parameter-efficient(?: fine-tuning)?|peft)\b",
    },
    {
        "name": "Supervised Fine-Tuning",
        "category": "Training Methodology",
        "pattern": r"\bsupervised fine-tuning\b",
    },
    {
        "name": "Diffusion Models",
        "category": "Generative Model",
        "pattern": r"\bdiffusion models?\b",
    },
    {
        "name": "Graph Neural Networks",
        "category": "Neural Architecture",
        "pattern": r"\b(?:graph neural networks?|gnns?)\b",
    },
    {
        "name": "Contrastive Learning",
        "category": "Learning Paradigm",
        "pattern": r"\bcontrastive learning\b",
    },
    {
        "name": "Vision-Language Models",
        "category": "Multimodal Model",
        "pattern": r"\b(?:vision-language models?|vlms?)\b",
    },
    {
        "name": "Convolutional Neural Networks",
        "category": "Neural Architecture",
        "pattern": r"\b(?:convolutional neural networks?|cnns?)\b",
    },
    {
        "name": "Knowledge Distillation",
        "category": "Model Compression",
        "pattern": r"\bknowledge distillation\b",
    },
    {
        "name": "Attention Mechanisms",
        "category": "Deep Learning Mechanism",
        "pattern": r"\battention mechanisms?\b",
    },
    {
        "name": "Monte Carlo Tree Search",
        "category": "Search Algorithm",
        "pattern": r"\bmonte carlo tree search\b",
    },
    {
        "name": "Self-Supervised Learning",
        "category": "Learning Paradigm",
        "pattern": r"\bself-supervised learning\b",
    },
]

METHODOLOGY_NOTE = (
    "Methodology & Corpus Boundaries: All statistics, trends, candidate gaps, and limitations are "
    "aggregated strictly from the local repository of peer-reviewed papers and arXiv preprints. "
    "Publication counts reflect local catalog representation rather than exhaustive global scholarly volume "
    "or paper quality. Candidate gaps and limitations are extracted from author-provided abstracts and do not "
    "represent definitive claims of universal absence or obsolescence across the broader academic literature."
)

class InsightService:
    # In-memory cached response to guarantee sub-millisecond retrieval
    _cached_insights: Optional[ResearchInsightsResponse] = None
    _cached_at: Optional[datetime] = None

    def __init__(self, db: Session):
        self.db = db

    def get_insights(self, force_refresh: bool = False) -> ResearchInsightsResponse:
        """
        Generate or return cached research insights for the local paper corpus.
        Fast in-memory caching ensures that dashboard refreshes avoid repetitive scanning.
        """
        if not force_refresh and InsightService._cached_insights is not None:
            return InsightService._cached_insights

        overview = self._compute_corpus_overview()
        
        # If corpus has no papers, return structured empty response safely
        if overview.total_papers == 0:
            empty_resp = ResearchInsightsResponse(
                corpus_overview=overview,
                research_gaps=[],
                technologies_and_methods=[],
                research_limitations=[],
                methodology_note=METHODOLOGY_NOTE,
                generated_at=datetime.now(timezone.utc).isoformat(),
            )
            return empty_resp

        # Fetch paper metadata and abstracts for evidence extraction
        # Note: We only select required columns to minimize memory footprint
        paper_records = (
            self.db.query(
                Paper.id,
                Paper.title,
                Paper.abstract,
                Paper.publication_year,
                Paper.venue,
            )
            .filter(Paper.abstract.isnot(None))
            .all()
        )

        gaps = self._extract_research_gaps(paper_records)
        technologies = self._extract_technologies(paper_records, overview.total_papers)
        limitations = self._extract_limitations(paper_records)

        response = ResearchInsightsResponse(
            corpus_overview=overview,
            research_gaps=gaps,
            technologies_and_methods=technologies,
            research_limitations=limitations,
            methodology_note=METHODOLOGY_NOTE,
            generated_at=datetime.now(timezone.utc).isoformat(),
        )

        InsightService._cached_insights = response
        InsightService._cached_at = datetime.now(timezone.utc)
        return response

    def _compute_corpus_overview(self) -> CorpusOverview:
        """Compute database-level aggregate metrics for the local corpus."""
        total_papers = self.db.query(func.count(Paper.id)).scalar() or 0
        
        papers_with_abstracts = (
            self.db.query(func.count(Paper.id))
            .filter(Paper.abstract.isnot(None), func.length(func.trim(Paper.abstract)) > 0)
            .scalar()
            or 0
        )
        papers_without_abstracts = total_papers - papers_with_abstracts
        coverage_pct = round((papers_with_abstracts / total_papers * 100.0), 1) if total_papers > 0 else 0.0

        # Publication year distribution
        year_rows = (
            self.db.query(Paper.publication_year, func.count(Paper.id))
            .filter(Paper.publication_year.isnot(None))
            .group_by(Paper.publication_year)
            .order_by(Paper.publication_year.asc())
            .all()
        )
        year_distribution = [
            YearDistributionItem(year=int(yr), count=int(cnt))
            for yr, cnt in year_rows
            if yr is not None
        ]

        # Top Venues
        venue_rows = (
            self.db.query(Paper.venue, func.count(Paper.id))
            .filter(Paper.venue.isnot(None), func.length(func.trim(Paper.venue)) > 0)
            .group_by(Paper.venue)
            .order_by(desc(func.count(Paper.id)))
            .limit(10)
            .all()
        )
        top_venues = [
            VenueDistributionItem(venue_name=v, paper_count=cnt)
            for v, cnt in venue_rows
        ]
        
        total_venues_count = (
            self.db.query(func.count(func.distinct(Paper.venue)))
            .filter(Paper.venue.isnot(None), func.length(func.trim(Paper.venue)) > 0)
            .scalar()
            or 0
        )

        # Keyword / Topic distribution from keywords column
        keyword_rows = (
            self.db.query(Paper.keywords)
            .filter(Paper.keywords.isnot(None), func.length(func.trim(Paper.keywords)) > 0)
            .all()
        )
        
        topic_counts: Dict[str, int] = {}
        for (kw_str,) in keyword_rows:
            if not kw_str:
                continue
            tags = [t.strip() for t in kw_str.split(",") if t.strip()]
            for tag in tags:
                topic_counts[tag] = topic_counts.get(tag, 0) + 1

        sorted_topics = sorted(topic_counts.items(), key=lambda x: x[1], reverse=True)[:15]
        top_topics = [
            TopicDistributionItem(
                topic_code=code,
                topic_name=ARXIV_CATEGORY_MAP.get(code, f"Field Category ({code})"),
                paper_count=cnt,
            )
            for code, cnt in sorted_topics
        ]

        return CorpusOverview(
            total_papers=total_papers,
            papers_with_abstracts=papers_with_abstracts,
            papers_without_abstracts=papers_without_abstracts,
            abstract_coverage_percentage=coverage_pct,
            year_distribution=year_distribution,
            top_topics=top_topics,
            top_venues=top_venues,
            total_venues_represented=total_venues_count,
        )

    def _extract_research_gaps(self, papers: List[Tuple]) -> List[ResearchGap]:
        """
        Extract candidate research gaps from stored abstracts using traceable linguistic patterns.
        Assigns defensible evidence-strength confidence scores based on author assertion clarity.
        """
        gap_rules = [
            {
                "theme": "Open Theoretical & Empirical Challenges",
                "regex": re.compile(
                    r"([^.\n]*?(?:remains an? (?:open|unresolved|challenging|critical) (?:challenge|question|problem|issue)|remains largely unexplored|remains unclear|still an open question|leaves? room for future|avenue for future research|open challenge in)[^.\n]*?\.)",
                    re.IGNORECASE,
                ),
                "confidence_score": 0.85,
                "confidence_level": "High",
                "rationale": "Direct author declaration explicitly designating this specific question as an open or unresolved challenge.",
            },
            {
                "theme": "Underexplored Research Areas",
                "regex": re.compile(
                    r"([^.\n]*?(?:little attention has been paid|has not been (?:fully|extensively|systematically) (?:explored|investigated|studied)|lack of (?:comprehensive|robust|standardized|effective)|remains under-explored)[^.\n]*?\.)",
                    re.IGNORECASE,
                ),
                "confidence_score": 0.70,
                "confidence_level": "Moderate",
                "rationale": "Authors identify a notable scarcity of prior investigation or lack of standardized empirical methodology.",
            },
            {
                "theme": "Methodological Bottlenecks in Existing Approaches",
                "regex": re.compile(
                    r"([^.\n]*?(?:fundamental challenge of|key limitation of current|existing approaches struggle|existing methods struggle|existing algorithms fail)[^.\n]*?\.)",
                    re.IGNORECASE,
                ),
                "confidence_score": 0.65,
                "confidence_level": "Moderate",
                "rationale": "Empirical identification of systemic limitations or failure cases in currently deployed methods.",
            },
        ]

        gaps: List[ResearchGap] = []
        seen_paper_ids = set()

        for rule in gap_rules:
            for p_id, title, abstract, year, venue in papers:
                if p_id in seen_paper_ids or not abstract:
                    continue

                match = rule["regex"].search(abstract)
                if match:
                    excerpt = match.group(1).strip()
                    # Clean leading connective tokens if present
                    clean_excerpt = re.sub(r"^(?:However|Furthermore|Moreover|In addition|Nevertheless|Thus),?\s*", "", excerpt)

                    # Synthesize clean title from paper domain and rule
                    short_title = title if len(title) <= 60 else f"{title[:57]}..."
                    gap_title = f"{rule['theme']}: {short_title}"

                    gaps.append(
                        ResearchGap(
                            id=f"gap-{p_id}",
                            title=gap_title,
                            description=(
                                f"In '{title}', the authors document that {clean_excerpt[:1].lower() + clean_excerpt[1:]} "
                                f"Highlighting an active research bottleneck requiring targeted investigation."
                            ),
                            supporting_papers=[
                                SupportingPaperRef(
                                    paper_id=p_id,
                                    title=title,
                                    publication_year=year,
                                    venue=venue,
                                )
                            ],
                            abstract_excerpt=clean_excerpt,
                            gap_reasoning=(
                                f"The publication text explicitly asserts: \"{clean_excerpt}\" "
                                "This empirical claim directly indicates that current methodologies have not yet fully resolved this boundary."
                            ),
                            confidence_score=rule["confidence_score"],
                            confidence_level=rule["confidence_level"],
                            confidence_rationale=rule["rationale"],
                            limitation_notice=(
                                "Candidate gap identified from author abstract in the local corpus. "
                                "Independent literature or subsequent releases may present alternative formulations."
                            ),
                        )
                    )
                    seen_paper_ids.add(p_id)

                    if len(gaps) >= 8:
                        break
            if len(gaps) >= 8:
                break

        return gaps

    @staticmethod
    def _build_tech_id(name: str) -> str:
        return f"tech-{name.lower().replace(' ', '-').replace('/', '-')}"

    def _find_matching_papers_for_item(
        self, item: Dict[str, str], papers: List[Tuple]
    ) -> Tuple[List[Tuple[int, str, Optional[int], Optional[str]]], Dict[int, int], str]:
        """Match a catalog entry against unique corpus papers using the shared abstract regex."""
        regex = re.compile(item["pattern"], re.IGNORECASE)
        matching_papers: List[Tuple[int, str, Optional[int], Optional[str]]] = []
        seen_paper_ids = set()
        year_counts: Dict[int, int] = {}
        context_snippet = ""

        for p_id, title, abstract, year, venue in papers:
            if p_id in seen_paper_ids or not abstract:
                continue
            match = regex.search(abstract)
            if match:
                seen_paper_ids.add(p_id)
                matching_papers.append((p_id, title, year, venue))
                if year is not None and year > 1900:
                    year_counts[int(year)] = year_counts.get(int(year), 0) + 1
                if not context_snippet:
                    start = max(0, abstract.rfind(".", 0, match.start()) + 1)
                    end = abstract.find(".", match.end())
                    if end == -1:
                        end = len(abstract)
                    else:
                        end = end + 1
                    context_snippet = abstract[start:end].strip()

        matching_papers.sort(key=lambda rec: (-(rec[2] or 0), rec[0]))
        return matching_papers, year_counts, context_snippet

    def get_technology_supporting_papers(
        self, tech_id: str
    ) -> Optional[TechnologySupportingPapersResponse]:
        """Retrieve all unique matching corpus papers for a catalog technology or method ID."""
        catalog_item = next(
            (item for item in TECHNOLOGY_CATALOG if self._build_tech_id(item["name"]) == tech_id),
            None,
        )
        if catalog_item is None:
            return None

        paper_records = (
            self.db.query(
                Paper.id,
                Paper.title,
                Paper.abstract,
                Paper.publication_year,
                Paper.venue,
            )
            .filter(Paper.abstract.isnot(None))
            .all()
        )
        matching_papers, _, _ = self._find_matching_papers_for_item(
            catalog_item, paper_records
        )
        refs = [
            SupportingPaperRef(
                paper_id=pid,
                title=ptitle,
                publication_year=pyr,
                venue=pven,
            )
            for pid, ptitle, pyr, pven in matching_papers
        ]
        return TechnologySupportingPapersResponse(
            id=self._build_tech_id(catalog_item["name"]),
            name=catalog_item["name"],
            category=catalog_item["category"],
            paper_count=len(refs),
            papers=refs,
        )

    def _extract_technologies(self, papers: List[Tuple], total_corpus_size: int) -> List[TechnologyInsight]:
        """Identify frequently mentioned models, methods, and architectures traceable to unique papers."""
        tech_insights: List[TechnologyInsight] = []

        for item in TECHNOLOGY_CATALOG:
            matching_papers, year_counts, context_snippet = self._find_matching_papers_for_item(
                item, papers
            )

            count = len(matching_papers)
            if count > 0:
                pct = round((count / total_corpus_size * 100.0), 1) if total_corpus_size > 0 else 0.0
                sample_refs = [
                    SupportingPaperRef(
                        paper_id=pid,
                        title=ptiltle,
                        publication_year=pyr,
                        venue=pven,
                    )
                    for pid, ptiltle, pyr, pven in matching_papers[:4]
                ]
                year_distribution = [
                    YearDistributionItem(year=yr, count=year_counts[yr])
                    for yr in sorted(year_counts.keys())
                ]

                tech_insights.append(
                    TechnologyInsight(
                        id=self._build_tech_id(item["name"]),
                        name=item["name"],
                        category=item["category"],
                        paper_count=count,
                        percentage_of_corpus=pct,
                        sample_papers=sample_refs,
                        year_distribution=year_distribution,
                        context_sample=context_snippet or f"Frequently mentioned across {count} corpus papers.",
                        cautionary_note=(
                            "Prevalence of mention indicates active scholarly interest in this methodology within the local corpus; "
                            "it does not constitute empirical proof of superiority or real-world deployment viability."
                        ),
                    )
                )

        # Sort by paper count descending
        tech_insights.sort(key=lambda t: t.paper_count, reverse=True)
        return tech_insights

    def _extract_limitations(self, papers: List[Tuple]) -> List[ResearchLimitation]:
        """Extract explicit author-acknowledged research limitations and boundary conditions."""
        limitation_regex = re.compile(
            r"([^.\n]*?(?:limitation of (?:our|this|existing|current)|drawback of|bottleneck in|fails? to (?:generalize|capture|account)|struggles? (?:with|to)|suffer from|is restricted to|constrained by)[^.\n]*?\.)",
            re.IGNORECASE,
        )

        limitations: List[ResearchLimitation] = []
        seen_paper_ids = set()

        for p_id, title, abstract, year, venue in papers:
            if p_id in seen_paper_ids or not abstract:
                continue

            match = limitation_regex.search(abstract)
            if match:
                excerpt = match.group(1).strip()
                clean_excerpt = re.sub(r"^(?:However|Furthermore|Moreover|Nevertheless),?\s*", "", excerpt)

                # Determine attribution type
                if re.search(r"\b(?:our|we|this work|our approach|our model|our framework)\b", clean_excerpt, re.IGNORECASE):
                    attr_type = "Author Stated"
                    summary = f"Authors self-identify limitations in '{title}'."
                else:
                    attr_type = "Empirical Scope"
                    summary = f"Evaluation notes specific boundary conditions for existing approaches in '{title}'."

                limitations.append(
                    ResearchLimitation(
                        id=f"lim-{p_id}",
                        limitation_type="Author-Stated Limitation" if attr_type == "Author Stated" else "Empirical Scope Boundary",
                        summary=summary,
                        abstract_excerpt=clean_excerpt,
                        paper_id=p_id,
                        paper_title=title,
                        publication_year=year,
                        attribution_type=attr_type,
                    )
                )
                seen_paper_ids.add(p_id)

                if len(limitations) >= 8:
                    break

        return limitations
