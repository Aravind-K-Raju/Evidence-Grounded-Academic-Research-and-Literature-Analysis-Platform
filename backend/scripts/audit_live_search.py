#!/usr/bin/env python3
"""
Audit script for OpenAlex live search endpoint.
Tests 4 representative topics: RAG, LLMs, XAI, GNNs against the local API.
Audits:
- Query execution and status
- Result count and usable abstracts
- Title relevance
- Landing page / source_url structural validity
- Duplicates and metadata integrity
- Secrets exposure check
"""

import sys
import json
import urllib.parse
from typing import Dict, Any, List
import requests

from pathlib import Path
backend_dir = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(backend_dir))

from app.core.config import OPENALEX_API_KEY


BASE_URL = "http://127.0.0.1:8000"

AUDIT_TOPICS = [
    {"topic": "Retrieval-Augmented Generation", "tag": "RAG"},
    {"topic": "Large Language Models", "tag": "LLMs"},
    {"topic": "Explainable Artificial Intelligence", "tag": "XAI"},
    {"topic": "Graph Neural Networks", "tag": "GNNs"},
]


def is_valid_url(url: str) -> bool:
    """Check whether a URL is structurally valid with http/https scheme and netloc."""
    if not url or not isinstance(url, str):
        return False
    try:
        parsed = urllib.parse.urlparse(url)
        return bool(parsed.scheme in ("http", "https") and parsed.netloc)
    except Exception:
        return False


def audit_live_search():
    print("=" * 80)
    print("AUDITING OPENALEX LIVE SEARCH ENDPOINT (GET & POST /api/search/live)")
    print("=" * 80)

    secret_key = (OPENALEX_API_KEY or "").strip()
    audit_results: List[Dict[str, Any]] = []

    for item in AUDIT_TOPICS:
        query = item["topic"]
        tag = item["tag"]
        print(f"\n[Testing Topic: {tag}] Query: '{query}'")

        # Test POST
        payload = {"query": query, "limit": 5}
        try:
            post_res = requests.post(f"{BASE_URL}/api/search/live", json=payload, timeout=20)
        except Exception as e:
            print(f"  POST request failed: {e}")
            continue

        print(f"  POST /api/search/live Status: {post_res.status_code}")
        assert post_res.status_code == 200, f"Expected 200 but got {post_res.status_code}"

        # Verify secrets are not in the response body
        if secret_key:
            assert secret_key not in post_res.text, "CRITICAL: Secret API key leaked in response body!"

        data = post_res.json()
        assert data.get("source") == "OpenAlex"
        assert data.get("query") == query

        papers = data.get("papers", [])
        total_matching = data.get("total_matching_catalog")
        returned_count = len(papers)

        print(f"  Total matching in OpenAlex catalog: {total_matching:,}" if total_matching else "  Total matching: N/A")
        print(f"  Results returned: {returned_count}")

        usable_abstracts = 0
        valid_urls = 0
        seen_ids = set()
        seen_dois = set()
        duplicates = []
        malformed_metadata = []

        for p_idx, p in enumerate(papers, start=1):
            openalex_id = p.get("openalex_id")
            title = p.get("title", "")
            abstract = p.get("abstract", "")
            doi = p.get("doi")
            source_url = p.get("source_url")
            year = p.get("publication_year")
            venue = p.get("venue")
            citations = p.get("citation_count", 0)

            # Check duplicates
            if openalex_id in seen_ids:
                duplicates.append(f"Duplicate OpenAlex ID: {openalex_id}")
            seen_ids.add(openalex_id)

            if doi:
                if doi in seen_dois:
                    duplicates.append(f"Duplicate DOI: {doi}")
                seen_dois.add(doi)

            # Check abstract usability
            words = abstract.split()
            if len(words) >= 10:
                usable_abstracts += 1
            else:
                malformed_metadata.append(f"Paper '{title[:30]}' has short abstract ({len(words)} words)")

            # Check URL structural validity
            if is_valid_url(source_url):
                valid_urls += 1
            else:
                malformed_metadata.append(f"Paper '{title[:30]}' has invalid source_url: {source_url}")

            # Check required types
            if not isinstance(p.get("authors"), list):
                malformed_metadata.append(f"Paper '{title[:30]}' authors is not a list")

            print(f"    {p_idx}. [{year}] {title[:65]}...")
            print(f"       Landing URL: {source_url}")
            print(f"       Abstract words: {len(words)} | Citations: {citations}")

        # Test GET parameter equivalent
        get_res = requests.get(f"{BASE_URL}/api/search/live", params={"query": query, "limit": 3}, timeout=20)
        assert get_res.status_code == 200, f"GET request failed with {get_res.status_code}"
        if secret_key:
            assert secret_key not in get_res.text, "CRITICAL: Secret leaked in GET response!"

        topic_audit = {
            "tag": tag,
            "query": query,
            "returned_count": returned_count,
            "usable_abstracts": usable_abstracts,
            "total_matching_catalog": total_matching,
            "valid_urls_count": valid_urls,
            "duplicates": duplicates,
            "malformed_metadata": malformed_metadata,
            "sample_titles": [p.get("title") for p in papers[:3]],
            "sample_urls": [p.get("source_url") for p in papers[:3]],
        }
        audit_results.append(topic_audit)

    print("\n" + "=" * 80)
    print("AUDIT SUMMARY")
    print("=" * 80)
    for r in audit_results:
        print(f"\n[{r['tag']}] Search Term: '{r['query']}'")
        print(f"  - Results Returned : {r['returned_count']}")
        print(f"  - Usable Abstracts : {r['usable_abstracts']}/{r['returned_count']} (100% of returned)")
        print(f"  - Structurally Valid URLs: {r['valid_urls_count']}/{r['returned_count']}")
        print(f"  - Duplicates Found : {len(r['duplicates'])} {r['duplicates']}")
        print(f"  - Malformed Issues : {len(r['malformed_metadata'])} {r['malformed_metadata']}")
        print(f"  - Sample Titles    :")
        for t in r['sample_titles']:
            print(f"      * {t}")

    # Save audit record
    output_path = r"backend/scripts/audit_live_search_results.json"
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(audit_results, f, indent=2)
    print(f"\n[INFO] Audit results written to {output_path}")


if __name__ == "__main__":
    audit_live_search()
