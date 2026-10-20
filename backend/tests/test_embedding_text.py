import pytest
from app.services.embedding_text import (
    normalize_text_spacing,
    build_paper_embedding_text,
    build_embedding_text_for_paper
)

def test_normalize_text_spacing():
    assert normalize_text_spacing("  Deep   Learning  \n\n for   NLP \t ") == "Deep Learning for NLP"
    assert normalize_text_spacing("") == ""
    assert normalize_text_spacing(None) == ""
    assert normalize_text_spacing("   ") == ""

def test_build_paper_embedding_text_all_fields():
    title = " Attention Is All You Need "
    abstract = " We propose the Transformer, a novel neural network architecture \n based entirely on self-attention mechanisms. "
    keywords = "cs.CL,  cs.AI, cs.LG"

    text = build_paper_embedding_text(title=title, abstract=abstract, keywords=keywords)

    expected = (
        "Title: Attention Is All You Need\n\n"
        "Abstract: We propose the Transformer, a novel neural network architecture based entirely on self-attention mechanisms.\n\n"
        "Categories: cs.CL, cs.AI, cs.LG"
    )
    assert text == expected

def test_build_paper_embedding_text_missing_abstract():
    title = "A Study of Graph Neural Networks"
    text_none = build_paper_embedding_text(title=title, abstract=None, keywords="cs.LG")
    text_empty = build_paper_embedding_text(title=title, abstract="", keywords="cs.LG")
    text_whitespace = build_paper_embedding_text(title=title, abstract="   \n\t  ", keywords="cs.LG")

    expected = (
        "Title: A Study of Graph Neural Networks\n\n"
        "Categories: cs.LG"
    )
    assert text_none == expected
    assert text_empty == expected
    assert text_whitespace == expected
    assert "None" not in text_none
    assert "Abstract:" not in text_none

def test_build_paper_embedding_text_missing_keywords():
    title = "A Study of Graph Neural Networks"
    abstract = "Graph neural networks achieve state of the art results."

    text_none = build_paper_embedding_text(title=title, abstract=abstract, keywords=None)
    text_empty = build_paper_embedding_text(title=title, abstract=abstract, keywords="")
    text_whitespace = build_paper_embedding_text(title=title, abstract=abstract, keywords="   \n  ")

    expected = (
        "Title: A Study of Graph Neural Networks\n\n"
        "Abstract: Graph neural networks achieve state of the art results."
    )
    assert text_none == expected
    assert text_empty == expected
    assert text_whitespace == expected
    assert "None" not in text_none
    assert "Categories:" not in text_none

def test_build_paper_embedding_text_only_title():
    title = "Theoretical Bounds on Generalization"
    text = build_paper_embedding_text(title=title, abstract=None, keywords=None)

    expected = "Title: Theoretical Bounds on Generalization"
    assert text == expected
    assert "None" not in text
    assert "Abstract:" not in text
    assert "Categories:" not in text

def test_build_paper_embedding_text_empty_title_raises():
    with pytest.raises(ValueError, match="Paper title cannot be empty"):
        build_paper_embedding_text(title="", abstract="Some abstract", keywords="cs.AI")

    with pytest.raises(ValueError, match="Paper title cannot be empty"):
        build_paper_embedding_text(title="   \n\t  ", abstract="Some abstract", keywords="cs.AI")

    with pytest.raises(ValueError, match="Paper title cannot be empty"):
        build_paper_embedding_text(title=None, abstract="Some abstract", keywords="cs.AI")

def test_build_paper_embedding_text_is_deterministic():
    title = "Deterministic Text Construction in Retrieval"
    abstract = "Consistent formatting across all pipelines ensures reproducibility."
    keywords = "cs.IR, cs.CL"

    res1 = build_paper_embedding_text(title=title, abstract=abstract, keywords=keywords)
    res2 = build_paper_embedding_text(title=title, abstract=abstract, keywords=keywords)
    res3 = build_paper_embedding_text(title=title, abstract=abstract, keywords=keywords)

    assert res1 == res2 == res3

def test_build_embedding_text_for_paper_excludes_unrelated_metadata():
    paper_dict = {
        "id": 42,
        "title": "Quantum Computing Applications in Optimization",
        "authors": "Alice Johnson, Bob Smith, Charlie Lee",
        "abstract": "We explore quantum annealing methods for combinatorial problems.",
        "publication_year": 2026,
        "venue": "Nature Quantum Information",
        "doi": "10.1038/s41534-026-00001",
        "url": "https://arxiv.org/abs/2607.99999",
        "keywords": "quant-ph, cs.ET",
        "source": "arXiv",
        "external_id": "2607.99999",
        "scraper_metadata": {"version": 3, "scraped_at": "2026-07-30"}
    }

    embedding_text = build_embedding_text_for_paper(paper_dict)

    # Must contain title, abstract, and categories
    assert "Title: Quantum Computing Applications in Optimization" in embedding_text
    assert "Abstract: We explore quantum annealing methods for combinatorial problems." in embedding_text
    assert "Categories: quant-ph, cs.ET" in embedding_text

    # Must NOT contain excluded metadata
    assert "Alice Johnson" not in embedding_text
    assert "Bob Smith" not in embedding_text
    assert "Charlie Lee" not in embedding_text
    assert "2026" not in embedding_text
    assert "Nature Quantum Information" not in embedding_text
    assert "10.1038/s41534-026-00001" not in embedding_text
    assert "https://arxiv.org/abs/2607.99999" not in embedding_text
    assert "2607.99999" not in embedding_text
    assert "scraper_metadata" not in embedding_text
    assert "42" not in embedding_text
    assert "arXiv" not in embedding_text or "Categories: quant-ph, cs.ET" == embedding_text.split("\n\n")[-1]

class MockPaperObject:
    def __init__(self, **kwargs):
        for k, v in kwargs.items():
            setattr(self, k, v)

def test_build_embedding_text_for_paper_orm_object():
    paper_obj = MockPaperObject(
        id=101,
        title="Federated Learning Under Non-IID Data",
        authors="Dr. Researcher",
        abstract="Novel aggregation algorithm for heterogeneous client data.",
        publication_year=2025,
        venue="ICML 2025",
        doi="10.1145/test",
        url="https://example.com",
        keywords="cs.LG, cs.CR",
        source="arXiv",
        external_id="2501.12345"
    )

    text = build_embedding_text_for_paper(paper_obj)
    expected = (
        "Title: Federated Learning Under Non-IID Data\n\n"
        "Abstract: Novel aggregation algorithm for heterogeneous client data.\n\n"
        "Categories: cs.LG, cs.CR"
    )
    assert text == expected
    assert "Dr. Researcher" not in text
    assert "ICML" not in text
    assert "10.1145/test" not in text
    assert "2501.12345" not in text
