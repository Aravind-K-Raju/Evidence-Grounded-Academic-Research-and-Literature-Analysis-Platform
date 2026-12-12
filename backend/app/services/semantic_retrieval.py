import json
import logging
from pathlib import Path
from typing import Any, Dict, List, Optional, Union

import faiss
import numpy as np
from sqlalchemy.orm import Session
from sentence_transformers import SentenceTransformer

import torch

from app.core.config import (
    DEFAULT_FAISS_INDEX_PATH,
    DEFAULT_METADATA_PATH,
    DEFAULT_EMBEDDING_MODEL_NAME,
    DEFAULT_EMBEDDING_DIM,
    BGE_QUERY_PREFIX,
    DEVICE_CONFIG,
    MAX_QUERY_LENGTH
)
from app.models.paper import Paper
from app.schemas.paper import PaperSearchResult
from app.schemas.research_input import ResearchInput
from app.services.faiss_index import (
    DEFAULT_INDEX_DIM,
    load_faiss_index,
    search_faiss_index,
    map_faiss_results
)
from app.services.input_processor import normalize_whitespace

logger = logging.getLogger(__name__)

DEFAULT_MODEL_NAME = DEFAULT_EMBEDDING_MODEL_NAME

class SemanticRetrievalService:
    """
    Dedicated service for independent dense semantic retrieval using sentence-transformers
    and a persisted exact Flat Inner Product (IndexFlatIP) FAISS index.
    """

    def __init__(
        self,
        index_path: Path = DEFAULT_FAISS_INDEX_PATH,
        metadata_path: Path = DEFAULT_METADATA_PATH,
        model_name: str = DEFAULT_MODEL_NAME,
        lazy_load: bool = True
    ):
        self.index_path = Path(index_path)
        self.metadata_path = Path(metadata_path)
        self.model_name = model_name
        self._index: Optional[faiss.Index] = None
        self._metadata: Optional[Dict[str, Any]] = None
        self._paper_ids: Optional[List[int]] = None
        self._model: Optional[SentenceTransformer] = None

        if not lazy_load:
            self._ensure_resources_loaded()

    def _ensure_resources_loaded(self) -> None:
        """Loads and caches model, metadata, and FAISS index once per service instance."""
        if self._metadata is None:
            if not self.metadata_path.exists():
                raise FileNotFoundError(f"Semantic metadata artifact not found at: {self.metadata_path}")
            with open(self.metadata_path, "r", encoding="utf-8") as f:
                self._metadata = json.load(f)
            self._paper_ids = self._metadata.get("paper_ids", [])
            logger.info(f"Loaded semantic metadata for {len(self._paper_ids)} papers.")

        if self._index is None:
            if not self.index_path.exists():
                raise FileNotFoundError(f"FAISS index artifact not found at: {self.index_path}")
            self._index = load_faiss_index(
                index_path=self.index_path,
                expected_dim=DEFAULT_INDEX_DIM,
                expected_ntotal=len(self._paper_ids) if self._paper_ids else None
            )
            logger.info(f"Loaded FAISS index (ntotal={self._index.ntotal}, d={self._index.d}).")

        if self._model is None:
            device = "cuda" if (DEVICE_CONFIG in ("auto", "cuda") and torch.cuda.is_available()) else "cpu"
            if DEVICE_CONFIG == "cpu":
                device = "cpu"
            logger.info(f"Loading SentenceTransformer model '{self.model_name}' on device '{device}'...")
            self._model = SentenceTransformer(self.model_name, device=device)

    @property
    def paper_ids(self) -> List[int]:
        self._ensure_resources_loaded()
        return self._paper_ids or []

    @property
    def index(self) -> faiss.Index:
        self._ensure_resources_loaded()
        return self._index

    @property
    def model(self) -> SentenceTransformer:
        self._ensure_resources_loaded()
        return self._model

    def validate_query(self, query: Union[ResearchInput, str]) -> str:
        """
        Validates query string against project constraints:
        - Non-null, non-empty, non-whitespace
        - Maximum length <= 5000 characters
        Returns normalized query string.
        """
        raw_text = query.text if isinstance(query, ResearchInput) else query

        if raw_text is None:
            raise ValueError("Search query cannot be empty or whitespace only")

        cleaned = normalize_whitespace(raw_text)
        if not cleaned:
            raise ValueError("Search query cannot be empty or whitespace only")

        if len(raw_text) > MAX_QUERY_LENGTH:
            raise ValueError(f"Query length exceeds maximum limit of {MAX_QUERY_LENGTH} characters")

        return cleaned

    def encode_query(self, query_text: str) -> np.ndarray:
        """Encodes query text into an L2-normalized float32 embedding vector with BGE instruction prefix."""
        self._ensure_resources_loaded()
        # Prepend query instruction prefix for BGE retrieval models
        if "bge" in self.model_name.lower():
            formatted_query = f"{BGE_QUERY_PREFIX}{query_text}"
        else:
            formatted_query = query_text

        query_emb = self.model.encode(
            formatted_query,
            normalize_embeddings=True,
            convert_to_numpy=True,
            show_progress_bar=False
        )
        return query_emb.astype(np.float32)

    def search_semantic(
        self,
        db: Session,
        query: Union[ResearchInput, str],
        top_k: int = 5
    ) -> List[PaperSearchResult]:
        """
        Executes end-to-end semantic retrieval:
        1. Validates and normalizes query text.
        2. Encodes query into L2-normalized 384-d vector.
        3. Executes nearest-neighbor search in FAISS IndexFlatIP.
        4. Maps returned FAISS row indices to authoritative MySQL Paper.id values.
        5. Fetches Paper records from MySQL and constructs PaperSearchResult objects.
        6. Preserves strictly descending FAISS similarity score order without lexical reranking.
        """
        if top_k < 1:
            raise ValueError("top_k must be at least 1")

        cleaned_query = self.validate_query(query)
        self._ensure_resources_loaded()

        # Step 2: Encode and normalize query
        query_emb = self.encode_query(cleaned_query)

        # Step 3: Search FAISS index
        scores, row_indices = search_faiss_index(
            index=self.index,
            query_vector=query_emb,
            top_k=top_k
        )

        # Step 4: Map row indices to database Paper IDs
        mapped_items = map_faiss_results(
            row_indices=row_indices,
            scores=scores,
            paper_ids=self.paper_ids
        )

        if not mapped_items:
            return []

        # Step 5: Fetch MySQL paper records
        target_paper_ids = [item["paper_id"] for item in mapped_items]
        papers = db.query(Paper).filter(Paper.id.in_(target_paper_ids)).all()
        paper_lookup = {p.id: p for p in papers}

        # Step 6: Assemble results preserving exact FAISS score order
        results: List[PaperSearchResult] = []
        for item in mapped_items:
            paper_id = item["paper_id"]
            score = float(item["score"])
            paper = paper_lookup.get(paper_id)

            if not paper:
                logger.warning(f"Paper ID {paper_id} from FAISS mapping not found in database.")
                continue

            snippet = None
            if paper.abstract:
                if len(paper.abstract) > 180:
                    snippet = paper.abstract[:180].rstrip() + "..."
                else:
                    snippet = paper.abstract

            result_item = PaperSearchResult(
                id=paper.id,
                source=paper.source,
                external_id=paper.external_id,
                title=paper.title,
                authors=paper.authors,
                abstract=paper.abstract,
                publication_year=paper.publication_year,
                venue=paper.venue,
                doi=paper.doi,
                url=paper.url,
                keywords=paper.keywords,
                created_at=paper.created_at,
                relevance_score=round(score, 4),
                abstract_snippet=snippet
            )
            results.append(result_item)

        return results

# Default module-level instance for convenient import
_semantic_service_instance: Optional[SemanticRetrievalService] = None

def get_semantic_retrieval_service() -> SemanticRetrievalService:
    global _semantic_service_instance
    if _semantic_service_instance is None:
        _semantic_service_instance = SemanticRetrievalService()
    return _semantic_service_instance

def execute_semantic_retrieval(
    db: Session,
    query: Union[ResearchInput, str],
    top_k: int = 5
) -> List[PaperSearchResult]:
    """Convenience functional wrapper for executing semantic retrieval."""
    service = get_semantic_retrieval_service()
    return service.search_semantic(db=db, query=query, top_k=top_k)
