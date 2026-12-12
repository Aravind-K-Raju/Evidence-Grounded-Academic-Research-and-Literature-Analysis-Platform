import logging
from typing import List, Optional, Tuple, Any
import numpy as np
import torch
from sentence_transformers import CrossEncoder

from app.core.config import (
    DEFAULT_RERANKER_MODEL_NAME,
    DEFAULT_RERANKER_BATCH_SIZE,
    DEFAULT_RERANKER_POOL_SIZE,
    DEVICE_CONFIG
)
from app.models.paper import Paper

logger = logging.getLogger(__name__)


def build_reranker_document_text(paper: Any) -> str:
    """
    Constructs the contextual document text for the cross-encoder reranker.
    Uses title and abstract, which provide the core semantic content for pair scoring.
    """
    title = getattr(paper, "title", "") or ""
    abstract = getattr(paper, "abstract", "") or ""
    keywords = getattr(paper, "keywords", "") or ""

    parts = [f"Title: {title.strip()}"]
    if keywords.strip():
        parts.append(f"Keywords: {keywords.strip()}")
    if abstract.strip():
        parts.append(f"Abstract: {abstract.strip()}")

    return "\n".join(parts)


class RerankerService:
    """
    Service for cross-encoder reranking of candidate research papers using BAAI/bge-reranker-base.
    Evaluates (query, document) pairs jointly for enhanced precision over bi-encoder retrieval.
    """

    def __init__(
        self,
        model_name: str = DEFAULT_RERANKER_MODEL_NAME,
        batch_size: int = DEFAULT_RERANKER_BATCH_SIZE,
        device: Optional[str] = None,
        lazy_load: bool = True
    ):
        self.model_name = model_name
        self.batch_size = batch_size
        self._device = device
        self._model: Optional[CrossEncoder] = None

        if not lazy_load:
            self._ensure_model_loaded()

    @property
    def device(self) -> str:
        if self._device is not None:
            return self._device
        if DEVICE_CONFIG in ("auto", "cuda") and torch.cuda.is_available():
            return "cuda"
        return "cpu"

    def _ensure_model_loaded(self) -> None:
        if self._model is None:
            logger.info(f"Loading CrossEncoder model '{self.model_name}' on device '{self.device}'...")
            self._model = CrossEncoder(
                self.model_name,
                max_length=512,
                device=self.device
            )

    @property
    def model(self) -> CrossEncoder:
        self._ensure_model_loaded()
        return self._model

    def rerank_pairs(
        self,
        query: str,
        papers: List[Paper]
    ) -> List[float]:
        """
        Computes cross-encoder relevance scores for a query against a list of papers.
        Returns a list of float scores corresponding 1-to-1 with input papers.
        """
        if not papers:
            return []

        self._ensure_model_loaded()
        pairs = [(query, build_reranker_document_text(p)) for p in papers]

        logger.debug(f"Reranking {len(pairs)} candidate pairs with batch size {self.batch_size}...")
        raw_scores = self._model.predict(
            pairs,
            batch_size=self.batch_size,
            show_progress_bar=False
        )

        # Convert numpy array or scalar to python floats
        if isinstance(raw_scores, np.ndarray):
            scores = [float(s) for s in raw_scores]
        elif isinstance(raw_scores, (list, tuple)):
            scores = [float(s) for s in raw_scores]
        else:
            scores = [float(raw_scores)]

        return scores


# Module-level singleton
_reranker_service_instance: Optional[RerankerService] = None

def get_reranker_service() -> RerankerService:
    global _reranker_service_instance
    if _reranker_service_instance is None:
        _reranker_service_instance = RerankerService()
    return _reranker_service_instance
