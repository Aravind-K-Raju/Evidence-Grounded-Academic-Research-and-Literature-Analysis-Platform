import json
import tempfile
from pathlib import Path
import pytest
from app.services.dataset_normalizer import (
    normalize_doi,
    normalize_text,
    normalize_authors,
    normalize_categories,
    extract_publication_year,
    stream_arxiv_records,
    preprocess_arxiv_dataset,
    TARGET_CATEGORIES
)

def test_normalize_doi():
    # Valid raw DOIs
    assert normalize_doi("10.1145/3626772.3657890") == "10.1145/3626772.3657890"
    
    # URL prefixes removed
    assert normalize_doi("https://doi.org/10.1109/TBME.2023.001") == "10.1109/TBME.2023.001"
    assert normalize_doi("http://doi.org/10.1016/j.jbi.2024.002") == "10.1016/j.jbi.2024.002"
    assert normalize_doi("https://dx.doi.org/10.1093/bioinformatics/btad005") == "10.1093/bioinformatics/btad005"
    assert normalize_doi("http://dx.doi.org/10.1016/j.media.2023.006") == "10.1016/j.media.2023.006"
    
    # Null and empty
    assert normalize_doi(None) is None
    assert normalize_doi("") is None
    assert normalize_doi("   ") is None
    
    # arXiv IDs should NEVER be accepted as DOI
    # (DOI normalizer preserves string, but does not generate or fallback to arXiv ID)

def test_normalize_text():
    assert normalize_text("  Deep   Learning  \n\n for Healthcare  ") == "Deep Learning for Healthcare"
    assert normalize_text("") == ""
    assert normalize_text(None) == ""

def test_normalize_authors():
    author_list = ["  Xiangning Lin ", "Shenzhe Zhu\n", "", "  Shu Yang "]
    assert normalize_authors(author_list) == "Xiangning Lin, Shenzhe Zhu, Shu Yang"
    assert normalize_authors("Single Author") == "Single Author"
    assert normalize_authors([]) == ""

def test_normalize_categories():
    cats = ["cs.AI", "  cs.CL ", "cs.AI", "cs.LG"]
    cat_list, cat_str = normalize_categories(cats)
    assert cat_list == ["cs.AI", "cs.CL", "cs.LG"]
    assert cat_str == "cs.AI, cs.CL, cs.LG"

def test_extract_publication_year():
    assert extract_publication_year("2026-07-30") == 2026
    assert extract_publication_year("2024-01-15T10:00:00Z") == 2024
    assert extract_publication_year("Published in 2023") == 2023
    assert extract_publication_year("invalid-date") is None
    assert extract_publication_year("") is None
    assert extract_publication_year(None) is None

def test_stream_arxiv_records_malformed_handling():
    sample_jsonl = (
        '{"arxivId": "2607.00001v1", "title": "Paper 1"}\n'
        'THIS IS NOT VALID JSON\n'
        '{"arxivId": "2607.00002v1", "title": "Paper 2"}\n'
    )
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", delete=False, suffix=".jsonl") as tmp:
        tmp.write(sample_jsonl)
        tmp_path = Path(tmp.name)

    try:
        records = list(stream_arxiv_records(tmp_path))
        assert len(records) == 3
        # Line 1: valid
        assert records[0][1]["arxivId"] == "2607.00001v1"
        assert records[0][2] is None
        # Line 2: malformed
        assert records[1][1] is None
        assert "JSON decode error" in records[1][2]
        # Line 3: valid
        assert records[2][1]["arxivId"] == "2607.00002v1"
        assert records[2][2] is None
    finally:
        tmp_path.unlink()

def test_preprocess_deduplication_and_versioning():
    # Mock dataset with duplicate base IDs and different versions
    mock_records = [
        {
            "arxivId": "2607.10001v1",
            "arxivBaseId": "2607.10001",
            "version": 1,
            "title": "Title v1",
            "abstract": "Abstract v1 for deep learning testing.",
            "authors": ["Author A"],
            "primaryCategory": "cs.AI",
            "categories": ["cs.AI"],
            "publishedDate": "2026-07-01",
            "doi": None,
            "journalRef": None,
            "absUrl": "https://arxiv.org/abs/2607.10001v1"
        },
        {
            "arxivId": "2607.10001v2",
            "arxivBaseId": "2607.10001",
            "version": 2,
            "title": "Title v2 Updated",
            "abstract": "Abstract v2 updated with newer findings.",
            "authors": ["Author A", "Author B"],
            "primaryCategory": "cs.AI",
            "categories": ["cs.AI"],
            "publishedDate": "2026-07-15",
            "doi": "10.1234/v2.doi",
            "journalRef": "IEEE Trans",
            "absUrl": "https://arxiv.org/abs/2607.10001v2"
        },
        {
            "arxivId": "2607.10002v1",
            "arxivBaseId": "2607.10002",
            "version": 1,
            "title": "Unrelated Physics Paper",
            "abstract": "Physics study outside target categories.",
            "authors": ["Author C"],
            "primaryCategory": "hep-th",
            "categories": ["hep-th"],
            "publishedDate": "2026-07-20",
            "doi": None,
            "journalRef": None,
            "absUrl": "https://arxiv.org/abs/2607.10002v1"
        }
    ]

    with tempfile.TemporaryDirectory() as tmpdir:
        input_file = Path(tmpdir) / "raw.jsonl"
        output_file = Path(tmpdir) / "processed.jsonl"

        with open(input_file, "w", encoding="utf-8") as f:
            for r in mock_records:
                f.write(json.dumps(r) + "\n")

        stats = preprocess_arxiv_dataset(input_file, output_file, target_total=10)

        assert stats["raw_record_count"] == 3
        assert stats["valid_json_count"] == 3
        assert stats["unique_raw_base_ids"] == 2
        assert stats["duplicate_raw_rows"] == 1
        assert stats["total_unique_eligible_papers"] == 1
        assert stats["final_corpus_size"] == 1

        # Check the emitted record is version 2
        with open(output_file, "r", encoding="utf-8") as f:
            processed = [json.loads(line) for line in f]

        assert len(processed) == 1
        p = processed[0]
        assert p["external_id"] == "2607.10001"
        assert p["title"] == "Title v2 Updated"
        assert p["authors"] == "Author A, Author B"
        assert p["doi"] == "10.1234/v2.doi"
        assert p["venue"] == "IEEE Trans"
        assert p["source"] == "arXiv"
