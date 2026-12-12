#!/usr/bin/env python3
"""
Evaluate OpenAlex API Coverage for AI/ML Research Topics.

This script performs a focused, read-only evaluation of OpenAlex works
across five representative AI/ML research topics:
1. Retrieval-Augmented Generation (RAG)
2. Large Language Models (LLMs)
3. Explainable Artificial Intelligence (XAI)
4. Graph Neural Networks
5. AI-based medical diagnosis

Constraints & Safety:
- STRICTLY READ-ONLY: Does not touch MySQL, FAISS index, embeddings, or Flutter app.
- BOUNDED SAMPLE: Maximum 20 works per topic (100 works max total).
- METADATA & ABSTRACTS ONLY: No full text or PDF downloads.
- ZERO SECRETS EXPOSURE: Never prints, logs, or stores OPENALEX_API_KEY.
- RECONSTRUCTS & VALIDATES ABSTRACTS from abstract_inverted_index.
- Tracks publication year distribution, DOIs, landing pages, duplicates, and relevance.
"""

import sys
import time
import json
from collections import Counter
from pathlib import Path
from typing import Dict, List, Any, Optional, Tuple

# Ensure backend root is on sys.path
backend_dir = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(backend_dir))

import requests
from app.core.config import OPENALEX_API_KEY, OPENALEX_BASE_URL

# Target research topics specified in evaluation requirements
TARGET_TOPICS = [
    {
        "id": "rag",
        "name": "Retrieval-Augmented Generation (RAG)",
        "query": "Retrieval-Augmented Generation",
    },
    {
        "id": "llm",
        "name": "Large Language Models (LLMs)",
        "query": "Large Language Models",
    },
    {
        "id": "xai",
        "name": "Explainable Artificial Intelligence (XAI)",
        "query": "Explainable Artificial Intelligence",
    },
    {
        "id": "gnn",
        "name": "Graph Neural Networks",
        "query": "Graph Neural Networks",
    },
    {
        "id": "medical_ai",
        "name": "AI-based medical diagnosis",
        "query": "AI-based medical diagnosis",
    },
]

MAX_WORKS_PER_TOPIC = 20
MIN_USABLE_ABSTRACT_WORDS = 20


def reconstruct_abstract(inverted_index: Optional[Dict[str, List[int]]]) -> str:
    """
    Reconstruct plain abstract text from OpenAlex abstract_inverted_index.
    OpenAlex stores abstracts as a dictionary mapping each word to a list
    of token positions: { "word": [pos0, pos1, ...] }.
    """
    if not inverted_index or not isinstance(inverted_index, dict):
        return ""
    word_positions = []
    for word, positions in inverted_index.items():
        if isinstance(positions, list):
            for pos in positions:
                word_positions.append((pos, str(word)))
    word_positions.sort(key=lambda x: x[0])
    return " ".join(word for _, word in word_positions)


def validate_abstract(abstract_text: str) -> Tuple[bool, str]:
    """
    Validate whether a reconstructed abstract is usable for semantic indexing.
    Returns (is_usable, reason).
    """
    if not abstract_text or not abstract_text.strip():
        return False, "Empty or missing inverted index"
    
    words = abstract_text.split()
    if len(words) < MIN_USABLE_ABSTRACT_WORDS:
        return False, f"Too short ({len(words)} words < {MIN_USABLE_ABSTRACT_WORDS} threshold)"
    
    # Check that text is not corrupted or purely symbols
    alpha_chars = sum(1 for c in abstract_text if c.isalpha())
    if alpha_chars < 50:
        return False, f"Insufficient alphabetic characters ({alpha_chars})"
    
    return True, "Valid"


def fetch_topic_sample(
    topic_query: str,
    base_url: str,
    api_key: str,
    per_page: int = MAX_WORKS_PER_TOPIC,
) -> Tuple[Optional[Dict[str, Any]], Optional[str]]:
    """
    Fetch a bounded sample of works for a topic using documented search parameters.
    Selects only essential metadata fields to minimize bandwidth.
    """
    endpoint = f"{base_url.rstrip('/')}/works"
    headers = {
        "User-Agent": "ResearchPaperDiscovery-CoverageEval/1.0 (academic-eval)",
        "api-key": api_key.strip(),
    }
    params = {
        "search": topic_query,
        "per-page": per_page,
        "select": "id,doi,title,display_name,publication_year,primary_location,best_oa_location,abstract_inverted_index,relevance_score,cited_by_count",
    }

    try:
        response = requests.get(endpoint, headers=headers, params=params, timeout=20)
    except requests.exceptions.RequestException as e:
        return None, f"Network exception: {type(e).__name__}"

    if response.status_code == 429:
        return None, "HTTP 429: Rate limit exceeded or daily credit exhausted."
    elif response.status_code == 401:
        return None, "HTTP 401: Unauthorized - invalid API key."
    elif response.status_code == 403:
        return None, "HTTP 403: Forbidden - plan upgrade needed or quota reached."
    elif response.status_code != 200:
        return None, f"HTTP {response.status_code}: Unexpected API response."

    try:
        data = response.json()
        return data, None
    except Exception as e:
        return None, f"JSON parse error: {e}"


def evaluate_all_topics() -> Dict[str, Any]:
    """Execute evaluation across all five target topics and compile metrics."""
    print("=" * 80)
    print("OpenAlex AI/ML Coverage Evaluation (Read-Only)")
    print("=" * 80)

    # 1. Configuration check
    if not OPENALEX_API_KEY or not OPENALEX_API_KEY.strip():
        print("ERROR: OPENALEX_API_KEY is not set or empty in backend/.env.")
        sys.exit(1)

    print(f"Base URL: {OPENALEX_BASE_URL}")
    print(f"Topics to evaluate: {len(TARGET_TOPICS)}")
    print(f"Max sample size per topic: {MAX_WORKS_PER_TOPIC}")
    print(f"API Key configured: [SECURE - Present & Loaded]")
    print("-" * 80)

    all_works_by_id: Dict[str, List[str]] = {}  # work_id -> list of topic_ids where it appeared
    all_works_by_doi: Dict[str, List[str]] = {}
    topic_reports: List[Dict[str, Any]] = []
    total_api_requests = 0

    for idx, topic_info in enumerate(TARGET_TOPICS, start=1):
        topic_id = topic_info["id"]
        topic_name = topic_info["name"]
        query = topic_info["query"]

        print(f"\n[{idx}/{len(TARGET_TOPICS)}] Querying topic: '{topic_name}' (query: '{query}')...")
        total_api_requests += 1

        data, err = fetch_topic_sample(
            topic_query=query,
            base_url=OPENALEX_BASE_URL,
            api_key=OPENALEX_API_KEY,
            per_page=MAX_WORKS_PER_TOPIC,
        )

        if err:
            print(f"  FAILED: {err}")
            topic_reports.append({
                "topic_id": topic_id,
                "topic_name": topic_name,
                "query": query,
                "error": err,
                "success": False,
            })
            continue

        meta = data.get("meta", {})
        total_in_index = meta.get("count", 0)
        results = data.get("results", [])

        # Process works
        returned_count = len(results)
        usable_abstracts = 0
        missing_abstracts = 0
        has_doi_count = 0
        has_landing_page_count = 0
        year_counter = Counter()
        intra_topic_duplicates = 0
        seen_work_ids_in_topic = set()

        processed_works = []

        for work in results:
            work_id = work.get("id", "")
            doi = work.get("doi")
            title = work.get("title") or work.get("display_name") or "Untitled"
            year = work.get("publication_year")
            citations = work.get("cited_by_count", 0)
            score = work.get("relevance_score")

            # Check intra-topic duplicate
            if work_id in seen_work_ids_in_topic:
                intra_topic_duplicates += 1
            else:
                seen_work_ids_in_topic.add(work_id)

            # Record global occurrences for cross-topic duplicate check
            if work_id:
                all_works_by_id.setdefault(work_id, []).append(topic_name)
            if doi:
                all_works_by_doi.setdefault(doi, []).append(topic_name)

            # Check abstract
            inverted_index = work.get("abstract_inverted_index")
            abstract_text = reconstruct_abstract(inverted_index)
            is_usable, reason = validate_abstract(abstract_text)

            if is_usable:
                usable_abstracts += 1
            else:
                missing_abstracts += 1

            # Check DOI
            if doi and doi.strip():
                has_doi_count += 1

            # Check original landing-page URL
            # Primary location landing page, or best OA location, or DOI
            primary_loc = work.get("primary_location") or {}
            best_oa_loc = work.get("best_oa_location") or {}
            landing_page = (
                primary_loc.get("landing_page_url")
                or best_oa_loc.get("landing_page_url")
                or doi
            )
            if landing_page and landing_page.strip():
                has_landing_page_count += 1

            # Year distribution
            if year:
                year_counter[year] += 1
            else:
                year_counter["Unknown"] += 1

            processed_works.append({
                "id": work_id,
                "doi": doi,
                "title": title,
                "publication_year": year,
                "citations": citations,
                "relevance_score": score,
                "has_usable_abstract": is_usable,
                "abstract_word_count": len(abstract_text.split()) if is_usable else 0,
                "abstract_snippet": abstract_text[:160].strip() + ("..." if len(abstract_text) > 160 else "") if is_usable else None,
                "landing_page_url": landing_page,
            })

        pct_usable = (usable_abstracts / returned_count * 100) if returned_count > 0 else 0.0
        pct_doi = (has_doi_count / returned_count * 100) if returned_count > 0 else 0.0
        pct_landing = (has_landing_page_count / returned_count * 100) if returned_count > 0 else 0.0

        print(f"  Total works matching in OpenAlex catalog: {total_in_index:,}")
        print(f"  Sample retrieved: {returned_count}")
        print(f"  Usable abstracts: {usable_abstracts}/{returned_count} ({pct_usable:.1f}%)")
        print(f"  DOI identifiers: {has_doi_count}/{returned_count} ({pct_doi:.1f}%)")
        print(f"  Original landing page URLs: {has_landing_page_count}/{returned_count} ({pct_landing:.1f}%)")
        print(f"  Publication year spread: {dict(sorted(year_counter.items(), reverse=True))}")
        print(f"  Intra-topic duplicates: {intra_topic_duplicates}")

        topic_reports.append({
            "topic_id": topic_id,
            "topic_name": topic_name,
            "query": query,
            "success": True,
            "total_in_catalog": total_in_index,
            "sample_size": returned_count,
            "usable_abstracts": usable_abstracts,
            "usable_abstracts_pct": pct_usable,
            "missing_abstracts": missing_abstracts,
            "has_doi_count": has_doi_count,
            "has_doi_pct": pct_doi,
            "has_landing_page_count": has_landing_page_count,
            "has_landing_page_pct": pct_landing,
            "year_distribution": dict(sorted(year_counter.items(), reverse=True)),
            "intra_topic_duplicates": intra_topic_duplicates,
            "sample_works": processed_works,
        })

        # Polite interval between requests
        time.sleep(0.5)

    # 2. Analyze cross-topic duplicates
    cross_topic_duplicates = {
        wid: topics for wid, topics in all_works_by_id.items() if len(topics) > 1
    }

    # 3. Cost estimation based on official OpenAlex documentation:
    # Full-text search queries cost $0.001 per request.
    cost_per_search = 0.001
    estimated_cost_usd = total_api_requests * cost_per_search

    evaluation_summary = {
        "timestamp": time.strftime("%Y-%m-%d %H:%M:%SZ", time.gmtime()),
        "total_requests_made": total_api_requests,
        "estimated_api_cost_usd": estimated_cost_usd,
        "cost_rate_reference": "$0.001 per search request (OpenAlex API standard pricing)",
        "daily_free_credit": "$1.00/day with registered API key",
        "cross_topic_duplicates_count": len(cross_topic_duplicates),
        "cross_topic_duplicates": cross_topic_duplicates,
        "topics": topic_reports,
    }

    return evaluation_summary


def print_detailed_report(summary: Dict[str, Any]):
    """Print readable summary report for terminal output."""
    print("\n" + "=" * 80)
    print("DETAILED COVERAGE EVALUATION SUMMARY")
    print("=" * 80)

    print(f"\nTotal API Calls Made: {summary['total_requests_made']}")
    print(f"Estimated Cost: ${summary['estimated_api_cost_usd']:.4f} USD (based on {summary['cost_rate_reference']})")
    print(f"Daily API Credit: {summary['daily_free_credit']}")
    print(f"Cross-topic Duplicates: {summary['cross_topic_duplicates_count']}")

    if summary['cross_topic_duplicates_count'] > 0:
        for wid, topics in summary['cross_topic_duplicates'].items():
            print(f"  - Work {wid} appeared in: {', '.join(topics)}")

    print("\n" + "-" * 80)
    print(f"{'Topic Name':<38} | {'Total in Cat.':<12} | {'Sample':<6} | {'Abstracts %':<11} | {'DOI %':<6} | {'Landing %':<9}")
    print("-" * 80)

    for t in summary["topics"]:
        if not t.get("success"):
            print(f"{t['topic_name']:<38} | ERROR: {t.get('error')}")
            continue
        print(f"{t['topic_name']:<38} | {t['total_in_catalog']:<12,d} | {t['sample_size']:<6} | {t['usable_abstracts_pct']:>5.1f}% ({t['usable_abstracts']}/{t['sample_size']}) | {t['has_doi_pct']:>5.1f}% | {t['has_landing_page_pct']:>5.1f}%")

    print("-" * 80)

    # Print representative papers for each topic
    print("\n" + "=" * 80)
    print("REPRESENTATIVE WORKS PER TOPIC (Top 3 Samples)")
    print("=" * 80)

    for t in summary["topics"]:
        if not t.get("success"):
            continue
        print(f"\n--- {t['topic_name']} ---")
        sample_works = t.get("sample_works", [])[:3]
        for idx, work in enumerate(sample_works, start=1):
            print(f"  {idx}. [{work.get('publication_year')}] {work.get('title')}")
            print(f"     OpenAlex URL : {work.get('id')}")
            print(f"     DOI          : {work.get('doi') or 'N/A'}")
            print(f"     Landing Page : {work.get('landing_page_url') or 'N/A'}")
            print(f"     Abstract     : {'Yes (' + str(work.get('abstract_word_count')) + ' words)' if work.get('has_usable_abstract') else 'No / Missing'}")
            if work.get("abstract_snippet"):
                print(f"     Snippet      : \"{work.get('abstract_snippet')}\"")


if __name__ == "__main__":
    report_data = evaluate_all_topics()
    print_detailed_report(report_data)

    # Save output to isolated json file in artifacts or reports for documentation
    output_path = backend_dir / "scripts" / "coverage_evaluation_results.json"
    try:
        with open(output_path, "w", encoding="utf-8") as f:
            json.dump(report_data, f, indent=2, ensure_ascii=False)
        print(f"\n[INFO] Full evaluation data saved to: {output_path}")
    except Exception as e:
        print(f"\n[WARNING] Could not save results to file: {e}")
