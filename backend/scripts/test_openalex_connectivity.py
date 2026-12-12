import sys
from pathlib import Path
from typing import Dict, List, Any, Optional

# Ensure backend root is on sys.path
backend_dir = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(backend_dir))

import requests
from app.core.config import OPENALEX_API_KEY, OPENALEX_BASE_URL


def reconstruct_abstract(inverted_index: Optional[Dict[str, List[int]]]) -> str:
    """Reconstruct plain abstract text from OpenAlex abstract_inverted_index."""
    if not inverted_index or not isinstance(inverted_index, dict):
        return ""
    word_positions = []
    for word, positions in inverted_index.items():
        for pos in positions:
            word_positions.append((pos, word))
    word_positions.sort(key=lambda x: x[0])
    return " ".join(word for _, word in word_positions)


def test_openalex_connectivity() -> bool:
    """
    Execute an isolated, low-cost OpenAlex API request to verify connectivity and credentials.
    Retrieves 2 works with abstracts using select fields to minimize data transfer.
    Never prints or logs the API key.
    """
    print("Testing OpenAlex API connectivity...")

    # 1. Verify that configuration is loaded
    if not OPENALEX_API_KEY or not OPENALEX_API_KEY.strip():
        print("ERROR: OPENALEX_API_KEY is not set or is empty in backend/.env.")
        return False

    print("Configuration check: OPENALEX_API_KEY is present and loaded.")
    print(f"Target OpenAlex base URL: {OPENALEX_BASE_URL}")

    # 2. Build request parameters and headers
    endpoint = f"{OPENALEX_BASE_URL.rstrip('/')}/works"
    headers = {
        "User-Agent": "ResearchPaperDiscovery/1.0 (academic-system)",
        "api-key": OPENALEX_API_KEY.strip(),
    }
    params = {
        "per-page": 2,
        "filter": "has_abstract:true",
        "select": "id,doi,title,publication_year,abstract_inverted_index",
    }

    # 3. Execute low-cost request
    try:
        response = requests.get(
            endpoint,
            headers=headers,
            params=params,
            timeout=15
        )
    except requests.exceptions.RequestException as e:
        print(f"Network error connecting to OpenAlex API: {type(e).__name__}")
        return False

    print(f"OpenAlex HTTP Response Status: {response.status_code}")

    if response.status_code != 200:
        print(f"Request failed with HTTP status {response.status_code}.")
        try:
            err_data = response.json()
            # Only print safe error message if present, without leaking headers
            msg = err_data.get("message") or err_data.get("error")
            if msg:
                print(f"API Error Detail: {msg}")
        except Exception:
            pass
        return False

    # 4. Parse results
    try:
        data = response.json()
    except Exception as e:
        print(f"Failed to parse JSON response: {e}")
        return False

    results = data.get("results", [])
    meta = data.get("meta", {})
    count_total = meta.get("count", 0)

    print(f"Total matching works in OpenAlex index: {count_total:,}")
    print(f"Works returned in this test batch: {len(results)}")

    if not results:
        print("Warning: Response returned 0 results.")
        return False

    # 5. Verify works and abstract reconstruction
    for idx, work in enumerate(results, start=1):
        work_id = work.get("id", "N/A")
        doi = work.get("doi", "N/A")
        title = work.get("title", "Untitled")
        year = work.get("publication_year", "N/A")
        inverted_index = work.get("abstract_inverted_index")
        abstract_text = reconstruct_abstract(inverted_index)

        print(f"\n--- Work #{idx} ---")
        print(f"ID: {work_id}")
        print(f"DOI: {doi}")
        print(f"Title: {title}")
        print(f"Year: {year}")
        print(f"Abstract reconstructed: {'Yes' if abstract_text else 'No'}")
        if abstract_text:
            print(f"Abstract word count: {len(abstract_text.split())} words")
            snippet = abstract_text[:120].strip() + ("..." if len(abstract_text) > 120 else "")
            print(f"Abstract preview: \"{snippet}\"")

    print("\nOpenAlex connectivity and abstract retrieval test PASSED successfully.")
    return True


if __name__ == "__main__":
    success = test_openalex_connectivity()
    sys.exit(0 if success else 1)
