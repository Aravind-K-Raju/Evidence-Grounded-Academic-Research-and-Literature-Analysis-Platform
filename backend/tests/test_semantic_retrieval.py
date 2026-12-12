from unittest.mock import MagicMock, patch
import numpy as np
import pytest

from app.models.paper import Paper
from app.schemas.research_input import ResearchInput, ResearchInputType
from app.services.semantic_retrieval import (
    SemanticRetrievalService,
    MAX_QUERY_LENGTH
)

def test_validate_query_valid():
    service = SemanticRetrievalService(lazy_load=True)

    assert service.validate_query("  deep   learning  for NLP  ") == "deep learning for NLP"
    
    # ResearchInput object
    r_input = ResearchInput(text="transformer models in vision", input_type=ResearchInputType.SINGLE_LINE)
    assert service.validate_query(r_input) == "transformer models in vision"

def test_validate_query_empty_and_whitespace_raises():
    service = SemanticRetrievalService(lazy_load=True)

    with pytest.raises(ValueError, match="cannot be empty or whitespace only"):
        service.validate_query("")

    with pytest.raises(ValueError, match="cannot be empty or whitespace only"):
        service.validate_query("   \n\t  ")

    with pytest.raises(ValueError, match="cannot be empty or whitespace only"):
        service.validate_query(None)

def test_validate_query_max_length_exceeded():
    service = SemanticRetrievalService(lazy_load=True)

    long_query = "word " * 1100  # > 5000 chars
    assert len(long_query) > MAX_QUERY_LENGTH

    with pytest.raises(ValueError, match="Query length exceeds maximum limit"):
        service.validate_query(long_query)

def test_search_semantic_invalid_top_k():
    service = SemanticRetrievalService(lazy_load=True)
    mock_db = MagicMock()

    with pytest.raises(ValueError, match="top_k must be at least 1"):
        service.search_semantic(db=mock_db, query="valid query", top_k=0)

    with pytest.raises(ValueError, match="top_k must be at least 1"):
        service.search_semantic(db=mock_db, query="valid query", top_k=-5)

def test_search_semantic_end_to_end_mocked():
    service = SemanticRetrievalService(lazy_load=True)

    # Mock internal dependencies
    service._metadata = {"paper_ids": [101, 102, 103, 104, 105]}
    service._paper_ids = [101, 102, 103, 104, 105]

    mock_index = MagicMock()
    mock_index.d = 768
    mock_index.ntotal = 5
    # Simulate FAISS search returning scores and row indices
    mock_index.search.return_value = (
        np.array([[0.85, 0.72, 0.61]], dtype=np.float32),
        np.array([[0, 2, 4]], dtype=np.int64)  # maps to IDs 101, 103, 105
    )
    service._index = mock_index

    mock_model = MagicMock()
    # Dummy normalized 768-d vector
    dummy_vec = np.ones((768,), dtype=np.float32) / np.sqrt(768)
    mock_model.encode.return_value = dummy_vec
    service._model = mock_model

    # Mock database session
    mock_db = MagicMock()
    mock_p101 = Paper(id=101, title="Paper 101 Title", abstract="Abstract for paper 101", keywords="cs.AI")
    mock_p103 = Paper(id=103, title="Paper 103 Title", abstract="Abstract for paper 103", keywords="cs.LG")
    mock_p105 = Paper(id=105, title="Paper 105 Title", abstract="Abstract for paper 105", keywords="cs.CV")
    mock_db.query.return_value.filter.return_value.all.return_value = [mock_p101, mock_p103, mock_p105]

    results = service.search_semantic(db=mock_db, query="transformer architecture", top_k=3)

    assert len(results) == 3
    assert results[0].id == 101
    assert results[0].relevance_score == 0.85
    assert results[1].id == 103
    assert results[1].relevance_score == 0.72
    assert results[2].id == 105
    assert results[2].relevance_score == 0.61

    # Verify query encoding was called
    mock_model.encode.assert_called_once()
    mock_index.search.assert_called_once()

def test_search_semantic_handles_missing_db_record():
    service = SemanticRetrievalService(lazy_load=True)
    service._metadata = {"paper_ids": [201, 202]}
    service._paper_ids = [201, 202]

    mock_index = MagicMock()
    mock_index.d = 768
    mock_index.ntotal = 2
    mock_index.search.return_value = (
        np.array([[0.9, 0.8]], dtype=np.float32),
        np.array([[0, 1]], dtype=np.int64)
    )
    service._index = mock_index

    mock_model = MagicMock()
    mock_model.encode.return_value = np.ones((768,), dtype=np.float32) / np.sqrt(768)
    service._model = mock_model

    # DB only finds paper 201, paper 202 is missing
    mock_db = MagicMock()
    mock_p201 = Paper(id=201, title="Paper 201", abstract="Abstract 201")
    mock_db.query.return_value.filter.return_value.all.return_value = [mock_p201]

    results = service.search_semantic(db=mock_db, query="test query", top_k=2)

    # Should gracefully return only the available paper
    assert len(results) == 1
    assert results[0].id == 201
    assert results[0].relevance_score == 0.9
