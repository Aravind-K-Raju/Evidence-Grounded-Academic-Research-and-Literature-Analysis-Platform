import re
from typing import List, Tuple, Optional, Union
from app.models.paper import Paper
from app.schemas.paper import PaperSearchResult
from app.schemas.research_input import ResearchInput

STOP_WORDS = {
    "a", "about", "above", "after", "again", "against", "all", "am", "an", "and",
    "any", "are", "aren't", "as", "at", "be", "because", "been", "before", "being",
    "below", "between", "both", "but", "by", "can't", "cannot", "could", "couldn't",
    "did", "didn't", "do", "does", "doesn't", "doing", "don't", "down", "during",
    "each", "few", "for", "from", "further", "had", "hadn't", "has", "hasn't",
    "have", "haven't", "having", "he", "he'd", "he'll", "he's", "her", "here",
    "here's", "hers", "herself", "him", "himself", "his", "how", "how's", "i",
    "i'd", "i'll", "i'm", "i've", "if", "in", "into", "is", "isn't", "it",
    "it's", "its", "itself", "let's", "me", "more", "most", "mustn't", "my",
    "myself", "no", "nor", "not", "of", "off", "on", "once", "only", "or",
    "other", "ought", "our", "ours", "ourselves", "out", "over", "own", "same",
    "shan't", "she", "she'd", "she'll", "she's", "should", "shouldn't", "so",
    "some", "such", "than", "that", "that's", "the", "their", "theirs", "them",
    "themselves", "then", "there", "there's", "these", "they", "they'd", "they'll",
    "they're", "they've", "this", "those", "through", "to", "too", "under", "until",
    "up", "very", "was", "wasn't", "we", "we'd", "we'll", "we're", "we've",
    "were", "weren't", "what", "what's", "when", "when's", "where", "where's",
    "which", "while", "who", "who's", "whom", "why", "why's", "with", "won't",
    "would", "wouldn't", "you", "you'd", "you'll", "you're", "you've", "your",
    "yours", "yourself", "yourselves"
}

# Configurable field weights for keyword ranking
WEIGHT_EXACT_QUERY_PHRASE = 5.0
WEIGHT_TITLE = 3.5
WEIGHT_KEYWORDS = 2.5
WEIGHT_ABSTRACT = 1.0

def normalize_text(text: Optional[str]) -> str:
    """Normalize input text by lowercasing and removing punctuation/special chars."""
    if not text:
        return ""
    text = text.lower()
    text = re.sub(r"[^\w\s]", " ", text)
    return " ".join(text.split())

def tokenize_query(query: str) -> List[str]:
    """Tokenize query string into filtered, normalized terms."""
    normalized = normalize_text(query)
    tokens = normalized.split()
    # Filter out empty strings and stopwords
    meaningful = [t for t in tokens if t not in STOP_WORDS]
    # If all tokens were stopwords, preserve original tokens
    return meaningful if meaningful else tokens

def generate_abstract_snippet(abstract: Optional[str], tokens: List[str], max_length: int = 180) -> str:
    """Create a relevant snippet around the matched terms or first section of the abstract."""
    if not abstract:
        return ""
    if len(abstract) <= max_length:
        return abstract
    
    # Try finding the first match of any token
    lower_abs = abstract.lower()
    best_pos = -1
    for token in tokens:
        pos = lower_abs.find(token.lower())
        if pos != -1 and (best_pos == -1 or pos < best_pos):
            best_pos = pos
            
    if best_pos == -1 or best_pos < 40:
        return abstract[:max_length].rstrip() + "..."
    
    start = max(0, best_pos - 40)
    end = min(len(abstract), start + max_length)
    snippet = abstract[start:end].strip()
    return f"...{snippet}..."

def calculate_paper_score(paper: Paper, tokens: List[str], raw_query_norm: str) -> float:
    """
    Calculate the keyword relevance score for a given paper.
    Scoring incorporates:
    - Exact full phrase presence in title, keywords, or abstract
    - Term occurrences in title (WEIGHT_TITLE = 3.5)
    - Term occurrences in keywords (WEIGHT_KEYWORDS = 2.5)
    - Term occurrences in abstract (WEIGHT_ABSTRACT = 1.0)
    """
    title_norm = normalize_text(paper.title)
    keywords_norm = normalize_text(paper.keywords)
    abstract_norm = normalize_text(paper.abstract)

    score = 0.0

    # Boost if exact query phrase appears
    if raw_query_norm:
        if raw_query_norm in title_norm:
            score += WEIGHT_EXACT_QUERY_PHRASE * 2.0
        if raw_query_norm in keywords_norm:
            score += WEIGHT_EXACT_QUERY_PHRASE * 1.5
        if raw_query_norm in abstract_norm:
            score += WEIGHT_EXACT_QUERY_PHRASE

    # Token match scoring
    for token in tokens:
        # Title occurrences
        title_count = title_norm.count(token)
        if title_count > 0:
            score += title_count * WEIGHT_TITLE
            # Exact word match bonus in title
            if f" {token} " in f" {title_norm} ":
                score += 1.0

        # Keywords occurrences
        kw_count = keywords_norm.count(token)
        if kw_count > 0:
            score += kw_count * WEIGHT_KEYWORDS
            if f" {token} " in f" {keywords_norm} ":
                score += 0.8

        # Abstract occurrences
        abs_count = abstract_norm.count(token)
        if abs_count > 0:
            # Dampen repeated occurrences in long abstracts (capped at 5)
            score += min(abs_count, 5) * WEIGHT_ABSTRACT

    return round(score, 2)

def execute_keyword_retrieval(
    papers: List[Paper],
    query: Union[ResearchInput, str],
    top_k: int = 5
) -> List[PaperSearchResult]:
    """
    Executes keyword-based retrieval across paper records:
    Accepts either a ResearchInput object or a raw query string.
    1. Normalizes and tokenizes query text
    2. Scores each paper using the weighted retrieval algorithm
    3. Filters papers with score > 0
    4. Sorts descending by score, then publication year
    5. Returns Top-K results with contextual abstract snippets
    """
    search_text = query.text if isinstance(query, ResearchInput) else query
    raw_query_norm = normalize_text(search_text)
    tokens = tokenize_query(search_text)

    scored_papers: List[Tuple[Paper, float]] = []

    for paper in papers:
        score = calculate_paper_score(paper, tokens, raw_query_norm)
        if score > 0:
            scored_papers.append((paper, score))

    # Sort descending by score; secondary sort by publication_year descending
    scored_papers.sort(
        key=lambda item: (item[1], item[0].publication_year or 0, item[0].id),
        reverse=True
    )

    top_results = scored_papers[:top_k]

    results: List[PaperSearchResult] = []
    for paper, score in top_results:
        snippet = generate_abstract_snippet(paper.abstract, tokens)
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
            relevance_score=score,
            abstract_snippet=snippet
        )
        results.append(result_item)

    return results
