import pytest
from unittest.mock import patch, MagicMock
from scripts.evaluate_openalex_coverage import (
    reconstruct_abstract,
    validate_abstract,
    fetch_topic_sample,
)


def test_reconstruct_abstract_valid():
    """Verify inverted index position mapping to reconstructed text."""
    inverted_index = {
        "Retrieval-Augmented": [0],
        "Generation": [1],
        "improves": [2],
        "LLM": [3],
        "factual": [4],
        "accuracy.": [5],
    }
    reconstructed = reconstruct_abstract(inverted_index)
    assert reconstructed == "Retrieval-Augmented Generation improves LLM factual accuracy."


def test_reconstruct_abstract_empty_and_none():
    """Verify safe fallback for empty or None inverted indexes."""
    assert reconstruct_abstract(None) == ""
    assert reconstruct_abstract({}) == ""
    assert reconstruct_abstract("not a dict") == ""


def test_validate_abstract():
    """Test validation threshold for usability."""
    # Valid text with >= 20 words
    long_abstract = " ".join(["word"] * 25)
    is_usable, _ = validate_abstract(long_abstract)
    assert is_usable is True

    # Short abstract (< 20 words)
    short_abstract = "This is a short stub."
    is_usable, reason = validate_abstract(short_abstract)
    assert is_usable is False
    assert "Too short" in reason

    # Empty abstract
    is_usable, reason = validate_abstract("")
    assert is_usable is False
    assert "Empty or missing" in reason


@patch("requests.get")
def test_fetch_topic_sample_mocked_success(mock_get):
    """Test fetch_topic_sample with mocked HTTP 200 response."""
    mock_response = MagicMock()
    mock_response.status_code = 200
    mock_response.json.return_value = {
        "meta": {"count": 100},
        "results": [
            {
                "id": "https://openalex.org/W123",
                "title": "Sample Paper",
                "publication_year": 2024,
                "doi": "https://doi.org/10.1234/sample",
                "abstract_inverted_index": {"Sample": [0], "abstract": [1]},
            }
        ],
    }
    mock_get.return_value = mock_response

    data, err = fetch_topic_sample(
        topic_query="Graph Neural Networks",
        base_url="https://api.openalex.org",
        api_key="mocked-test-key",
        per_page=1,
    )

    assert err is None
    assert data is not None
    assert data["meta"]["count"] == 100
    assert len(data["results"]) == 1
    mock_get.assert_called_once()


@patch("requests.get")
def test_fetch_topic_sample_mocked_rate_limit(mock_get):
    """Test fetch_topic_sample handling of HTTP 429 without crashing."""
    mock_response = MagicMock()
    mock_response.status_code = 429
    mock_get.return_value = mock_response

    data, err = fetch_topic_sample(
        topic_query="Graph Neural Networks",
        base_url="https://api.openalex.org",
        api_key="mocked-test-key",
    )

    assert data is None
    assert "429" in err
